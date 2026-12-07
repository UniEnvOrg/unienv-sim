"""Genesis scene lifecycle and UniEnv state routing."""
from contextlib import nullcontext
from dataclasses import replace
from operator import index as integer_index
from pathlib import Path
from tempfile import TemporaryDirectory
import math

import genesis as gs
import numpy as np
import torch

from unienv_interface.backends.pytorch import PyTorchComputeBackend
from unienv_interface.space import BinarySpace, BoxSpace, DictSpace
from unienv_interface.space.space_utils.metadata_utils import metadata
from unienv_sim.assets._scale import scale_ir
from unienv_sim.assets.ir import Plane
from unienv_sim.scene.dist import Dist, Fixed
from unienv_sim.scene.sample import _mask_ids
from unienv_sim.state import fields as f
from unienv_sim.state.kinematics import body_poses_from_joints, mounted_camera_pose
from unienv_sim.state.layout import slot_asset_key, slot_entity, split_slot_assets
from unienv_sim.state.spaces import deformable_state_space, entity_state_space
from unienv_sim.world import EntityIndex, Renderer, SimWorld
from unienv_sim.world.backdrop import BACKDROP

from . import _native_options
from ._assets import physics_file, visual_files
from ._glb import restore_glb_materials
from ._segmentation import source_visuals
from ._logging import initialize
from ._upstream import is_initialized, reset_masked
from ._render import Cameras
from ._rng import preserve_rng, snapshot_rng
from ._rigid import Rigid, TARGETS, rotate
from .spec import BACKEND, PHYSICS


# The solver has no per-row geom masks. Reject out-of-envelope scenes rather
# than treating distant geometry as exactly disabled. Radii conservatively
# bound the cooked collision and render geometry about each native link.
_PARK_ENVELOPE = 1e4
_PARK_HEIGHT = 1e6


def _validate_structural_properties(scene):
    objects = [(obj.name, obj) for obj in scene.objects]
    objects.extend((slot_asset_key(slot.name, obj.name), obj) for slot in scene.slots for obj in slot.choices)
    for key, obj in objects:
        _restitution(key, obj)
        value = obj.scale.value if isinstance(obj.scale, Fixed) else obj.scale
        if isinstance(value, Dist):
            raise ValueError(f"Genesis ObjectSpec.scale on {key!r} is structural; use one uniform scale per build")
        value = np.asarray(value)
        if (value.shape not in ((), (3,)) or value.dtype.kind not in "iuf" or not np.isfinite(value).all()
                or np.any(value <= 0) or not np.all(value == value.flat[0])):
            raise ValueError(f"Genesis ObjectSpec.scale on {key!r} requires a positive uniform scalar or Vec3")


def _restitution(key, obj):
    value = getattr(obj, "restitution", None)
    value = value.value if isinstance(value, Fixed) else value
    if value is None:
        return None
    if isinstance(value, Dist):
        raise ValueError(f"Genesis {key!r}: ObjectSpec.restitution is set at build; per-environment restitution is unsupported")
    value = np.asarray(value)
    if value.shape != () or value.dtype.kind not in "iuf" or not 0. <= value < 1.:
        raise ValueError(f"Genesis {key!r}: mapped restitution must be a scalar in [0, 1)")
    return float(value)


def _apply_object_restitution(ir, value):
    if value is None:
        return ir
    return replace(ir, links=tuple(replace(link, collisions=tuple(
        replace(geom, contact=replace(geom.contact, restitution=value)) for geom in link.collisions)) for link in ir.links))


