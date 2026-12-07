"""Isaac Lab 3 World and Renderer on the shared USD scene pipeline."""
import math
from functools import lru_cache, partial
from types import MappingProxyType

import numpy as np
import torch
from unienv_interface.backends.pytorch import PyTorchComputeBackend
from unienv_interface.space import BinarySpace, BoxSpace, DictSpace
from unienv_interface.space.space_utils.metadata_utils import proprio_metadata

from unienv_sim.state import fields as f
from unienv_sim.state.layout import joint_slices, slot_asset_key, slot_entity
from unienv_sim.state.kinematics import body_poses_from_joints, compose_pose
from unienv_sim.state.spaces import entity_state_space
from unienv_sim.world import Renderer, SimWorld
from unienv_sim.world.index import EntityIndex

from . import _native_options
from ._binding import Binding, TARGET, xyzw
from ._runtime import launch
from ._scale import ScaledAsset, scaled, scene_scales
from .spec import KIT, NEWTON

_ENV = "/World/envs/env_{}"
_ENV0 = _ENV.format(0)
_REGEX = _ENV.format("[^/]+")


@lru_cache(maxsize=256)
def _index_tensor(device, indices):
    return torch.tensor(indices, device=device, dtype=torch.long)


def _validate_device_checks(checks):
    if checks:
        flags = torch.stack([flag for flag, _ in checks]).tolist()
        for failed, (_, message) in zip(flags, checks, strict=True):
            if failed:
                raise ValueError(message)



