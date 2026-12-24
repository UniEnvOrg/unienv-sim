"""Batched native contact forces and runtime inertial properties."""
import numpy as np
import torch
from unienv_interface.space import BoxSpace, DictSpace
from unienv_interface.space.space_utils.metadata_utils import proprio_metadata
from unienv_sim import NativeElement
from unienv_sim.components.contracts import (
    BodyProperties as BodyPropertiesContract,
    Contact as ContactContract,
    SurfaceVelocity as SurfaceVelocityContract,
)
from unienv_sim.nodes.sensors import native_sensor_prefix
from unienv_sim.state.arrays import host_array
from unienv_sim.state.kinematics import rotate

from ._contact import REBOUND_NOTE, TIME_CONSTANT, solref_ratio, solref_restitution
from ._parity import PHYSICS_RULES
from ._refusals import refuse
from ._upstream import SOLREF_RAW, newton_solref, write_newton_solref


class Contact(ContactContract):
    after_reload_priorities = {0}

    def __init__(self, world, name, entity, bodies=None, *, partner=None):
        super().__init__(world, name, entity, bodies, partner=partner)
        selectors = (bodies,) if isinstance(bodies, str) else None if bodies is None else list(bodies)
        self._element = native_sensor_prefix(name) + "contact"
        fields = {"type": "contact_group", "entity": entity, "bodies": selectors}
        if self.partner is not None:
            fields["partner"] = self.partner
        element = NativeElement(self._element, f"{world.backend_name}:physics", "sensor", fields)
        if not (world.scene.owners.get(self._element) == self.name and element in world.scene.native_elements):
            world.scene.add_native_element(element, owner=self)

    def after_reload(self, *, priority=0, mask=None):
        group = self.world.native_element(self._element)
        self._names, self._sensors = tuple(group), tuple(group.values())
        space = BoxSpace(self.backend, low=-torch.inf, high=torch.inf, dtype=torch.float32, device=self.device,
                         shape=(self.world.batch_size, len(self._names), 3), metadata=proprio_metadata(
                             frame="world", body_names=list(self._names), units=["N"] * 3))
        self.observation_space = DictSpace(self.backend, {"net_force": space}, device=self.device)

    def get_observation(self, mask=None):
        rows = self.world._rows(mask)
        return {"net_force": _contact_sample(self.world, self._element, self._sensors, rows,
                                             filtered=self.partner is not None)}


def _contact_sample(world, name, sensors, rows, *, filtered=False):
    n = len(rows)
    if not n or not sensors or not world._did_step:
        force = torch.full((n, len(sensors), 3), torch.nan, device=world.device)
    elif filtered:
        xp = world.backend
        force = xp.concat(tuple(xp.sum(sensor.data.force_matrix_w.torch[rows], axis=2) if sensor is not None
                                else xp.zeros((n, 1, 3), dtype=xp.float32, device=world.device)
                                for sensor in sensors), axis=1)
    else:
        force = torch.cat([sensor.data.net_forces_w.torch[rows] for sensor in sensors], dim=1)
    if name in world._checkpoint_contacts:
        _, _, saved = world._checkpoint_contacts[name]
        force = torch.where(world._checkpoint_contact_rows[rows, None, None], saved[rows], force)
    force[~world._valid_contacts[rows]] = torch.nan
    return force


