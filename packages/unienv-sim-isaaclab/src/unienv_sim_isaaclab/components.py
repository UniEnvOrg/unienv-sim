"""Batched native contact forces and runtime inertial properties."""
import numpy as np
import torch
from unienv_interface.space import BoxSpace, DictSpace
from unienv_interface.space.space_utils.metadata_utils import proprio_metadata
from unienv_sim import NativeElement
from unienv_sim.nodes.sensors import native_sensor_prefix
from unienv_sim.components.contracts import BodyProperties as BodyPropertiesContract, Contact as ContactContract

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

    def _materials(self, native, body_ids, prop):
        import warp as wp

        view = native.root_view
        if self.world.uses_kit:
            if hasattr(view, "link_paths"):
                counts = [self.world.native.physics_sim_view.create_rigid_body_view(path).max_shapes
                          for path in view.link_paths[0]]
                if sum(counts) != view.max_shapes:
                    raise ValueError(f"{self.world.backend_name}: inconsistent PhysX collider topology")
                groups = [range(sum(counts[:i]), sum(counts[:i+1])) for i in body_ids]
            else:
                groups = [range(view.max_shapes)]
            data = wp.to_torch(view.get_material_properties())
            channels = (0, 1) if prop == "friction" else (2,)
        else:
            model = self.world.native.physics_manager.get_model()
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
                    if active.any():
                        out[active] = self._get(key, prop, rows[active])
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
            ref, mode = newton_solref(view, self.world.native.physics_manager.get_model())
            valid = (mode == SOLREF_RAW) & (ref[..., 0] > 0.) & (ref[..., 1] >= 0.)
            xp = self.world.backend
            data = xp.where(valid, solref_restitution(ref[..., 1], xp), 0.)[..., None]
            groups, channels = [view.body_shapes[i] for i in cols], (0,)
        else:
            data, groups, channels = self._materials(native, cols, prop)
        selected = data[rows.to(data.device), :, channels[0]]
        values = torch.stack([selected[:, list(group)].mean(dim=1) if len(group) else selected.new_zeros(len(rows))
                              for group in groups], dim=-1)
        return values.to(self.world.device)

    def set(self, entity, prop, values, mask=None):
        self._require_runtime_materials(prop)
        self._set_sampled(entity, prop, values, mask)

    def _set_sampled(self, entity, prop, values, mask=None):
        w = self.world
        rows = w._rows(mask)
        newton_restitution = prop == "restitution" and w.uses_newton
        if (newton_restitution or w.uses_ovphysx) and isinstance(values, (list, tuple, np.ndarray)):
            host_values = np.asarray(values)
            valid = np.isfinite(host_values) & (host_values >= 0.)
            if prop == "restitution":
                if not (valid & (host_values <= 1.)).all():
                    raise ValueError("Restitution must lie in [0, 1]")
            elif not valid.all():
                raise ValueError(f"Expected nonnegative {prop}")
        values = w._array(values).contiguous()
        if entity in w._choices:
            if entity in w.split_slots:
                raise ValueError(f"Slot {entity!r} is a root alias; request a qualified choice")
            width = len(w.asset_ir(entity).links)
        else:
            width = len(self._binding(entity, prop).index.native_body_ids)
        if values.shape != (len(rows), width):
            raise ValueError(f"Expected {prop} with shape (selected envs, canonical bodies)")
        if not (newton_restitution or w.uses_ovphysx) and (not torch.isfinite(values).all() or (values < 0).any()):
            raise ValueError(f"Expected nonnegative {prop}")
        if not len(rows):
            return
        if entity in w._choices:
            for key, (slot, i) in w._slot_sources.items():
                if slot == entity:
                    active = w._choices[slot][rows] == i
                    if active.any():
                        self._set(key, prop, values[active], rows[active])
        else:
            self._set(entity, prop, values, rows)

    def _set(self, entity, prop, values, rows):
        w = self.world
        bind = self._binding(entity, prop)
        native, cols = bind.native, bind.index.native_body_ids
        if prop != "mass":
            if prop == "restitution" and w.uses_kit and (values > 1).any():
                raise ValueError("Restitution must lie in [0, 1]")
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
            import warp as wp

            data, groups, channels = self._materials(native, cols, prop)
            if any(not len(group) for group in groups):
                raise NotImplementedError(f"{w.backend_name}: {prop} needs colliders on every selected body")
            indices = rows.to(data.device)
            values = values.to(data.device)
            if w.uses_kit and prop == "restitution" and (data[indices, :, 2] < 0).any():
                raise NotImplementedError(f"{w.backend_name}: cannot overwrite compliant material with restitution")
            for column, group in enumerate(groups):
                idx = torch.as_tensor(list(group), dtype=torch.long, device=data.device)
                for channel in channels:
                    data[indices[:, None], idx, channel] = values[:, column, None]
            if w.uses_kit:
                native.root_view.set_material_properties(wp.from_torch(data.contiguous()),
                                                         wp.from_torch(indices.int().contiguous()))
            else:
                from newton import ModelFlags

                w.native.physics_manager.add_model_change(ModelFlags.SHAPE_PROPERTIES)
            return
        self.set_mass(native, cols, rows, values)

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
            view.set_attribute(_SHAPE_MATERIAL, wp.from_torch(data.contiguous()),
                               indices=wp.from_torch(indices.int().contiguous()))

    def _set_newton_restitution(self, view, groups, values, rows):
        from newton import ModelFlags

        w = self.world
        manager = w.native.physics_manager
        model = manager.get_model()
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

    def set_mass(self, native, cols, rows, values, *, scale_inertia=True):
        if (values <= 0).any():
            raise ValueError("Mass must be strictly positive")
        old_mass = native.data.body_mass.torch.reshape(self.world.batch_size, -1)[rows][:, list(cols)]
        if (old_mass <= 0).any():
            raise NotImplementedError(f"{self.world.backend_name}: cannot scale inertia for a massless body")
        inertia = native.data.body_inertia.torch[rows][:, list(cols)].reshape(*values.shape, 9)
        new_inertia = (inertia * (values / old_mass)[..., None]).contiguous() if scale_inertia else None
        body_ids = self.world._ids_tensor(cols)
        native.set_masses_index(masses=values.contiguous(), body_ids=body_ids, env_ids=rows)
        if new_inertia is not None:
            native.set_inertias_index(inertias=new_inertia, body_ids=body_ids, env_ids=rows)