class GenesisWorld(SimWorld, Renderer):
    capabilities = PHYSICS
    render_capabilities = BACKEND.render.capabilities

    def __init__(self, scene=None, *, num_envs, device=None, seed=None, options=None):
        if scene is None:
            Renderer.__init__(self, num_envs=num_envs, device=device)
            self.options = {}
            self.render_pipeline = None
        else:
            _validate_structural_properties(scene)
            super().__init__(scene, num_envs=num_envs, device=device, seed=seed, options=options)
        self.backend = PyTorchComputeBackend
        self.device = torch.device(device or (gs.device if is_initialized(gs) else "cuda" if torch.cuda.is_available() else "cpu"))
        if self.device.type == "cuda" and self.device.index is None:
            self.device = torch.device("cuda", torch.cuda.current_device())
        self._scene = None
        self._files = None
        self._build_rng = None
        self._rng_seed = None
        self._cache = None
        self._all_rows = None
        self._target_columns = {}
        self._cameras = None
        self._space = None
        self._observe_contact_points = False
        self._contact_observers = []
        self._tactile_pads = {}
        self._wrench_sensors = {}
        self._park_bounds = None
        self._park_plan = {}
        self._park_target = None
        self._park_batch = None
        self._rigids = {}
        self._visuals = {}
        self._soft = {}
        self._soft_scene = None
        self._index = {}
        supported = {"timestep", "substeps", "rigid", "nyx_spp", "nyx_denoise", "logging_level", "pbd", "fem", "mpm", "sph", "sim", "coupler"}
        if self.options.keys() - supported:
            raise ValueError(f"Unknown Genesis options: {sorted(self.options.keys() - supported)}")
        if scene is not None:
            self.world_timestep = float(self.options.get("timestep", scene.control_dt / max(1, math.ceil(scene.control_dt / .002))))
            self._substeps = self.options.get("substeps", 1)
            if type(self._substeps) is not int or self._substeps < 1:
                raise ValueError("Genesis substeps must be a positive integer")
            self.world_subtimestep = self.world_timestep / self._substeps

    def _initialize(self):
        with torch.cuda.device(self.device) if self.device.type == "cuda" else nullcontext():
            initialize(backend=gs.cuda if self.device.type == "cuda" else gs.cpu, seed=self._rng_seed,
                       logging_level=self.options.get("logging_level", "warning"))
        if torch.device(gs.device) != self.device:
            raise RuntimeError(f"Genesis is already initialized on {gs.device}; requested {self.device}. "
                               "Use separate simulator processes for different Genesis devices.")

    @property
    def native(self):
        return self._scene

    @property
    def state_space(self):
        return self._with_controller_space(self._space)

    @property
    def index(self):
        return self._index

    def _rows(self, mask):
        if isinstance(mask, torch.Tensor):
            if mask.shape != (self.batch_size,) or mask.dtype != torch.bool:
                raise ValueError(f"Expected a boolean mask of shape ({self.batch_size},)")
            return mask.to(self.device).nonzero().flatten()
        if mask is None:
            if self._all_rows is None:
                self._all_rows = torch.arange(self.batch_size, device=self.device)
            return self._all_rows
        return torch.as_tensor(_mask_ids(mask, self.batch_size), dtype=torch.long, device=self.device)

    def _array(self, value, dtype=None):
        return self.backend.asarray(value, dtype=dtype or gs.tc_float, device=self.device)

    def _zeros(self, shape):
        return torch.zeros(shape, dtype=gs.tc_float, device=self.device)

    def seed_rng(self, seeds, mask=None):
        if mask is not None:
            raise ValueError("Genesis RNG is process-global and cannot be seeded with a mask")
        self._rng_seed = int(seeds) % (2**31)

    def _drop_scene(self):
        if self._scene is not None:
            self._scene.destroy()
        if self._cameras is not None:
            self._cameras.release()
        self._scene = None
        self._rigids.clear()
        self._target_columns.clear()
        self._visuals.clear()
        self._soft.clear()
        self._soft_scene = None
        self._cameras = None
        self._cache = None
        self._contact_observers.clear()
        self._observe_contact_points = False
        self._tactile_pads.clear()
        self._wrench_sensors.clear()
        self._park_bounds = None
        self._park_plan = {}
        self._park_target = None
        self._park_batch = None
        if self._files is not None:
            self._files.cleanup()
            self._files = None

    def close(self):
        super().close()
        self._drop_scene()
        self._compiled = False

    def build(self, scene, sample, physics_assets, visual_assets, roles):
        self._build_rng = None
        with preserve_rng():
            self._build(scene, sample, physics_assets, visual_assets, roles)
            if "physics" in roles:
                # Core calls build and compile separately; resume the seeded stream
                # in compile without exposing it to intervening application code.
                self._build_rng = snapshot_rng()

    def _build(self, scene, sample, physics_assets, visual_assets, roles):
        _validate_structural_properties(scene)
        if "physics" in roles:
            if "park" in self.slot_modes.values() and scene.deformables:
                raise ValueError("Genesis park slots with deformables cannot guarantee collision isolation; use reload")
            for slot in scene.slots:
                if self.slot_modes[slot.name] != "park":
                    continue
                for obj in slot.choices:
                    key = slot_asset_key(slot.name, obj.name)
                    ir = physics_assets[key].ir
                    if any(isinstance(g.geometry, Plane) for link in ir.links for g in link.collisions):
                        raise ValueError(f"Genesis park slot {key!r}: infinite plane collision cannot be parked safely; "
                                         "use reload or a bounded collider")
        self._drop_scene()
        self._initialize()
        self.roles = roles
        self.scene = scene
        self.physics_assets, self.visual_assets = physics_assets, visual_assets
        self._configure_slot_layouts(split_slot_assets(scene, physics_assets))
        self._slots_by_name = {slot.name: slot for slot in scene.slots}
        self._choices = {}
        self._loaded = {}
        self._unloaded = {}
        self._owner = {slot_entity(slot.name, obj.name): (slot.name, slot_asset_key(slot.name, obj.name))
                       for slot in scene.slots for obj in slot.choices}
        self._built_asset_scales = {}
        # Also record choices not currently loaded by a reload slot: portable
        # state and mount lookup use canonical geometry independent of selection.
        self._built_asset_irs = {}
        for key, handle in physics_assets.items():
            slot, sep, choice = key.partition("/")
            values = sample.values[key] if not sep else sample.values[slot]["choices"][choice]
            factor = self._scale(key, values)
            self._built_asset_scales[key] = factor
            self._built_asset_irs[key] = scale_ir(handle.ir, factor, preserve_density=True)
        self._files = TemporaryDirectory(prefix="unienv-genesis-")
        folder = Path(self._files.name)
        if "render" in roles:
            self._cameras = Cameras(self, scene, sample)
        args = self._cameras.scene_kwargs() if self._cameras else {}
        soft = None
        if scene.deformables:
            from ._soft import SoftScene

            soft = SoftScene(self, sample, "physics" in roles)
            args.update(soft.options)
        physics = "physics" in roles
        args = _native_options.scene_options(self, scene, physics, gs, args, soft)
        self._scene = gs.Scene(show_viewer=False, **args)
        if physics:
            _native_options.observe(self)
            from ._native.plane import add_plane

            for i, (key, spec, values, owner) in enumerate(self._iter_entities(sample)):
                handle = physics_assets[key]
                restitution = _restitution(key, spec)
                ir = _apply_object_restitution(handle.ir, restitution)
                if restitution is not None:
                    self._built_asset_irs[key] = _apply_object_restitution(self._built_asset_irs[key], restitution)
                visual = visual_assets[key] if self._cameras and self._cameras.variants else None
                scale = self._built_asset_scales[key]
                pose = values.get("base_pose", values.get("pose"))[0]
                fixed = spec.fixed_base if hasattr(spec, "fixed_base") else spec.fixed
                name = slot_entity(owner, spec.name) if owner else key
                native = add_plane(self._scene, name, ir, visual.ir if visual is not None else None,
                                   pose, scale, fixed, self.batch_size > 1)
                joint_names = {}
                path = None
                if native is None:
                    path = physics_file(handle, visual, folder / f"physics-{i}.urdf")
                    for item in handle.loss("urdf+glb").entries:
                        if item.action == "dropped" and item.feature in {"spatial_tendon", "tendon_actuator", "tendon_passive_force", "tendon_equality"}:
                            raise ValueError(f"Genesis {name!r}: {item.item}: {item.detail}")
                    morph = gs.morphs.URDF(file=str(path), pos=tuple(pose[:3]), quat=tuple(pose[3:]), fixed=fixed,
                                           align=False, scale=scale, merge_fixed_links=False, default_armature=0.,
                                           batch_fixed_verts=self.batch_size > 1,
                                           visualization=visual is not None)
                    sources = source_visuals(path) if visual is not None and "visual" in self._cameras.segmentation.ids else {}
                    sampled_friction = {b.target for b in self._override_plans.get(key, ())
                                        if b.scope == "geom" and b.field == "friction"}
                    native, joint_names = self._create_native(morph, name, ir, sampled_friction)
                self._loaded[key] = (native, self._built_asset_irs[key], joint_names)
                if visual is not None:
                    for link in ir.links:
                        source = None if path is None else sources.get(link.name, ())
                        self._cameras.segmentation.bind(native, key, link, source)
        else:
            self._build_visual_only(sample, folder)
        if soft:
            soft.add(self._scene, self._cameras if self._cameras and self._cameras.variants else None)
            self._soft = soft.bindings
        self._soft_scene = soft
        if self._cameras:
            self._add_backdrop(folder)
            self._cameras.add(self._scene)
        if "physics" not in roles:
            self._build_native_scene()
            self._cameras.finalize(self._scene)
            self._sync_state = {}

    def _iter_entities(self, sample):
        for spec in (*self.scene.robots, *self.scene.objects):
            yield spec.name, spec, sample.values[spec.name], None
        for slot in self.scene.slots:
            values = sample.values[slot.name]
            choices = values["choice"]
            self._choices[slot.name] = self._array(choices, torch.int32)
            mode = self.slot_modes[slot.name]
            if mode == "reload" and not np.all(choices == choices[0]):
                raise ValueError(f"Genesis reload slot {slot.name!r} must select one choice for the whole batch")
            for i, spec in enumerate(slot.choices):
                if mode == "reload" and i != choices[0]:
                    continue
                yield slot_asset_key(slot.name, spec.name), spec, values["choices"][spec.name], slot.name

    def _scale(self, name, values):
        scale = np.asarray(values.get("scale", 1.))
        result = float(scale.reshape(-1)[0])
        if not np.all(scale == result) or not np.isfinite(result) or result <= 0:
            raise ValueError(f"Genesis requires one positive uniform scale at build for {name!r}")
        return result

    def _create_native(self, morph, name, ir, sampled_friction=()):
        from ._native.description import add_rigid

        return add_rigid(self._scene, morph, name, ir, sampled_friction)

    def prepare(self, mask=None):
        # Genesis allocates its batched solver in build(), after node prepare hooks.
        pass

    def _build_native_scene(self):
        if self._cameras and "batch" in self._cameras.variants:
            from ._madrona_cache import madrona_kernel_cache

            with madrona_kernel_cache(self.device):
                self._scene.build(n_envs=self.batch_size)
        else:
            self._scene.build(n_envs=self.batch_size)

    def compile(self):
        rng, self._build_rng = self._build_rng, None
        with preserve_rng(rng):
            self._compile()

    def _compile(self):
        self._build_native_scene()
        if self._soft_scene:
            self._soft_scene.finish(self._scene)
        self._rigids = {key: Rigid(native, ir, self, joint_names=names, asset_key=key) for key, (native, ir, names) in self._loaded.items()}
        self._combined_drives = tuple(bind for bind in self._rigids.values() if bind.force_drives)
        self._valid_contacts = torch.zeros(self.batch_size, dtype=torch.bool, device=self.device)
        self._space, self._index = self._schemas()
        self._apply_properties(self.sampled_scene(), self._rows(None))
        if "park" in self.slot_modes.values():
            self._bind_park_bounds()
        if self._cameras:
            self._cameras.finalize(self._scene)

    def _bind_park_bounds(self):
        ids, radii, groups, planes = [], [], {}, []
        variant = {slot_asset_key(slot.name, obj.name): (slot.name, i)
                   for slot in self.scene.slots if self.slot_modes[slot.name] == "park"
                   for i, obj in enumerate(slot.choices)}
        for key, bind in self._rigids.items():
            for link in bind.native.links:
                radius = 0.
                for geom in link.geoms:
                    if geom.type == gs.GEOM_TYPE.PLANE:
                        planes.append(geom.idx)
                    else:
                        radius = max(radius, np.linalg.norm(geom.desc.mesh.verts, axis=-1).max(initial=0.)
                                     + np.linalg.norm(geom.desc.pos))
                for geom in link.vgeoms:
                    radius = max(radius, np.linalg.norm(geom.desc.vmesh.verts, axis=-1).max(initial=0.)
                                 + np.linalg.norm(geom.desc.pos))
                if not np.isfinite(radius) or radius >= _PARK_ENVELOPE:
                    raise ValueError(f"Genesis park link {key}/{link.name}: geometry is outside the {_PARK_ENVELOPE:g} m safety envelope")
                group = variant.get(key)
                if group is not None:
                    groups.setdefault(group, []).append(len(ids))
                ids.append(link.idx)
                radii.append(radius)
        t = lambda values: torch.as_tensor(values, device=self.device, dtype=torch.long)
        groups = [(name, choice, cols, self._park_pose(name, choice, 1)[0, :3])
                  for (name, choice), cols in groups.items()]
        self._park_bounds = t(ids), self._array(radii), groups, t(planes)
        for name, choice, *_ in groups:
            self._park_plan[name] = None

    def _prepare_park_plan(self):
        if self._park_target is not None and all(p is not None for p in self._park_plan.values()):
            return
        ids, _, groups, _ = self._park_bounds
        for name, plan in self._park_plan.items():
            if plan is not None:
                continue
            choices = self._choices[name]
            rows = self._rows(None)
            self._park_plan[name] = [
                (i, self._rigids[slot_asset_key(name, obj.name)], inactive, self._park_pose(name, i, len(inactive)))
                for i, obj in enumerate(self._slots_by_name[name].choices) if len(inactive := rows[choices != i])]
        # Structural assignment is updated outside the hot path; reuse the
        # full per-link bounds until a portable slot switch changes a row.
        target = self._zeros((self.batch_size, len(ids), 3))
        for name, choice, cols, park in groups:
            target[:, cols] = torch.where((self._choices[name] == choice)[:, None, None], 0., park)
        self._park_target = target
        # Only combine repins if every row was going to have its contacts
        # invalidated anyway, and no unrelated body can be woken. Read/write
        # just the candidate coordinates through the public rigid solver API.
        entries = [item for plan in self._park_plan.values() for item in plan]
        self._park_batch = None
        if (self.device.type != "cuda" or self._scene.options.rigid.use_hibernation
                or self._scene.options.sim.requires_grad
                or not entries or not all(len(bind.root_dofs) for _, bind, _, _ in entries)
                or not any(sum(len(item[2]) for item in plan) >= self.batch_size for plan in self._park_plan.values())):
            return
        qs, dofs, slices = [], [], []
        for _, bind, rows, pose in entries:
            q_width = len(bind._park_columns)
            v_width = bind.native.n_dofs
            slices.append((bind, rows, pose, slice(len(qs), len(qs) + q_width), slice(len(dofs), len(dofs) + v_width)))
            qs.extend(bind._park_columns)
            dofs.extend(range(bind.native.dof_start, bind.native.dof_end))
        self._park_batch = tuple(qs), tuple(dofs), slices

    def _repin_slots(self):
        if self._park_batch is not None:
            qs, dofs, slices = self._park_batch
            solver = self._scene.rigid_solver
            qpos, velocity = solver.get_qpos(qs), solver.get_dofs_velocity(dofs)
            for bind, rows, pose, qslice, vslice in slices:
                if len(bind.qs):
                    pose = torch.cat((pose, bind.saved[f.JOINT_POS][rows]), dim=-1)
                qpos[rows, qslice] = pose
                velocity[rows, vslice] = 0.
            solver.set_dofs_velocity(velocity, dofs, skip_forward=True)
            solver.set_qpos(qpos, qs)
            return
        for plan in self._park_plan.values():
            for _, bind, rows, pose in plan:
                bind.repin(rows, pose)

    def _check_park_bounds(self):
        if self._park_bounds is None:
            return
        self._prepare_park_plan()
        ids, radii, _, planes = self._park_bounds
        if not len(ids):
            return
        solver = self._scene.rigid_solver
        pos = solver.get_links_pos(ids)
        bounded = ((pos - self._park_target).abs().amax(-1) + radii < _PARK_ENVELOPE).all()
        if len(planes):
            quat = solver.get_geoms_quat(planes)
            normal = rotate(quat, quat.new_tensor((0., 0., 1.)).expand_as(quat[..., :3]))
            position = solver.get_geoms_pos(planes)
            planes_valid = ((normal[..., :2].abs() < 1e-6).all() & (normal[..., 2] > 0.).all()
                            & (position.abs() < _PARK_ENVELOPE).all())
            if not bool(bounded & planes_valid):
                if not bool(bounded):
                    raise ValueError(f"Genesis park safety envelope exceeded ({_PARK_ENVELOPE:g} m around the scene or park pose); use reload")
                raise ValueError("Genesis park slots require horizontal upward-facing infinite planes near the scene; use reload")
        elif not bool(bounded):
            raise ValueError(f"Genesis park safety envelope exceeded ({_PARK_ENVELOPE:g} m around the scene or park pose); use reload")

    def _schemas(self):
        xp = self.backend

        def schema(ir):
            return entity_state_space(ir, self.batch_size, backend=xp, device=self.device, dtype=gs.tc_float,
                                      body_pose=ir is not None)

        spaces, index = {}, {}
        for entity in (*self.scene.robots, *self.scene.objects):
            bind = self._rigids[entity.name]
            spaces[entity.name], index[entity.name] = schema(bind.ir), bind.index
        for slot in self.scene.slots:
            name = slot.name
            split = name in self.split_slots
            representative = self.asset_ir(slot_asset_key(name, slot.choices[0].name))
            spaces[name] = schema(None if split else representative)
            spaces[name][f.SLOT_CHOICE] = BoxSpace(xp, low=0, high=len(slot.choices) - 1, shape=(self.batch_size,),
                dtype=torch.int32, device=self.device, metadata=metadata("slot_choice", choices=[c.name for c in slot.choices]))
            index[name] = EntityIndex((), (name,), (), ())
            for i, obj in enumerate(slot.choices):
                key = slot_asset_key(name, obj.name)
                bind = self._rigids.get(key)
                if split:
                    sub = slot_entity(name, obj.name)
                    spaces[sub] = schema(self.asset_ir(key))
                    spaces[sub][f.ACTIVE] = BinarySpace(xp, (self.batch_size,), device=self.device, metadata=metadata("active"))
                    if bind is not None:
                        index[sub] = bind.index
                    else:
                        ir = self.asset_ir(key)
                        index[sub] = EntityIndex(tuple(j.name for j in ir.movable_joints), tuple(l.name for l in ir.links), (), ())
                        self._unloaded[sub] = {field: self._zeros(spaces[sub][field].shape) for field in spaces[sub].keys()
                                               if field not in (f.ACTIVE, f.BODY_POSE)}
                elif bind is not None and (i == 0 or not index[name].native_body_ids):
                    index[name] = bind.index
            if not split and f.JOINT_POS in spaces[name].keys():
                variants = [schema(self.asset_ir(slot_asset_key(name, obj.name)))[f.JOINT_POS] for obj in slot.choices]
                base = variants[0]
                spaces[name][f.JOINT_POS] = BoxSpace(xp, low=torch.stack([s.low for s in variants]).amin(0),
                    high=torch.stack([s.high for s in variants]).amax(0), shape=base.shape, dtype=base.dtype,
                    device=self.device, metadata=base.metadata)
        for name, bind in self._soft.items():
            spaces[name] = deformable_state_space(bind.spec, bind.rest, self.batch_size, backend=xp,
                                                  device=self.device, dtype=gs.tc_float)
            index[name] = EntityIndex((), ("surface",), (), ())
        return DictSpace(xp, spaces, device=self.device), index

    def _bindings(self, entity, rows):
        """Yield physical variants and their packed-row selector in canonical row order."""
        if entity in self._slots_by_name:
            for i, obj in enumerate(self._slots_by_name[entity].choices):
                bind = self._rigids.get(slot_asset_key(entity, obj.name))
                if bind is not None:
                    yield bind, self._choices[entity][rows] == i
        else:
            key = self._owner[entity][1] if entity in self._owner else entity
            bind = self._rigids.get(key)
            if bind is None:
                raise ValueError(f"Genesis entity {entity!r} is not loaded")
            yield bind, torch.ones(len(rows), dtype=torch.bool, device=self.device)

    def state(self, mask=None, *, include_native=False):
        if self._cache is None:
            rows = self._rows(None)
            state = {name: bind.read(None) for name, bind in self._rigids.items() if "/" not in name or name in self.scene.entity_names()}
            for name, slot in self._slots_by_name.items():
                space = self._space[name]
                alias = {field: self._zeros(space[field].shape) for field in space.keys() if field != f.SLOT_CHOICE}
                for i, choice in enumerate(slot.choices):
                    key = slot_asset_key(name, choice.name)
                    active = self._choices[name] == i
                    bind = self._rigids.get(key)
                    if bind is not None:
                        fields = bind.read(None)
                        for field in alias:
                            alias[field][active] = fields[field][active]
                    elif name in self.split_slots:
                        sub = slot_entity(name, choice.name)
                        fields = {key: value.clone() for key, value in self._unloaded[sub].items()}
                        fields[f.BODY_POSE] = body_poses_from_joints(self.asset_ir(sub), fields[f.ROOT_POSE],
                            fields.get(f.JOINT_POS), backend=self.backend, device=self.device)
                    if name in self.split_slots:
                        state[slot_entity(name, choice.name)] = {**fields, f.ACTIVE: active}
                state[name] = {**alias, f.SLOT_CHOICE: self._choices[name].clone()}
            state.update({name: bind.read(rows) for name, bind in self._soft.items()})
            self._cache = state
        rows = self._rows(mask)
        packed = self._cache if mask is None else {
            entity: {key: value[rows] for key, value in data.items()} for entity, data in self._cache.items()}
        state = self._with_controller_state(packed, mask)
        if include_native and self._scene.sim.mpm_solver.is_active:
            from ._soft import read_mpm_native

            return {**state, f.NATIVE: {"genesis": {"mpm": read_mpm_native(self._scene, rows)}}}
        return state

    def _checked(self, fields, rows):
        checked = {}
        for name, data in fields.items():
            space = self._space[name]
            out = checked[name] = {}
            for key, value in data.items():
                if key in (f.BODY_POSE, f.BODY_TWIST):
                    continue  # derived
                leaf = space[key]
                value = self.backend.asarray(value, device=self.device)
                if tuple(value.shape) != (len(rows), *leaf.shape[1:]):
                    raise ValueError(f"Invalid packed shape for {name}.{key}: {tuple(value.shape)}")
                if key == f.ACTIVE and value.dtype != torch.bool:
                    raise ValueError(f"{name}.active must be boolean")
                if key == f.SLOT_CHOICE and ((value != value.to(torch.int32)) | (value < 0) | (value >= len(self._slots_by_name[name].choices))).any():
                    raise ValueError(f"Invalid Genesis slot choice for {name!r}")
                if name in self._soft and not torch.isfinite(value).all():
                    raise ValueError(f"Non-finite Genesis state for {name}.{key}")
                if (key == f.ROOT_POSE and self._park_bounds is not None and
                        not bool((value[:, :3].abs() < _PARK_ENVELOPE).all())):
                    raise ValueError(f"Genesis park root {name!r} leaves the {_PARK_ENVELOPE:g} m safety envelope; use reload")
                out[key] = value.to(leaf.dtype)
        return checked

    def write_state(self, fields, mask=None):
        write_native = None
        if f.NATIVE in fields:
            from ._soft import stage_mpm_native

            native = fields[f.NATIVE]
            if set(native) != {"genesis"} or set(native["genesis"]) != {"mpm"}:
                raise ValueError("genesis: expected an MPM _native payload")
            write_native = stage_mpm_native(self._scene, self._rows(mask), native["genesis"]["mpm"])
            fields = {key: value for key, value in fields.items() if key != f.NATIVE}
        fields, commit_controller = self._stage_controller_write(fields, mask)
        rows = self._rows(mask)
        updates = self._checked(fields, rows)
        for name in self._soft.keys() & updates.keys():
            self._soft[name].validate_write(rows, updates[name])
        if not len(rows) or not updates:
            if write_native:
                write_native()
            commit_controller()
            return
        changes = {}
        for name, slot in self._slots_by_name.items():
            if name not in updates and not any(slot_entity(name, o.name) in updates for o in slot.choices):
                continue
            alias = updates.get(name, {})
            chosen = alias.get(f.SLOT_CHOICE, self._choices[name][rows]).clone()
            explicit = torch.full_like(chosen, f.SLOT_CHOICE in alias, dtype=torch.bool)
            for i, obj in enumerate(slot.choices):
                active = updates.get(slot_entity(name, obj.name), {}).get(f.ACTIVE)
                if active is not None:
                    if torch.any(active & explicit & (chosen != i)):
                        raise ValueError(f"Conflicting active choices for {name!r}")
                    chosen[active] = i
                    explicit |= active
            for i, obj in enumerate(slot.choices):
                active = updates.get(slot_entity(name, obj.name), {}).get(f.ACTIVE)
                if active is not None and not torch.equal(active, chosen == i):
                    raise ValueError(f"Genesis slot {name!r} needs exactly one active choice per environment")
            if self.slot_modes[name] == "reload" and not torch.equal(chosen, self._choices[name][rows]):
                raise ValueError(f"Genesis slot {name!r} requires a full reload to change choices")
            changes[name] = chosen
        # Validate all roots before writing anything. A slot alias targets only
        # the newly selected variant, whereas a qualified write targets that
        # variant directly, even when it is currently parked.
        fixed_twists = []
        for name, data in updates.items():
            twist = data.get(f.ROOT_TWIST)
            if twist is None:
                continue
            if name in self._slots_by_name:
                for i, obj in enumerate(self._slots_by_name[name].choices):
                    if obj.fixed:
                        fixed_twists.append((name, twist[changes[name] == i]))
            elif name in self._owner:
                slot_name, asset_key = self._owner[name]
                if any(obj.fixed and slot_asset_key(slot_name, obj.name) == asset_key
                       for obj in self._slots_by_name[slot_name].choices):
                    fixed_twists.append((name, twist))
            elif name in self._rigids and not len(self._rigids[name].root_dofs):
                fixed_twists.append((name, twist))
        if fixed_twists:
            invalid = torch.stack([(twist != 0).any() for _, twist in fixed_twists])
            if invalid.any():
                name = fixed_twists[int(invalid.to(torch.int32).argmax())][0]
                raise ValueError(f"Genesis: cannot set nonzero twist on fixed root {name!r}")
        for name, data in updates.items():
            if name not in self._slots_by_name and name not in self._owner:
                if name in self._rigids:
                    self._rigids[name].write(None if mask is None else rows, data)
                elif name in self._soft:
                    self._soft[name].write(rows, data)
                elif f.ACTIVE not in data or torch.any(data[f.ACTIVE]):
                    raise ValueError(f"Genesis entity {name!r} is not loaded")
        for name, chosen in changes.items():
            self._choices[name][rows] = chosen
            if name in self._park_plan:
                self._park_plan[name] = None
            alias = updates.get(name, {})
            for i, obj in enumerate(self._slots_by_name[name].choices):
                bind = self._rigids.get(slot_asset_key(name, obj.name))
                sub = slot_entity(name, obj.name)
                actual = {k: v for k, v in updates.get(sub, {}).items() if k != f.ACTIVE}
                if bind is None:
                    for field, value in actual.items():
                        self._unloaded[sub][field][rows] = value
                    continue
                active = chosen == i
                bind.unpark(rows)
                bind.write(rows, actual)
                bind.write(rows[active], {k: v[active] for k, v in alias.items() if k != f.SLOT_CHOICE})
                if self.slot_modes[name] == "park":
                    self._park(bind, name, i, rows[~active], capture=True)
        if write_native:
            write_native()
        self._valid_contacts[rows] = False
        self._cache = None
        if self._cameras and any(data.keys() - TARGETS.values() for data in updates.values()):
            self._cameras.geometry_changed()
        commit_controller()

    def set_actuator_targets(self, entity, kind, values, actuator_ids=None, mask=None):
        key = TARGETS[kind]
        rows = self._rows(mask)
        ir = self.asset_ir(entity)
        ids = [integer_index(i) for i in actuator_ids] if actuator_ids is not None else [i for i, a in enumerate(ir.actuators) if a.kind == kind]
        if len(ids) != len(set(ids)) or any(i < 0 or i >= len(ir.actuators) or ir.actuators[i].kind != kind for i in ids):
            raise ValueError(f"Invalid {kind} actuator IDs {ids} for {entity!r}")
        values = self._array(values)
        if values.shape != (len(rows), len(ids)):
            raise ValueError(f"Invalid packed actuator target shape: {tuple(values.shape)}")
        if not ids or not len(rows):
            return
        plan_key = (entity, kind, tuple(ids))
        columns = self._target_columns.get(plan_key)
        if columns is None:
            columns = self._target_columns[plan_key] = torch.tensor(ids, device=self.device)
        if entity in self._rigids and mask is None:
            bind = self._rigids[entity]
            bind.targets[key][:, columns] = values
            bind.apply_targets(None, kind=kind)
            self._cache = None
            return
        for binding, selected in self._bindings(entity, rows):
            chosen = rows[selected]
            if not len(chosen):
                continue
            binding.targets[key][chosen[:, None], columns] = values[selected]
            if binding.saved is not None:
                binding.saved[key][chosen[:, None], columns] = values[selected]
            binding.apply_targets(chosen, kind=kind)
        self._cache = None

    def _park_pose(self, slot, choice, nrows):
        p = super()._park_pose(slot, choice, nrows).clone()
        p[:, 2] = _PARK_HEIGHT  # above the half-space of every allowed analytic plane
        return p

    def _park(self, bind, slot, choice, rows, *, capture, pose=None):
        if len(rows):
            pose = self._park_pose(slot, choice, len(rows)) if pose is None else pose
            bind.freeze(rows, pose, capture=capture)

    def park_slot_choice(self, slot, choice, pose, mask):
        key = slot_asset_key(slot, self._slots_by_name[slot].choices[choice].name)
        bind = self._rigids[key]
        rows = self._rows(mask)
        self._park(bind, slot, choice, rows, capture=bind.saved is None, pose=pose)
        self._valid_contacts[rows] = False
        self._cache = None
        if self._cameras:
            self._cameras.geometry_changed()

    def reset_envs(self, mask=None):
        rows = self._rows(mask)
        if len(rows):
            if self._soft and len(rows) < self.batch_size:
                    reset_masked(self._scene, rows)
            else:
                self._scene.reset(envs_idx=rows if mask is not None else None)
            for bind in self._rigids.values():
                if bind.last_parked is not None:
                    bind.last_parked[rows] = False
            self._valid_contacts[rows] = False
            self._cache = None
            if self._cameras:
                self._cameras.geometry_changed()

    def build_report(self):
        report = super().build_report()
        if self._soft:
            grids = {}
            for model in sorted({bind.model for bind in self._soft.values()} & {"pbd", "sph"}):
                solver = getattr(self._scene.sim, f"{model}_solver")
                cells = tuple(int(n) for n in solver.hash_grid_res)
                grids[model] = dict(hash_grid_cells=list(cells), hash_grid_cell_size_m=float(solver.hash_grid_cell_size),
                                    hash_grid_slots=math.prod(cells),
                                    source="option" if "hash_grid_res" in self.options.get(model, {}) else "auto")
            if grids:
                report["genesis_hash_grids"] = grids
        return report

    def _deformable_report(self):
        from unienv_sim.world._build_report import DEFORMABLE_RULES

        report = super()._deformable_report()
        for name, bind in self._soft.items():
            row = report[name]
            row.update(solver=bind.model, topology="exact", rest_geometry=bind.rest.signature,
                       coupler="legacy", coupling="two_way")
            if bind.model == "pbd" and bind.mesh:
                item = DEFORMABLE_RULES.decide("deformable.material.pbd", f"deformable/{name}", subject=name,
                    consumer=f"{self.backend_name}:physics", role="physics",
                    detail="No independent membrane shear; rigid contact is normal-only under the legacy coupler")
                row["fallbacks"].append(item.to_metadata())
        return report

    def _physics_adapter_decisions(self):
        from ._asset_parity import PHYSICS_ADAPTER_RULES

        consumer = f"{self.backend_name}:physics"
        def decision(rule, subject, detail):
            return PHYSICS_ADAPTER_RULES.decide(f"physics.genesis.{rule}", subject, detail=detail,
                                                  consumer=consumer, role="physics")

        for key, (_, ir, _) in self._loaded.items():
            for link in ir.links:
                for geom in link.collisions:
                    if geom.contact.restitution:
                        yield decision("restitution", f"entity/{key}/{link.name}/{geom.name}",
                                       "Damping-ratio mapping with a substep stability floor; rebound also depends on the other collider")
            if self._substeps > 1 and key in self._rigids and self._rigids[key].force_drives:
                yield decision("feedback", f"entity/{key}", f"adapter feedback evaluated once per {self._substeps} substeps")
        for name, sensor in self._sensor_choices.items():
            if sensor["kind"] == "ForceTorque" and sensor["computed"] == "derived":
                entity, link = sensor["config"]["mount"]
                yield decision("wrench", f"sensor/{name}", f"{entity}/{link}: post-step sample excludes unreported "
                               "applied forces and moments, including rigid-soft coupling")

    def bind_deformable_attachments(self, mask=None):
        rows = self._rows(mask)
        if len(rows):
            for bind in self._soft.values():
                bind.attach(rows, self._rigids)

    def apply_reset_sample(self, sample, mask=None):
        rows = self._rows(mask)
        self._apply_properties(sample, rows)
        if self._cameras:
            self._cameras.update(sample, rows)

    def _apply_properties(self, sample, rows):
        from .components import apply_sampled_overrides, apply_sampled_properties

        apply_sampled_properties(self, sample, rows)
        apply_sampled_overrides(self, sample, rows)

    def _sensor_motion(self, entity, link):
        from .sensors import motion

        return motion(self, entity, link)

    def _sensor_joint_effort(self, entity, names):
        from .sensors import effort

        return effort(self, entity, names)

    def _sensor_tactile(self, entity, link, pose, size, shape, depth):
        from .sensors import tactile

        return tactile(self, entity, link, pose, size, shape, depth)

    def _sensor_wrench(self, entity, link):
        from .sensors import wrench

        return wrench(self, entity, link)

    def step(self):
        self._check_park_bounds()
        for bind in self._combined_drives:
            bind.apply_combined_forces()
        self._scene.step()
        self._check_park_bounds()
        if self._observe_contact_points or self._wrench_sensors:
            contacts = self._scene.rigid_solver.collider.get_contacts(is_padded=True)
            valid = torch.arange(contacts["link_a"].shape[1], device=self.device)[None] < contacts["n_contacts"][:, None]
            if self._observe_contact_points:
                for observer in self._contact_observers:
                    if observer.max_points:
                        observer.capture_points(contacts, valid)
            for capture, _ in self._wrench_sensors.values():
                capture(contacts, valid)
        if "park" in self.slot_modes.values():
            # Genesis invalidates the native contact buffer for an environment
            # when any qpos in it is written. Preserve the completed step's
            # contacts before pinning inactive variants back at their park poses.
            for observer in self._contact_observers:
                observer.capture_forces()
            for pad in self._tactile_pads.values():
                pad.capture()
        self._repin_slots()
        self._valid_contacts.fill_(True)
        self._cache = None
        return self.world_timestep

    def _add_backdrop(self, folder):
        handle = self.visual_assets.get(BACKDROP)
        if handle is None:
            return
        pose = self._backdrop_geometry["mesh_pose"]
        ir = handle.ir
        coords = torch.tensor([[*pose.position, *pose.quat]], dtype=gs.tc_float, device=self.device)
        q = body_poses_from_joints(ir, coords, None, backend=self.backend, device=self.device)
        links = {link.name: (i, link) for i, link in enumerate(ir.links)}
        for name, path in visual_files(handle, folder, BACKDROP):
            i, link = links[name]
            position = q[0, i].tolist()
            entity = self._scene.add_entity(gs.morphs.URDF(file=str(path), fixed=True, collision=False,
                pos=tuple(position[:3]), quat=tuple(position[3:]), merge_fixed_links=False,
                batch_fixed_verts=self.batch_size > 1), name=f"{BACKDROP}:{name}")
            restore_glb_materials(entity.desc)
            source = source_visuals(path)[name] if "visual" in self._cameras.segmentation.ids else None
            self._cameras.segmentation.bind(entity, BACKDROP, link, source)

    def _build_visual_only(self, sample, folder):
        from ._native.plane import add_plane

        # Each visible link is an independent kinematic root; sync consumes canonical link
        # poses instead of trying to run the other simulator's articulation in Genesis.
        deformables = {spec.name for spec in self.scene.deformables}
        for i, (key, handle) in enumerate(self.visual_assets.items()):
            if key in deformables or key == BACKDROP:
                continue
            owner = next((slot.name for slot in self.scene.slots if any(slot_asset_key(slot.name, obj.name) == key
                         for obj in slot.choices)), None)
            values = sample.values[key] if owner is None else sample.values[owner]["choices"][key.split("/", 1)[1]]
            scale = self._scale(key, values)
            plane = add_plane(self._scene, key, None, handle.ir, (0., 0., 0., 1., 0., 0., 0.),
                              scale, True, self.batch_size > 1)
            if plane is not None:
                sources = [(handle.ir.root, plane)]
                self._cameras.segmentation.bind(plane, key, handle.ir.links[0], None)
            else:
                sources = []
                for link, path in visual_files(handle, folder, i):
                    native = self._scene.add_entity(gs.morphs.URDF(file=str(path), fixed=True, collision=False, scale=scale,
                        merge_fixed_links=False, batch_fixed_verts=self.batch_size > 1), name=f"{key}:{link}")
                    restore_glb_materials(native.desc)
                    sources.append((link, native))
                    canonical = next(item for item in handle.ir.links if item.name == link)
                    source = source_visuals(path)[link] if "visual" in self._cameras.segmentation.ids else None
                    self._cameras.segmentation.bind(native, key, canonical, source)
            self._visuals[key] = (owner, sources, [link.name for link in handle.ir.links])

    def sync(self, state, mask=None):
        if "physics" in self.roles:
            return
        rows = self._rows(mask)
        if not len(rows):
            return
        self._sync_state = {entity: {key: self._array(value, torch.int32 if key == f.SLOT_CHOICE else None)
                                     for key, value in data.items() if key in {f.BODY_POSE, f.ROOT_POSE, f.SLOT_CHOICE}}
                            for entity, data in state.items() if f.ROOT_POSE in data}
        self._sync_rows = rows
        for key, bind in self._soft.items():
            if key in state:
                data = {k: self._array(v, torch.bool if k == f.PARTICLE_ACTIVE else None)
                        for k, v in state[key].items()}
                # Split rendering does not advance the copy's solver, so the
                # rendering extent need not lie in its integration domain.
                bind.write(rows, data)
        for key, (owner, parts, names) in self._visuals.items():
            entity = key
            visible = torch.ones(len(rows), dtype=torch.bool, device=self.device)
            if owner is not None:
                slot = self._slots_by_name[owner]
                i = next(i for i, obj in enumerate(slot.choices) if slot_asset_key(owner, obj.name) == key)
                visible = self._array(state[owner][f.SLOT_CHOICE], torch.int32) == i
                entity = slot_entity(owner, slot.choices[i].name) if owner in self.split_slots else owner
            data = self._sync_state[entity]
            poses = data.get(f.BODY_POSE, data[f.ROOT_POSE][:, None, :])
            for name, link in parts:
                pose = poses[:, names.index(name)]
                pos = torch.where(visible[:, None], pose[:, :3], pose.new_tensor((1.e6, 1.e6, -1.e6)))
                link.set_pos(pos, rows, skip_forward=True)
                link.set_quat(pose[:, 3:], rows)
        if self._cameras:
            self._cameras.geometry_changed()

    def _mounted_camera(self, mount, local, rows):
        entity = mount[0]
        if "physics" in self.roles:
            mask = torch.zeros(self.batch_size, dtype=torch.bool, device=self.device)
            mask[rows] = True
            state = self.state(mask=mask)

            def bodies(name, snapshot):
                return self.body_poses(name, snapshot)
        else:
            src = self._sync_state[entity]
            pos = torch.searchsorted(self._sync_rows, rows)
            state = {entity: {key: value[pos] for key, value in src.items()}}

            def bodies(name, snapshot):
                data = snapshot[name]
                return data.get(f.BODY_POSE, data[f.ROOT_POSE][:, None, :])

        return mounted_camera_pose(mount, local, state, asset_ir=self.asset_ir, body_poses=bodies,
                                   slots=self._slots_by_name, split_slots=self.split_slots,
                                   backend=self.backend, device=self.device)

    def update_scene(self, sample, mask=None):
        if self._cameras:
            self._cameras.update(sample, self._rows(mask))

    def _parity_render_decisions(self, sample, variants):
        from unienv_sim.world._build_report import OUTPUT_RULES, output_id
        from unienv_sim.world.renderer import Renderer

        rows = Renderer._parity_render_decisions(self, sample, variants)
        if self._cameras is None:
            return rows
        for camera, routes in self._render_routes.items():
            for variant in variants:
                outputs = [out for out, v in routes if v == variant]
                args = dict(subject=camera, consumer=f"genesis.{variant}", role="render")
                if outputs and self._cameras.resampled(camera, variant):
                    item = OUTPUT_RULES.decide("output.camera.intrinsics.resample", f"camera/{camera}",
                        detail="at most half a native pixel of ray displacement per axis", **args)
                    rows.append({**item.to_metadata(), "outputs": [output_id(camera, out) for out in sorted(outputs)]})
                if "normals" in outputs:
                    subject = output_id(camera, "normals")
                    item = OUTPUT_RULES.decide("output.normals.depth", subject,
                        detail="planar interiors are exact up to depth precision; boundaries may mix triangles", **args)
                    rows.append({**item.to_metadata(), "outputs": [subject]})
        return rows

    def output_metadata(self, camera, output, renderer):
        data = dict(self._cameras.metadata[renderer]) if self._cameras is not None else {}
        if output == "normals":
            data.update(invalid="nan", frame="camera")
        return data

    def update_render_lighting(self, sample):
        if self._cameras:
            self._cameras.update_lighting(sample)

    def render(self, requests, mask=None):
        rows = self._rows(mask)
        if self._park_bounds is not None and len(rows):
            self._check_park_bounds()
            for name in requests:
                pose = self._cameras.transform(name, rows)[..., :3, 3]
                if not bool((pose.abs().amax(-1) + self._cameras.far(name) < _PARK_ENVELOPE).all()):
                    raise ValueError(f"Genesis camera {name!r} leaves the park visibility safety envelope; use reload")
        return self._cameras.render(requests, rows)