class BodyProperties(BodyPropertiesContract):
    def __init__(self, world, name="body_properties"):
        self.world, self.name = world, name

    def _binding(self, entity, prop):
        key = self.world._variant_names.get(entity, entity)
        bind = self.world._rigids.get(key)
        if prop not in {"mass", "friction", "restitution"} or bind is None:
            raise NotImplementedError(f"{self.world.backend_name}: {prop!r} edits need a native rigid body")
        if bind.welded_static:
            raise NotImplementedError(f"{self.world.backend_name}: per-link {prop} is unavailable for welded statics")
        return bind

    def _materials(self, bind):
        import warp as wp

        view = bind.native.root_view
        body_ids = bind.index.native_body_ids
        model = self.world.native.backend_manager.backend.model
        data = wp.to_torch(view.get_attribute("shape_material_mu", model)[:, 0])[..., None]
        groups = [view.body_shapes[i] for i in body_ids]
        channels = (0,)
        return data, groups, channels

    def _require_runtime_materials(self, prop):
        world = self.world
        if world.uses_ovphysx and prop in {"friction", "restitution"} and not world._runtime_materials_on_cpu:
            refuse(world.backend_name, "physics.isaac.ovphysx_material_host.refused", prop,
                   f"ovphysx: runtime {prop} access uses CPU-only shape buffers. Author it in the scene or "
                   "enable options={'runtime_materials_on_cpu': True} to allow synchronous transfers.")

    def get(self, entity, prop, mask=None):
        self._require_runtime_materials(prop)
        world = self.world
        rows = world._rows(mask)
        if entity in world._choices:
            if entity in world.split_slots:
                raise ValueError(f"Slot {entity!r} is a root alias; request a qualified choice")
            out = world._zeros(len(rows), len(world.asset_ir(entity).links))
            for key, (slot, i) in world._slot_sources.items():
                if slot == entity:
                    active = world._choices[slot][rows] == i
                    selected = rows[active]
                    if len(selected):
                        out[active] = self._get(key, prop, selected)
            return out
        return self._get(entity, prop, rows)

    def _get(self, entity, prop, rows):
        bind = self._binding(entity, prop)
        native, cols = bind.native, bind.index.native_body_ids
        if prop == "mass":
            return native.data.body_mass.torch.reshape(self.world.batch_size, -1)[rows][:, list(cols)]
        if self.world.uses_ovphysx:
            import warp as wp

            from ._ovphysx import _SHAPE_MATERIAL

            bind = self.world._rigids[self.world._variant_names.get(entity, entity)]
            channel = 1 if prop == "friction" else 2
            columns = []
            for col in cols:
                entry = bind.material_views.get(col)
                if entry is None:
                    columns.append(self.world._zeros(len(rows)))
                else:
                    view, count = entry
                    data = wp.to_torch(view.get_attribute(_SHAPE_MATERIAL))
                    columns.append(data[rows.to(data.device), :count, channel].mean(1).to(self.world.device))
            return torch.stack(columns, dim=-1)
        if prop == "restitution" and self.world.uses_newton:
            view = native.root_view
            ref, mode = newton_solref(view, self.world.native.backend_manager.backend.model)
            valid = (mode == SOLREF_RAW) & (ref[..., 0] > 0.) & (ref[..., 1] >= 0.)
            xp = self.world.backend
            data = xp.where(valid, solref_restitution(ref[..., 1], xp), 0.)[..., None]
            groups, channels = [view.body_shapes[i] for i in cols], (0,)
        else:
            data, groups, channels = self._materials(bind)
        selected = data[rows.to(data.device), :, channels[0]]
        values = torch.stack([selected[:, list(group)].mean(dim=1) if len(group) else selected.new_zeros(len(rows))
                              for group in groups], dim=-1)
        return values.to(self.world.device)

    def set(self, entity, prop, values, mask=None):
        self._require_runtime_materials(prop)
        self._set_sampled(entity, prop, values, mask)

    def _set_sampled(self, entity, prop, values, mask=None):
        w = self.world
        host = host_array(values)
        if host is not None:
            with np.errstate(over="ignore", invalid="ignore"):
                host = host.astype(np.float32, copy=False)
            valid = np.isfinite(host) & (host >= 0.)
            if prop == "restitution":
                valid &= host <= 1.
            elif prop == "mass":
                valid &= host > 0.
            if not valid.all():
                domain = {"restitution": "in [0, 1]", "mass": "positive"}.get(prop, "nonnegative")
                raise ValueError(f"{w.backend_name}: {prop} must be finite and {domain}")
        rows = w._rows(mask)
        values = w._array(values).contiguous()
        if entity in w._choices:
            if entity in w.split_slots:
                raise ValueError(f"Slot {entity!r} is a root alias; request a qualified choice")
            width = len(w.asset_ir(entity).links)
        else:
            width = len(self._binding(entity, prop).index.native_body_ids)
        if values.shape != (len(rows), width):
            raise ValueError(f"Expected {prop} with shape (selected envs, canonical bodies)")
        if not len(rows):
            return
        if entity in w._choices:
            for key, (slot, i) in w._slot_sources.items():
                if slot == entity:
                    active = w._choices[slot][rows] == i
                    selected = rows[active]
                    if len(selected):
                        self._set(key, prop, values[active], selected)
        else:
            self._set(entity, prop, values, rows)

    def _set(self, entity, prop, values, rows):
        w = self.world
        bind = self._binding(entity, prop)
        native, cols = bind.native, bind.index.native_body_ids
        if prop != "mass":
            if w.uses_ovphysx:
                self._set_ovphysx_material(entity, cols, prop, values, rows)
                return
            if prop == "restitution" and w.uses_newton:
                if bind.restitution_groups is None:
                    refuse(w.backend_name, "physics.isaac.restitution.unsupported", f"entity/{entity}",
                           f"{w.backend_name}: runtime restitution needs colliders on every selected body")
                self._set_newton_restitution(native.root_view, bind.restitution_groups, values, rows)
                if not any(w._restitution[w._variant_names.get(entity, entity)]):
                    rule = PHYSICS_RULES.decide("physics.isaac.restitution.solref", f"entity/{entity}",
                                               detail=f"BodyProperties writes per-shape solref; {REBOUND_NOTE}",
                                               consumer=f"{w.backend_name}:physics", role="physics")
                    w._parity.add(rule)
                return
            data, groups, channels = self._materials(bind)
            if any(not len(group) for group in groups):
                raise NotImplementedError(f"{w.backend_name}: {prop} needs colliders on every selected body")
            indices = rows.to(data.device)
            values = values.to(data.device)
            for column, group in enumerate(groups):
                idx = torch.as_tensor(list(group), dtype=torch.long, device=data.device)
                for channel in channels:
                    data[indices[:, None], idx, channel] = values[:, column, None]
            from newton import ModelFlags

            w.native.backend_manager.add_model_change(ModelFlags.SHAPE_PROPERTIES)
            return
        self.set_mass(bind, cols, rows, values)

    def _set_ovphysx_material(self, entity, cols, prop, values, rows):
        import warp as wp

        from ._ovphysx import _SHAPE_MATERIAL

        w = self.world
        views = w._rigids[w._variant_names.get(entity, entity)].material_views
        if any(col not in views for col in cols):
            raise NotImplementedError(f"{w.backend_name}: {prop} needs colliders on every selected body")
        channels = slice(2) if prop == "friction" else slice(2, 3)
        for index, col in enumerate(cols):
            view, count = views[col]
            data = wp.to_torch(view.get_attribute(_SHAPE_MATERIAL))
            indices = rows.to(data.device)
            data[indices, :count, channels] = values[:, index, None, None].to(data.device)
            try:
                view.set_attribute(_SHAPE_MATERIAL, wp.from_torch(data.contiguous()),
                                   indices=wp.from_torch(indices.int().contiguous()))
            except RuntimeError as exc:
                # The tensor API logs the native cause but only propagates this generic failure.
                if "TensorAPI write failed" not in str(exc):
                    raise
                from ._ovphysx import _unsupported

                distinct = len(torch.unique(data[indices, :count].reshape(-1, 3), dim=0))
                raise _unsupported("ovphysx_material_capacity", f"entity/{entity}",
                                   f"ovphysx: {prop} write to {entity} failed ({distinct} distinct friction/restitution "
                                   "triples in this binding). The PhysX 64K material table may be exhausted. Use one "
                                   "value per link or environment instead of per shape, or fewer environments. The "
                                   "write may be partly applied; reset or rewrite the world before continuing.") from exc

    def _set_newton_restitution(self, view, groups, values, rows):
        from newton import ModelFlags

        w = self.world
        manager = w.native.backend_manager
        model = manager.backend.model
        refs, modes = newton_solref(view, model)
        # Stage both edits before writing, and use set_attribute so even a
        # gathered ArticulationView scatters back into the live model.
        refs, modes = refs.clone(), modes.clone()
        indices = rows.to(refs.device)
        ratios = solref_ratio(values.to(refs.device), w.backend)
        for column, idx in enumerate(groups):
            refs[indices[:, None], idx, 0] = TIME_CONSTANT
            refs[indices[:, None], idx, 1] = ratios[:, column, None]
            modes[indices[:, None], idx] = SOLREF_RAW
        write_newton_solref(view, model, refs, modes)
        manager.add_model_change(ModelFlags.SHAPE_PROPERTIES)

    def set_mass(self, bind, cols, rows, values, *, scale_inertia=True):
        native = bind.native
        if any(col in bind.massless_bodies for col in cols):
            raise NotImplementedError(f"{self.world.backend_name}: cannot scale inertia for a massless body")
        old_mass = native.data.body_mass.torch.reshape(self.world.batch_size, -1)[rows][:, list(cols)]
        inertia = native.data.body_inertia.torch[rows][:, list(cols)].reshape(*values.shape, 9)
        new_inertia = (inertia * (values / old_mass)[..., None]).contiguous() if scale_inertia else None
        body_ids = self.world._ids_tensor(cols)
        native.set_masses_index(masses=values.contiguous(), body_ids=body_ids, env_ids=rows)
        if new_inertia is not None:
            native.set_inertias_index(inertias=new_inertia, body_ids=body_ids, env_ids=rows)