class IsaacWorld(SimWorld, Renderer):
    """One live Isaac Lab simulation per process; all environments share it."""
    backend = PyTorchComputeBackend

    def __init__(self, scene=None, *, num_envs, device=None, seed=None, options=None):
        self.backend_name = self.spec.name
        self.capabilities = self.spec.physics.capabilities
        self.render_capabilities = self.spec.render.capabilities
        device = torch.device(device or "cuda:0")
        if device.type != "cuda":
            raise ValueError("Isaac Lab plugin requires CUDA")
        device = str(device if device.index is not None else torch.device("cuda:0"))
        if scene is None:
            Renderer.__init__(self, num_envs=num_envs, device=device)
            self.options = {}
        else:
            scene_scales(scene, self.backend_name)
            super().__init__(scene, num_envs=num_envs, device=device, seed=seed, options=options)
        self.backend = PyTorchComputeBackend
        unknown = self.options.keys() - {"timestep", "env_spacing", "physx" if self.physx else "solver"}
        if unknown:
            raise ValueError(f"{self.backend_name}: unknown options {sorted(unknown)}")
        self._dt = float(self.options.get("timestep", scene.control_dt / math.ceil(scene.control_dt / .005) if scene else .005))
        self._spacing = float(self.options.get("env_spacing", 4.))
        if not math.isfinite(self._spacing) or self._spacing <= 0:
            raise ValueError("env_spacing must be positive and finite")
        self.world_timestep = self._dt
        self._native_sensors = []
        self._native_assets = {}
        self._sim = self._cameras = self._visual_pose_writer = None
        self._cache = None
        self._all_rows = None
        self._mask_indices = None
        self._target_ids = {}
        self._reset_selection = None

    @property
    def native(self):
        return self._sim

    @property
    def native_assets(self):
        """Isaac Lab asset instances keyed by the authored entity/variant names."""
        return MappingProxyType(self._native_assets)

    @property
    def index(self):
        return self._index

    @property
    def state_space(self):
        return self._with_controller_space(self._space)

    def _array(self, data, dtype=torch.float32):
        return self.backend.asarray(data, device=self.device, dtype=dtype)

    def _zeros(self, *shape):
        return torch.zeros(shape, device=self.device)

    def _ids_tensor(self, data):
        if isinstance(data, (tuple, list)):
            return _index_tensor(self.device, tuple(data))
        return self._array(data, torch.long)

    def _rows(self, mask):
        if self._reset_selection is not None and mask is self._reset_selection[0]:
            return self._reset_selection[2]
        if mask is None:
            if self._all_rows is None:
                self._all_rows = torch.arange(self.batch_size, device=self.device)
            return self._all_rows
        if not isinstance(mask, torch.Tensor) or mask.device.type == "cpu":
            mask = np.asarray(mask)
            if mask.dtype != np.bool_ or mask.shape != (self.batch_size,):
                raise ValueError(f"Expected boolean mask of shape ({self.batch_size},)")
            if self._mask_indices is not None and np.array_equal(mask, self._mask_indices[0]):
                return self._mask_indices[1]
            ids = self._rows(None) if mask.all() else self._ids_tensor(np.flatnonzero(mask))
            self._mask_indices = mask.copy(), ids
            return ids
        mask = self.backend.asarray(mask, device=self.device)
        if mask.dtype != torch.bool or mask.shape != (self.batch_size,):
            raise ValueError(f"Expected boolean mask of shape ({self.batch_size},)")
        return mask.nonzero().flatten()

    def _drop(self):
        if self._sim is None:
            return
        sim, self._sim = self._sim, None
        try:
            if self._visual_pose_writer is not None:
                self._visual_pose_writer.close()
                self._visual_pose_writer = None
            type(sim).clear_instance()
        finally:
            self._rigids = {}
            self._target_ids.clear()
            self._mask_indices = None
            self._visuals = {}
            self._splats = {}
            self._native_assets = {}
            self._native_sensors.clear()
            self._cameras = None
            self._cache = None
            self._sync_state = None
            self._sync_rows = None

    def close(self):
        try:
            super().close()
        finally:
            self._drop()
            self._compiled = False

    def _entities(self, scene, sample):
        for spec in (*scene.robots, *scene.objects):
            yield spec.name, spec, sample.values[spec.name]
        for slot in scene.slots:
            values = sample.values[slot.name]
            self._choices[slot.name] = self._array(values["choice"], torch.int32)
            for i, spec in enumerate(slot.choices):
                mode = self.slot_modes[slot.name]
                if mode == "reload" and int(values["choice"][0]) != i:
                    continue
                options = dict(values["choices"][spec.name])
                options["pose"] = compose_pose(values["pose"], options["pose"])
                yield slot_asset_key(slot.name, spec.name), spec, options

    def build(self, scene, sample, physics_assets, visual_assets, roles):
        if not self.kit and "physics" in roles:
            _native_options.validate_newton_sensors(self.options, self._native_plan)
        self._drop()
        # A split RTX renderer is USD-only. MJWarp cannot initialize an
        # empty physics model, so the render-only context uses Kit's manager.
        physx = self.physx or (self.kit and "physics" not in roles)
        physics = launch(kit=self.kit, physx=physx, device=self.device,
                         options=self.options if "physics" in roles else None)
        from isaaclab.sim import SimulationCfg, SimulationContext
        from pxr import UsdGeom
        from ._cameras import Cameras

        self.scene, self.roles = scene, roles
        self._scales = scene_scales(scene, self.backend_name)
        self._built_asset_irs = {}
        self._built_asset_scales = dict(self._scales)
        self._entries, self._rigids, self._choices, self._visuals = {}, {}, {}, {}
        self._unloaded = {}
        self._slot_sources = {slot_asset_key(slot.name, spec.name): (slot.name, i)
                              for slot in scene.slots for i, spec in enumerate(slot.choices)}
        self._variant_names = {slot_entity(slot.name, spec.name): slot_asset_key(slot.name, spec.name)
                               for slot in scene.slots for spec in slot.choices}
        self._sensor_paths = {}
        self._build_sample = sample
        self._visual_paths = {}
        self._scaled_handles = []
        self._splats = {}
        self._splat_poses = {}
        self._visual_irs = {}
        self._fixed_visual_paths = {}
        self._sync_state = None
        self._sync_rows = None
        self._sync_choices = {}
        self._did_step = False
        self._valid_contacts = torch.zeros(self.batch_size, dtype=torch.bool, device=self.device)
        self._cameras = Cameras(self, scene, sample, _REGEX) if "render" in roles else None
        if not physx:
            physics.load_visual_shapes = not self.kit and bool(self._cameras and self._cameras.configs)
        self._sim = SimulationContext(SimulationCfg(
            physics=physics, device=self.device, dt=self._dt, gravity=scene.physics.gravity,
            create_stage_in_memory=True, save_logs_to_file=False,
        ))
        if "physics" in roles:
            _native_options.observe(self, self._sim.cfg.physics)
        try:
            stage = self._sim.stage
            UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
            UsdGeom.SetStageMetersPerUnit(stage, 1.)
            UsdGeom.Xform.Define(stage, _ENV0)
            if self._cameras and self._cameras.configs:
                self._cameras.author_lights()
            if not self.kit and self._cameras and self._cameras.splats:
                from isaaclab.assets import RigidObjectCfg
                from ._splats import author

                for i, spec in enumerate(scene.splats):
                    pose = sample.values[spec.name]["pose"]
                    if not np.isfinite(pose).all() or (np.linalg.norm(pose[:, 3:], axis=1) <= 0.).any():
                        raise ValueError(f"Newton Warp splat {spec.name!r} needs a finite pose and nonzero quaternion")
                    suffix = f"/UniEnvSplat{i}"
                    author(self._sim.stage, _ENV0 + suffix, spec, pose[0])
                    self._splat_poses[spec.name] = self._array(pose).clone()
                    self._splats[spec.name] = RigidObjectCfg(prim_path=_REGEX + suffix, spawn=None)
            if "physics" in roles:
                for i, (name, spec, values) in enumerate(self._entities(scene, sample)):
                    scale = self._scales.get(name, 1.)
                    handle = self._scale_asset(physics_assets[name], scale, name)
                    visual = self._scale_asset(visual_assets[name], scale, name) if self._cameras and self._cameras.configs else None
                    self._built_asset_irs[name] = handle.ir
                    self._spawn_physics(i, name, spec, values, handle, visual)
            else:
                self._spawn_visuals(scene, visual_assets)
                self.prepare()
                self.compile()
        except BaseException:
            self._drop()
            raise

    def _scale_asset(self, handle, scale, name):
        consumer = (f"{self.backend_name}:physics" if handle.role == "physics"
                    else f"{self.backend_name}.{self.render_capabilities.renderers[0]}")
        result = scaled(handle, scale, name, consumer)
        if isinstance(result, ScaledAsset):
            self._scaled_handles.append(result)
        return result

    def _spawn_physics(self, index, name, spec, values, handle, visual):
        from isaaclab.actuators import ImplicitActuatorCfg
        from isaaclab.assets import ArticulationCfg, RigidObjectCfg
        from pxr import UsdGeom
        from unienv_sim.state.kinematics import link_pose_map
        from ._usd import attach_visuals, set_pose, spawn_physics

        ir = handle.ir
        for joint in ir.movable_joints:
            if joint.type in self.capabilities.unsupported_internal_joints:
                raise NotImplementedError(f"{self.backend_name} does not bind internal {joint.type} joint {joint.name!r}")
        path, regex = f"{_ENV0}/Entity{index}", f"{_REGEX}/Entity{index}"
        poses = values.get("base_pose", values.get("pose"))
        fixed = spec.fixed_base if hasattr(spec, "fixed_base") else spec.fixed
        _, links, joints = spawn_physics(
            self._sim.stage, path, handle, poses[0], fixed, newton=not self.physx,
            overrides=self._override_plans.get(name, ()))
        articulated = bool(joints)
        if visual is not None and self._cameras.configs:
            owner = name.split("/", 1)[0]
            destinations = links
            if fixed and not articulated:
                prim = links[ir.root]
                if self.kit:
                    # Kit's renderer does not see a kinematic teleport until
                    # a physics step, so update its render proxy explicitly.
                    suffix = f"/FixedVisual{index}"
                    prim = UsdGeom.Xform.Define(self._sim.stage, _ENV0 + suffix).GetPrim()
                    set_pose(prim, poses[0])
                    self._fixed_visual_paths[name] = suffix
                destinations = {ir.root: prim}
                for j, (link, local) in enumerate(link_pose_map(ir).items()):
                    if link != ir.root:
                        child = UsdGeom.Xform.Define(self._sim.stage, prim.GetPath().AppendChild(f"WeldedVisual{j}"))
                        set_pose(child.GetPrim(), (*local.position, *local.quat))
                        destinations[link] = child.GetPrim()
            attach_visuals(self._sim.stage, visual, destinations, label=partial(self._cameras.label_visual, name))
        defaults = {}
        for j in ir.movable_joints:
            if j.type not in {"revolute", "prismatic", "continuous"} or j.limits is None:
                continue
            lo, hi = j.limits.lower, j.limits.upper
            # USD degree conversion and then PhysX float32 can narrow bounds by
            # an ulp. Lab's build-time defaults are only a validation seed.
            margin = min(1e-5, (hi - lo) / 3)
            defaults[joints[j.name]] = max(lo + margin, min(j.default_position, hi - margin))
        # USD Physics dispatch maps the PD gains above. Armature is an
        # independent generalized inertia and cannot be recovered from them.
        scalar = [j for j in ir.movable_joints if j.type in {"revolute", "prismatic", "continuous"}]
        armature = {joints[j.name]: j.armature for j in scalar if j.armature}
        # Newton consumes the actuator-config field directly. PhysX uses
        # the absolute tensor friction channels when the simulation binds.
        friction = {joints[j.name]: j.friction for j in scalar if j.friction} if not self.physx else {}
        cfg = (ArticulationCfg(prim_path=regex, spawn=None,
                               init_state=ArticulationCfg.InitialStateCfg(joint_pos=defaults or {".*": 0.}), actuators={
                   "drives": ImplicitActuatorCfg(joint_names_expr=[".*"], stiffness=None, damping=None,
                                                 armature=armature or None, friction=friction or None),
               }) if articulated else
               RigidObjectCfg(prim_path=regex, spawn=None))
        bodies = {key: (p if articulated else links[ir.root]).GetName() for key, p in links.items()}
        self._entries[name] = (cfg, ir, fixed, poses, joints, bodies)
        sensor_links = links if articulated else {ir.root: links[ir.root]}
        self._sensor_paths[name] = {key: str(p.GetPath()).replace(_ENV0, _REGEX, 1) for key, p in sensor_links.items()}

    @staticmethod
    def _numbered_path(path, index):
        return path.replace(_REGEX, _ENV.format(index), 1)

    def _activate_contact(self, path):
        from isaaclab.sim.schemas import activate_contact_sensors

        for i in range(self.batch_size):
            activate_contact_sensors(self._numbered_path(path, i), stage=self._sim.stage)

    def _track_native_sensor(self, sensor):
        self._native_sensors.append(sensor)
        return sensor

    def _sensor_motion(self, entity, link):
        bind = self._rigids[entity]
        col = bind.index.body_names.index(link)
        pose = self.body_poses(entity)[:, col]
        if bind.fixed and not bind.joints:
            zero = self._zeros(self.batch_size, 3)
            return pose, zero, zero
        twist = bind.native.data.body_link_vel_w.torch[:, bind.index.native_body_ids[col]]
        return pose, twist[:, :3], twist[:, 3:]

    def _spawn_visuals(self, scene, assets):
        from isaaclab.assets import AssetBaseCfg, RigidObjectCfg
        from pxr import UsdGeom, UsdPhysics
        from ._usd import attach_visuals, set_pose

        self._slots_by_name = {slot.name: slot for slot in scene.slots}
        for i, (name, asset) in enumerate(assets.items()):
            handle = self._scale_asset(asset, self._scales.get(name, 1.), name)
            self._visual_irs[name] = handle.ir
            label = partial(self._cameras.label_visual, name)
            for j, link in enumerate(handle.ir.links):
                suffix = f"/VisualEntity{i}_{j}"
                prim = UsdGeom.Xform.Define(self._sim.stage, _ENV0 + suffix).GetPrim()
                set_pose(prim, (0., 0., 0., 1., 0., 0., 0.))
                if not self.kit:
                    UsdPhysics.RigidBodyAPI.Apply(prim).CreateKinematicEnabledAttr(True)
                    UsdPhysics.MassAPI.Apply(prim).CreateMassAttr(1.)
                attach_visuals(self._sim.stage, handle, {link.name: prim}, label=label)
                self._visual_paths[name, j] = suffix
                self._visuals[name, j] = (AssetBaseCfg if self.kit else RigidObjectCfg)(prim_path=_REGEX + suffix, spawn=None)

    def prepare(self, mask=None):
        from isaaclab.cloner import CloneCfg, clone_plan_from_env_0, usd_replicate
        from isaaclab.utils import instantiate

        cfgs = [e[0] for e in self._entries.values()] + list(self._visuals.values()) + list(self._splats.values())
        cfgs += [cfg for _, cfg in self._cameras.configs] if self._cameras else []
        positions = np.zeros((self.batch_size, 3), dtype=np.float64)
        width = math.ceil(math.sqrt(self.batch_size))
        positions[:, 0] = np.arange(self.batch_size) % width * self._spacing
        positions[:, 1] = np.arange(self.batch_size) // width * self._spacing
        self._origins = self._array(positions)
        plan = clone_plan_from_env_0(CloneCfg(clone_template=_ENV), cfgs, self.batch_size, self._spacing, positions=positions)
        self._native_assets = {k: instantiate(e[0]) for k, e in self._entries.items()}
        self._visuals = {} if self.kit else {key: instantiate(cfg) for key, cfg in self._visuals.items()}
        self._splats = {key: instantiate(cfg) for key, cfg in self._splats.items()}
        if self._cameras:
            self._cameras.instantiate()
        # Clone the authored env tree for USD-backed sensors and the RTX stage.
        # The Newton cloner imports only the prototype, then replicates native bodies.
        usd_replicate(self._sim.stage, [_ENV0], [_ENV], np.arange(self.batch_size), positions=positions)
        self._clone_plan = plan
        if self.physx and self.batch_size > 1 and self._entries:
            from isaaclab.cloner import filter_collisions

            filter_collisions(self._sim.stage, self._sim.cfg.physics_prim_path, "/World/UniEnvCollisionGroups",
                              [_ENV.format(i) for i in range(self.batch_size)])

    def compile(self):
        try:
            self._compile()
            if "physics" in self.roles:
                self.apply_reset_sample(self._build_sample)
        except BaseException:
            self._drop()
            raise

    def _compile(self):
        from isaaclab.cloner import replicate

        # Build-scoped native contributions have now registered their Newton sites.
        replicate(self._clone_plan)
        self._sim.reset()
        self._update_splats(self._build_sample, self._rows(None))
        if "physics" not in self.roles:
            return
        spaces, self._index = {}, {}
        def schema(ir):
            return entity_state_space(ir, self.batch_size, backend=self.backend, device=self.device, dtype=torch.float32)

        for name, (_, ir, fixed, poses, joints, bodies) in self._entries.items():
            bind = self._rigids[name] = Binding(
                self, ir, self._native_assets[name], fixed, poses, joints, bodies,
                overrides=self._override_plans.get(name, ()))
            damping_dofs = [(bind.joints[j.name][0], j.damping) for j in ir.movable_joints
                            if j.damping and j.name not in bind.drive_damped and len(bind.joints[j.name]) == 1]
            handle = self.physics_assets.get(name)
            if bind.drive_damped and handle is not None and handle.supplied:
                # A supplied USD may already author native viscous friction.
                # Clear that channel for a damping value owned by the drive.
                authored = {j.name for j in ir.movable_joints if j.damping}
                authored.update(d.target for d in self._override_plans.get(name, ())
                                if d.scope == "joint" and d.field == "damping")
                damping_dofs.extend((bind.joints[j.name][0], 0.) for j in ir.movable_joints
                                    if j.name in bind.drive_damped and j.name in authored)
            if damping_dofs:
                indices, values = zip(*damping_dofs, strict=True)
                damping = self._array(values)[None, :].expand(self.batch_size, -1).contiguous()
                bind.native.write_joint_viscous_friction_coefficient_to_sim_index(
                    joint_viscous_friction_coeff=damping, joint_ids=self._ids_tensor(indices))
            if self.physx:
                dofs = [(bind.joints[j.name][0], j.friction) for j in ir.movable_joints if j.friction]
                if dofs:
                    # PhysX's legacy scalar USD friction input is dimensionless.
                    # The tensor view's static/dynamic columns are absolute N or N*m.
                    indices, values = zip(*dofs, strict=True)
                    friction = self._array(values)[None, :].expand(self.batch_size, -1).contiguous()
                    bind.native.write_joint_friction_coefficient_to_sim_index(
                        joint_friction_coeff=friction, joint_dynamic_friction_coeff=friction,
                        joint_ids=self._ids_tensor(indices))
            if name not in self._slot_sources:
                self._index[name], spaces[name] = bind.index, schema(ir)
        for slot in self.scene.slots:
            split = slot.name in self.split_slots
            space = spaces[slot.name] = schema(None if split else self.asset_ir(slot.name))
            space[f.SLOT_CHOICE] = BoxSpace(self.backend, shape=(self.batch_size,), low=0, high=len(slot.choices)-1,
                                           dtype=torch.int32, device=self.device,
                                           metadata=proprio_metadata(choices=[obj.name for obj in slot.choices]))
            if split:
                self._index[slot.name] = EntityIndex((), (slot.name,), (), ())
            for obj in slot.choices:
                key = slot_asset_key(slot.name, obj.name)
                bind = self._rigids.get(key)
                if split:
                    name = slot_entity(slot.name, obj.name)
                    spaces[name] = variant_space = schema(self.asset_ir(key))
                    if bind is None:
                        self._unloaded[key] = {field: self._zeros(*variant_space[field].shape) for field in variant_space.keys()}
                        ir = self.asset_ir(key)
                        self._index[name] = EntityIndex(tuple(j.name for j in ir.movable_joints),
                                                        tuple(link.name for link in ir.links), (), ())
                    else:
                        self._index[name] = bind.index
                    variant_space[f.ACTIVE] = BinarySpace(self.backend, (self.batch_size,), device=self.device)
                elif bind is not None:
                    self._index.setdefault(slot.name, bind.index)
        self._space = DictSpace(self.backend, spaces, device=self.device)

    def _bindings(self, entity, rows):
        if entity in self._choices:
            for i, spec in enumerate(self._slots_by_name[entity].choices):
                key = slot_asset_key(entity, spec.name)
                if key in self._rigids:
                    yield self._rigids[key], self._choices[entity][rows] == i
        else:
            key = self._variant_names.get(entity, entity)
            yield self._rigids[key], None

    def state(self, mask=None):
        if self._cache is None:
            rows = self._rows(None)
            self._cache = {key: binding.read(rows) for key, binding in self._rigids.items() if key not in self._slot_sources}
            for name, choices in self._choices.items():
                space = self._space[name]
                alias = {field: self._zeros(*space[field].shape) for field in space.keys() if field != f.SLOT_CHOICE}
                for i, obj in enumerate(self._slots_by_name[name].choices):
                    key = slot_asset_key(name, obj.name)
                    active = choices == i
                    bind = self._rigids.get(key)
                    fields = bind.read(rows) if bind is not None else self._unloaded.get(key)
                    if fields is not None:
                        for field in alias:
                            where = active.reshape((len(rows),) + (1,) * (alias[field].ndim - 1))
                            alias[field] = torch.where(where, fields[field], alias[field])
                        if name in self.split_slots:
                            self._cache[slot_entity(name, obj.name)] = {**fields, f.ACTIVE: active}
                self._cache[name] = {**alias, f.SLOT_CHOICE: choices.clone()}
        if mask is None:
            return self._with_controller_state(self._cache)
        rows = self._rows(mask)
        return self._with_controller_state({name: {key: value[rows] for key, value in data.items()}
                                            for name, data in self._cache.items()}, mask)

    def _checked_state(self, fields, rows, checks):
        updates = {}
        for name, data in fields.items():
            space = self._space[name]
            patch = updates[name] = {}
            for key, value in data.items():
                if key in f.OPTIONAL_FIELDS:
                    continue
                leaf = space[key]
                # For CPU replay/initial-state arrays, validate without moving
                # scalar checks to CUDA and back. GPU inputs share one fence.
                host = isinstance(value, np.ndarray) or (isinstance(value, torch.Tensor) and value.device.type == "cpu")
                array = torch.as_tensor(value) if host else self.backend.asarray(value, device=self.device)

                def require(failed, message):
                    if host:
                        if failed:
                            raise ValueError(message)
                    else:
                        checks.append((failed, message))

                message = f"Invalid shape or nonfinite state for {name}.{key}"
                if array.shape != (len(rows), *leaf.shape[1:]):
                    raise ValueError(message)
                require(~torch.isfinite(array).all(), message)
                if key == f.ACTIVE and array.dtype != torch.bool:
                    raise ValueError(f"{name}.active must be boolean")
                if key == f.SLOT_CHOICE:
                    require(((array != array.to(torch.int32)) | (array < 0) |
                             (array >= len(self._slots_by_name[name].choices))).any(),
                            f"Invalid slot choice for {name!r}")
                if (key == f.ROOT_TWIST and name not in self._choices and name not in self._variant_names
                        and self._rigids[name].fixed):
                    require(array.to(leaf.dtype).any(), f"Cannot set nonzero twist on fixed entity {name!r}")
                array = array.to(dtype=leaf.dtype, copy=True)
                norms = [slice(3, 7)] if key == f.ROOT_POSE else []
                if key == f.JOINT_POS:
                    norms.extend(slice(p+n-4, p+n) for p, n, _, _ in joint_slices(self.asset_ir(name)).values() if n in (4, 7))
                for coords in norms:
                    length = array[:, coords].norm(dim=-1, keepdim=True)
                    require((length == 0).any(), f"Zero quaternion for {name}.{key}")
                    if host:
                        # Keep arithmetic on the device (including normalization)
                        # to match the canonical write path for both input types.
                        continue
                    array[:, coords] /= length
                if host:
                    array = array.to(self.device)
                    for coords in norms:
                        array[:, coords] /= array[:, coords].norm(dim=-1, keepdim=True)
                patch[key] = array
        return updates

    def write_state(self, fields, mask=None):
        fields, commit = self._stage_controller_write(fields, mask)
        rows = self._rows(mask)
        checks = []
        updates = self._checked_state(fields, rows, checks)
        _validate_device_checks(checks)
        changes, actions = {}, []
        for name, patch in updates.items():
            if name not in self._choices and name not in self._variant_names:
                actions.append((name, rows, patch, None))
        for name, slot in self._slots_by_name.items():
            variants = [updates.get(slot_entity(name, obj.name), {}) for obj in slot.choices]
            if name not in updates and not any(variants):
                continue
            alias = updates.get(name, {})
            chosen = alias.get(f.SLOT_CHOICE, self._choices[name][rows]).clone()
            assigned = torch.full_like(chosen, f.SLOT_CHOICE in alias, dtype=torch.bool)
            for i, fields in enumerate(variants):
                active = fields.get(f.ACTIVE)
                if active is not None:
                    if (assigned & active & (chosen != i)).any():
                        raise ValueError(f"Conflicting active choices in slot {name!r}")
                    chosen[active] = i
                    assigned |= active
            if self.slot_modes[name] == "reload" and (chosen != self._choices[name][rows]).any():
                raise ValueError(f"Slot {name!r} requires a full reload to change choice")
            changes[name] = chosen
            for i, (obj, fields) in enumerate(zip(slot.choices, variants, strict=True)):
                active = chosen == i
                if f.ACTIVE in fields and not torch.equal(active, fields[f.ACTIVE]):
                    raise ValueError(f"Slot {name!r} needs exactly one active choice per environment")
                key = slot_asset_key(name, obj.name)
                actual = {k: v for k, v in fields.items() if k != f.ACTIVE}
                packed = {k: v[active] for k, v in alias.items() if k != f.SLOT_CHOICE}
                if obj.fixed:
                    for patch in (actual, packed):
                        if f.ROOT_TWIST in patch and patch[f.ROOT_TWIST].any():
                            raise ValueError(f"Cannot set nonzero twist on fixed entity {key!r}")
                actions.append((key, rows, actual, active))
                actions.append((key, rows[active], packed, None))
        if len(rows) and updates:
            self._cache = None
            if self._cameras:
                self._cameras.invalidate()
            if rows is self._all_rows:
                self._valid_contacts.fill_(False)
            else:
                self._valid_contacts.index_fill_(0, rows, False)
            for name, choice in changes.items():
                self._choices[name][rows] = choice
            for name, selected, patch, active in actions:
                bind = self._rigids.get(name)
                if not len(selected):
                    continue
                if bind is None:
                    for field, values in patch.items():
                        self._unloaded[name][field][selected] = values
                    continue
                if active is not None:
                    previous = bind.parked[selected].clone() if bind.parked is not None else None
                    bind.thaw(selected if patch else selected[active])
                    self._write_binding(name, selected, patch)
                    self._park(name, selected[~active])
                    if bind.fixed and previous is not None:
                        vis = selected[active & previous]
                        self._write_binding(name, vis, {f.ROOT_POSE: bind.pose[vis]})
                else:
                    self._write_binding(name, selected, patch)
        commit()

    def _write_binding(self, name, rows, patch):
        if not len(rows) or not patch:
            return
        self._rigids[name].write(rows, patch)
        suffix = self._fixed_visual_paths.get(name)
        if suffix is not None and f.ROOT_POSE in patch:
            self._write_visual_xforms(rows, [(suffix, patch[f.ROOT_POSE])])

    def _park(self, key, rows, pose=None):
        if not len(rows):
            return
        slot, i = self._slot_sources[key]
        bind = self._rigids[key]
        fresh = rows if bind.parked is None else rows[~bind.parked[rows]]
        pose = self._park_pose(slot, i, len(rows)) if pose is None else pose
        bind.freeze(rows, pose)
        suffix = self._fixed_visual_paths.get(key)
        if suffix is not None and len(fresh):
            self._write_visual_xforms(fresh, [(suffix, bind.pose[fresh])])

    def park_slot_choice(self, slot, choice, pose, mask):
        key = slot_asset_key(slot, self._slots_by_name[slot].choices[choice].name)
        self._park(key, self._rows(mask), pose)
        self._cache = None

    def set_actuator_targets(self, entity, kind, values, actuator_ids=None, mask=None):
        key = entity, kind, None if actuator_ids is None else tuple(actuator_ids)
        if (plan := self._target_ids.get(key)) is None:
            ir = self.asset_ir(entity)
            matching = {i for i, actuator in enumerate(ir.actuators) if actuator.kind == kind}
            ids = tuple(sorted(matching)) if actuator_ids is None else key[2]
            if any(i not in matching for i in ids) or len(set(ids)) != len(ids):
                raise ValueError(f"Invalid {kind} actuator IDs for {entity!r}")
            plan = ids, self._ids_tensor(ids), ids == tuple(range(len(ir.actuators)))
            if len(self._target_ids) >= 256:
                self._target_ids.clear()
            self._target_ids[key] = plan
        ids, cols, all_columns = plan
        rows = self._rows(mask)
        # Invalid public inputs must still fail synchronously before mutation.
        # torch._assert_async on CUDA would instead poison the CUDA context.
        message = "Expected finite actuator values with shape (selected rows, selected actuators)"
        host = not isinstance(values, torch.Tensor) or values.device.type == "cpu"
        values = torch.as_tensor(values, dtype=torch.float32) if host else self._array(values)
        if values.shape != (len(rows), len(ids)) or not torch.isfinite(values).all():
            raise ValueError(message)
        values = values.to(self.device) if host else values
        if len(rows) and ids:
            self._cache = None
            for bind, selected in self._bindings(entity, rows):
                active, packed = (rows, values) if selected is None else (rows[selected], values[selected])
                if not len(active):
                    continue
                for buffers in (bind.targets, bind.saved):
                    if buffers is None:
                        continue
                    dest = buffers[TARGET[kind]]
                    if all_columns:
                        if active is self._all_rows:
                            dest.copy_(packed)
                        else:
                            dest.index_copy_(0, active, packed)
                    else:
                        dest[active[:, None], cols] = packed
                bind.update_targets(active)

    def _ids(self, mask):
        if self._reset_selection is not None and mask is self._reset_selection[0]:
            return self._reset_selection[1]
        return super()._ids(mask)

    def reset(self, *, seed=None, mask=None, **kwargs):
        if not self._compiled:
            return super().reset(seed=seed, mask=mask, **kwargs)
        ids = self._ids(mask)
        rows = self._rows(None) if len(ids) == self.batch_size else self._ids_tensor(ids)
        previous, self._reset_selection = self._reset_selection, (mask, ids, rows)
        try:
            return super().reset(seed=seed, mask=mask, **kwargs)
        finally:
            self._reset_selection = previous

    def _initial_state_array(self, value, space):
        # Sampling already happens on the CPU. Keep the packed state there
        # through validation instead of copying it back to check finite values.
        return torch.as_tensor(value, dtype=space.dtype)

    def reset_envs(self, mask=None):
        rows = self._rows(mask)
        for asset in self._native_assets.values():
            asset.reset(env_ids=rows)
        for sensor in self._native_sensors:
            sensor.reset(env_ids=rows)
        self._cache = None

    def step(self):
        for bind in self._rigids.values():
            bind.step()
        self._sim.step(render=False)
        self._did_step = True
        self._valid_contacts.fill_(True)
        for sensor in self._native_sensors:
            sensor.update(self._dt)
        for native in self._native_assets.values():
            native.update(self._dt)
        for key in self._slot_sources:
            bind = self._rigids.get(key)
            if bind is not None and bind.parked is not None and not bind.fixed:
                self._park(key, bind.parked.nonzero().flatten())
        self._cache = None
        if self._cameras:
            self._cameras.invalidate()
        return self._dt

    def sync(self, state, mask=None):
        if "physics" in self.roles:
            return
        rows = self._rows(mask)
        if not len(rows):
            return
        previous_rows = self._sync_rows
        previous_state = self._sync_state
        previous_choices = self._sync_choices
        self._sync_rows = rows
        self._sync_state, rendered = {}, {}
        self._sync_choices = {slot: self._array(state[slot][f.SLOT_CHOICE], torch.int32) for slot in self._slots_by_name}
        for key, ir in self._visual_irs.items():
            variant = self._slot_sources.get(key)
            if variant is None:
                self._sync_state[key] = rendered[key] = self._array(state[key][f.BODY_POSE]).clone()
                continue
            slot, i = variant
            obj = self._slots_by_name[slot].choices[i]
            # Physics determines whether the slot has split state, not the
            # renderer's visual assets (these may use another source mapping).
            field = state.get(slot_entity(slot, obj.name), state[slot])
            body = field.get(f.BODY_POSE)
            if body is None:
                body = body_poses_from_joints(ir, self._array(field[f.ROOT_POSE]),
                    self._array(field[f.JOINT_POS]) if f.JOINT_POS in field else None, backend=self.backend, device=self.device)
            body = self._sync_state[key] = self._array(body).clone()
            hidden = body.new_tensor((1.e6, 1.e6, -1.e6, 1., 0., 0., 0.))
            rendered[key] = torch.where((self._sync_choices[slot] == i)[:, None, None], body, hidden)
        if (previous_state is not None and torch.equal(previous_rows, rows)
                and all(torch.equal(previous_choices[name], choices) for name, choices in self._sync_choices.items())
                and all(torch.equal(previous_state[name], poses) for name, poses in self._sync_state.items())):
            return  # Keep the exact same sampled sensor frame for equivalent snapshots.
        self._cameras.invalidate()
        if self.kit:
            self._write_visual_xforms(rows, [(suffix, rendered[name][:, i])
                                             for (name, i), suffix in self._visual_paths.items()])
        else:
            for (name, i), obj in self._visuals.items():
                pose = rendered[name][:, i]
                physical = torch.cat((pose[:, :3] + self._origins[rows], xyzw(pose[:, 3:])), dim=1)
                obj.write_root_link_pose_to_sim_index(root_pose=physical.contiguous(), env_ids=rows)
        self._sim.forward()

    def _write_visual_xforms(self, rows, updates):
        if not updates or not len(rows):
            return
        from ._usd import VisualPoseWriter

        # Transfer env indices and all link poses in one ordered copy. USD
        # still owns these hierarchy roots: writing just a FabricFrameView
        # would not propagate transforms to their referenced child meshes.
        poses = torch.stack([pose for _, pose in updates], dim=1)
        start = rows.numel() * rows.element_size()
        staging = torch.empty(start + poses.numel() * poses.element_size(), dtype=torch.uint8, device=self.device)
        staging[:start].copy_(rows.view(torch.uint8))
        staging[start:].view(poses.dtype).reshape_as(poses).copy_(poses)
        host = staging.cpu()
        indices = host[:start].view(rows.dtype).tolist()
        values = host[start:].view(poses.dtype).reshape_as(poses).numpy()
        if self._visual_pose_writer is None:
            self._visual_pose_writer = VisualPoseWriter(self._sim.stage)
        self._visual_pose_writer.write(
            (_ENV.format(env) + suffix for suffix, _ in updates for env in indices),
            (pose for j in range(len(updates)) for pose in values[:, j]),
        )

    def _mount_pose(self, entity, link, rows):
        fused = "physics" in self.roles
        packed = rows if fused else torch.searchsorted(self._sync_rows, rows)

        def resolve(ir, poses, name):
            frame = next((frame for frame in ir.frames if frame.name == name), None)
            body = frame.link if frame else name
            idx = next(i for i, item in enumerate(ir.links) if item.name == body)
            pose = poses[:, idx]
            if frame is not None:
                local = self._array((*frame.origin.position, *frame.origin.quat)).expand_as(pose)
                pose = compose_pose(pose, local, self.backend)
            return pose

        if entity in self._slots_by_name:
            choices = self._choices if fused else self._sync_choices
            chosen = choices[entity][packed]
            out = self._zeros(len(rows), 7)
            for i, obj in enumerate(self._slots_by_name[entity].choices):
                active = chosen == i
                if active.any():
                    key = slot_asset_key(entity, obj.name)
                    ir = self.asset_ir(key) if fused else self._visual_irs[key]
                    poses = self.body_poses(entity) if fused else self._sync_state[key]
                    out[active] = resolve(ir, poses[packed[active]], link)
            return out
        key = self._variant_names.get(entity, entity)
        ir = self.asset_ir(entity) if fused else self._visual_irs[key]
        poses = self.body_poses(entity) if fused else self._sync_state[key]
        return resolve(ir, poses[packed], link)

    def apply_reset_sample(self, sample, mask=None):
        from unienv_sim.assets.runtime_overrides import checked_draw, inertia_tensor
        from .components import BodyProperties

        body_properties = BodyProperties(self)
        rows = self._rows(mask)
        requested = scene_scales(self.scene, self.backend_name)
        if requested != self._scales:
            raise ValueError(f"{self.backend_name}: changing ObjectSpec.scale requires a full reload")
        for name, bind in self._rigids.items():
            asset_key = name
            if name in self._slot_sources:
                slot, _ = self._slot_sources[name]
                fields = sample.values.get(slot, {}).get("choices", {}).get(name.split("/", 1)[1], {})
            else:
                fields = sample.values.get(name, {})
            for prop in ("mass", "friction", "restitution"):
                if prop not in fields or (prop == "restitution" and not self.physx):
                    continue
                value = self._array(fields[prop])[:, None]
                if prop == "mass":
                    current = body_properties.get(name, prop, mask)
                    value = value * current / current.sum(1, keepdim=True)
                else:
                    value = value.expand(-1, len(bind.ir.links))
                body_properties.set(name, prop, value, mask)
            for override, values in self.sampled_overrides(sample, asset_key):
                if override.field == "default_position":
                    continue  # SimWorld writes sampled generalized coordinates.
                values = checked_draw(override, values, name)
                if override.scope == "link" and not bind.welded_static:
                    body = bind.index.native_body_ids[bind.index.body_names.index(override.target)]
                    ids = self._ids_tensor((body,))
                    scale = self._scales.get(asset_key, 1.)
                    if override.field == "mass":
                        body_properties._set_mass(bind.native, (body,), rows, self._array(values * scale**3)[:, None],
                                                  scale_inertia=override.scale_inertia)
                        continue
                    if override.field == "com":
                        coms = self._array(values * scale)[:, None, :]
                        if self.physx:
                            pose = bind.native.data.body_com_pose_b.torch[rows[:, None], ids].clone()
                            pose[..., :3] = coms
                            coms = pose
                        bind.native.set_coms_index(coms=coms.contiguous(), body_ids=ids, env_ids=rows)
                        continue
                    if override.field == "inertia":
                        inertia = self._array(inertia_tensor(values).reshape(-1, 1, 9) * scale**5)
                        bind.native.set_inertias_index(inertias=inertia.contiguous(), body_ids=ids, env_ids=rows)
                        continue
                if override.scope == "actuator" and override.field in {"kp", "kd", "effort_limit", "ctrl_range"}:
                    draws = self._array(values)
                    if override.field == "ctrl_range":
                        joint = bind.joint_specs[override.target]
                        if joint.type == "prismatic" and all(a.kind != "effort" for a in bind.ir.actuators
                                                            if a.joint == joint.name):
                            draws = draws * self._scales.get(asset_key, 1.)
                    bind.set_actuator_draw(override.target, override.field, rows, draws)
                    continue
                if override.scope == "joint" and override.field in {"armature", "friction", "damping"}:
                    joint, = bind.joints[override.target]
                    ids = self._ids_tensor((joint,))
                    draws = self._array(values)[:, None]
                    if override.field == "armature":
                        bind.native.write_joint_armature_to_sim_index(armature=draws, joint_ids=ids, env_ids=rows)
                    elif override.field == "damping":
                        if override.target in bind.drive_damped:
                            bind.native.write_joint_damping_to_sim_index(
                                damping=draws + bind.servo[override.target].kd, joint_ids=ids, env_ids=rows)
                        else:
                            bind.native.write_joint_viscous_friction_coefficient_to_sim_index(
                                joint_viscous_friction_coeff=draws, joint_ids=ids, env_ids=rows)
                    else:
                        extra = {"joint_dynamic_friction_coeff": draws} if self.physx else {}
                        bind.native.write_joint_friction_coefficient_to_sim_index(
                            joint_friction_coeff=draws, joint_ids=ids, env_ids=rows, **extra)
                    continue
                raise NotImplementedError(f"{self.backend_name}: unsupported runtime override {override}")
        self.update_scene(sample, mask)

    def _update_splats(self, sample, rows):
        for key, native in self._splats.items():
            if key in sample.values:
                self._splat_poses[key][rows] = self._array(sample.values[key]["pose"])
                pose = self._splat_poses[key][rows]
                packed = torch.cat((pose[:, :3] + self._origins[rows], xyzw(pose[:, 3:])), dim=1)
                native.write_root_link_pose_to_sim_index(root_pose=packed.contiguous(), env_ids=rows)

    def update_scene(self, sample, mask=None):
        if self._cameras:
            rows = self._rows(mask)
            self._update_splats(sample, rows)
            self._cameras.update(sample, rows)

    def update_render_lighting(self, sample):
        if self._cameras:
            self._cameras.update_lighting(sample)

    def render(self, requests, mask=None):
        return self._cameras.render(requests, self._rows(mask)) if requests else {}

    def _physics_adapter_decisions(self):
        from ._parity import PHYSICS_RULES

        consumer = f"{self.backend_name}:physics"

        def item(rule, subject, detail=""):
            return PHYSICS_RULES.decide(f"physics.isaac.{rule}", subject, detail=detail, consumer=consumer, role="physics")

        for handle in self._scaled_handles:
            if handle.role == "physics":
                for _, items in handle.decisions.values():
                    yield from items
        for name, bind in self._rigids.items():
            entity = f"entity/{name}"
            if self._scales.get(name, 1.) != 1.:
                yield item("uniform_scale", entity)
            dynamics = {field: {draw.target for draw in self._override_plans.get(name, ())
                                if draw.scope == "joint" and draw.field == field}
                        for field in ("armature", "friction", "damping")}
            for joint in bind.ir.movable_joints:
                subject = f"{entity}/joint/{joint.name}"
                for field in ("armature", "friction", "damping"):
                    if getattr(joint, field) or joint.name in dynamics[field]:
                        if field == "damping" and joint.name in bind.drive_damped:
                            yield item("drive_damping", subject, "equivalent SI force law, solved implicitly by PhysX")
                        else:
                            yield item(field, subject)
                if (self.physx and joint.limits is not None and joint.limits.velocity is not None
                        and math.isfinite(joint.limits.velocity)):
                    yield item("speed", subject)
            for draw in self._override_plans.get(name, ()):
                if draw.scope == "actuator" and draw.field in {"kp", "kd"}:
                    yield item(draw.field, f"{entity}/actuator/{draw.target}",
                               "per-substep SI effort on the portable servo law, not an implicit OEM drive")

    def _parity_render_decisions(self, sample, variants):
        from unienv_sim.world._build_report import output_id

        from ._parity import RENDER_RULES

        rows = Renderer._parity_render_decisions(self, sample, variants)
        for handle in self._scaled_handles:
            if handle.role == "render":
                for _, items in handle.decisions.values():
                    rows.extend(item.to_metadata() for item in items)
        for variant in variants:
            affected = [output_id(camera, output) for camera, routes in self._render_routes.items()
                        for output, renderer in routes if output == "rgb" and renderer == variant]
            if affected:
                for name in self._splats:
                    item = RENDER_RULES.decide("output.isaac.splat.dc", f"splat/{name}", subject=name,
                                              consumer=f"{self.backend_name}.{variant}", role="render",
                                              detail="degree-zero spherical harmonics, RGB only")
                    rows.append({**item.to_metadata(), "outputs": affected})
        return rows

    def build_report(self):
        report = super().build_report()
        report["isaac_parity"] = [item for item in report["decisions"] if item["rule_id"].startswith(("physics.isaac.", "output.isaac."))]
        return report

    def output_metadata(self, camera, output, renderer):
        from unienv_sim.world.graphics import cuda_metadata

        if self.kit:
            # Kit's Vulkan ordinal space need not be CUDA's ordinal space.
            # Do not report the physics tensor's ordinal as an RTX selection.
            data = {"render_api": "rtx", "render_device": "nvidia:rtx", "render_gpu": None, "render_vendor": "NVIDIA"}
        else:
            data = cuda_metadata(renderer, torch.device(self.device))
        if output == "normals":
            data.update(frame="camera", invalid="nan")
        return data


class KitWorld(IsaacWorld):
    kit = physx = True
    spec = KIT


class NewtonWorld(IsaacWorld):
    kit = physx = False
    spec = NEWTON