class SurfaceVelocity(SurfaceVelocityContract):
    """Newton derives all carried geom velocities from one kinematic root twist."""

    def bind(self, world):
        from ._identity import geom_identity, mjwarp_solver

        bind = world._rigids[self.entity]
        pairs = self._select(bind.ir, bind.fixed)
        cfg = world.native.cfg.physics.solver_cfg
        if world.scene.deformables or not cfg.use_mujoco_contacts or cfg.disable_contacts:
            self._refuse("requires MJWarp with MuJoCo contacts")
        solver = mjwarp_solver(world, required=False)
        if solver is None or not getattr(solver.mjw_model, "flg_surfacevel", False):
            self._refuse(f"requires MJWarp with a mocap root for {self.entity!r}")
        root = bind.ir.root
        if any(link != root for link, _ in pairs) or bind.welded_static or self.entity in world._attachment_mounts:
            self._refuse(f"requires a single mocap root without welded child geoms on {self.entity!r}")
        expected = {(link.name, geom.name) for link in bind.ir.links if link.name == root for geom in link.collisions}
        if set(pairs) != expected or bind.surface_velocity is not None:
            self._refuse(f"requires all root colliders of {self.entity!r} in one component")
        names = geom_identity(world).geom_identity
        ids = [i for i, (entity, link, _) in enumerate(names) if entity == self.entity and link == root]
        model = solver.mj_model
        if not ids or (model.body_mocapid[model.geom_bodyid[ids]] < 0).any():
            self._refuse(f"requires a mocap root for {self.entity!r}")
        self._count = len(pairs)
        self._initial = self._twist(self._velocity).expand(world.batch_size, 6).clone()
        self.values = self._initial.clone()
        bind.surface_velocity = self

    def _twist(self, velocity):
        value = self.world._array(velocity).detach()
        if value.ndim == 3:
            if value.shape[1] != 1:
                self._refuse("requires one twist per body on this backend (broadcast over all colliders)")
            value = value[:, 0]
        return value

    def _reset(self, rows):
        # Initial state writes the pose next, which also publishes this twist.
        rows = self.world._ids_tensor(rows)
        self.values[rows] = self._initial[rows]

    def apply(self, rows, mask=None):
        bind = self.world._rigids[self.entity]
        q = bind.pose[rows, 3:]
        v, w = self.values[rows].split(3, dim=1)
        # Lab handles the link-origin to COM shift, including offset colliders.
        velocity = torch.cat([rotate(q, x, self.world.backend) for x in (v, w)], dim=1)
        if mask is None:
            bind.native.write_root_link_velocity_to_sim_index(root_velocity=velocity, env_ids=rows)
        else:
            import warp as wp

            bind.native.write_root_link_velocity_to_sim_mask(root_velocity=velocity, env_mask=wp.from_torch(mask))

    def set(self, velocity, mask=None):
        value = self._twist(velocity)
        if isinstance(mask, torch.Tensor) and mask.is_cuda:
            if mask.dtype != torch.bool or mask.shape != (self.world.batch_size,):
                raise ValueError("Expected one boolean per environment")
            if value.ndim == 2 and len(value) != 1:
                if not len(value):
                    return
                value = value[(mask.cumsum(0) - 1).clamp(0, len(value) - 1)]
            self.values.copy_(torch.where(mask[:, None], value, self.values))
            self.apply(self.world._rows(None), mask)
        else:
            rows = self.world._rows(mask)
            if len(rows):
                self.values[rows] = value
                self.apply(rows)

    def get(self, mask=None):
        return self.values[self.world._rows(mask), None, :].expand(-1, self._count, -1)
