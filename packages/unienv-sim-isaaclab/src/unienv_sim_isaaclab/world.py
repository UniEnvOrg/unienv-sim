"""Isaac Lab 3 World and Renderer on the shared USD scene pipeline."""
import math
from functools import partial
from types import MappingProxyType

import numpy as np
import torch
from unienv_interface.backends.pytorch import PyTorchComputeBackend
from unienv_interface.space import BoxSpace, DictSpace
from unienv_interface.space.space_utils.metadata_utils import proprio_metadata

from unienv_sim.state import fields as f
from unienv_sim.state.layout import slot_asset_key
from unienv_sim.state.spaces import entity_state_space
from unienv_sim.world import Renderer, SimWorld

from ._binding import Binding, TARGET, xyzw
from ._runtime import launch
from ._scale import scaled, scene_scales
from .spec import HYBRID, KIT, NEWTON

_ENV = "/World/envs/env_{}"
_ENV0 = _ENV.format(0)
_REGEX = _ENV.format("[^/]+")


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
        unknown = self.options.keys() - {"timestep", "env_spacing"}
        if unknown:
            raise ValueError(f"{self.backend_name}: unknown options {sorted(unknown)}")
        self._dt = float(self.options.get("timestep", scene.control_dt / math.ceil(scene.control_dt / .005) if scene else .005))
        self._spacing = float(self.options.get("env_spacing", 4.))
        if not math.isfinite(self._spacing) or self._spacing <= 0:
            raise ValueError("env_spacing must be positive and finite")
        self.world_timestep = self._dt
        self._contact_nodes = []
        self._native_assets = {}
        self._sim = self._cameras = None
        self._cache = None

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
        return self._array(data, torch.long)

    def _rows(self, mask):
        if mask is None:
            return torch.arange(self.batch_size, device=self.device)
        mask = self.backend.asarray(mask, device=self.device)
        if mask.dtype != torch.bool or mask.shape != (self.batch_size,):
            raise ValueError(f"Expected boolean mask of shape ({self.batch_size},)")
        return mask.nonzero().flatten()

    def _drop(self):
        if self._sim is None:
            return
        sim, self._sim = self._sim, None
        try:
            type(sim).clear_instance()
        finally:
            self._rigids = {}
            self._visuals = {}
            self._native_assets = {}
            for node in self._contact_nodes:
                node._sensors = []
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
            if self.slot_modes[slot.name] != "reload":
                raise NotImplementedError(f"Isaac Lab slot {slot.name!r}: only mode='reload' is supported")
            if slot.name in self.split_slots:
                raise NotImplementedError(f"Isaac Lab slot {slot.name!r}: choices must share a canonical layout")
            values = sample.values[slot.name]
            choice = int(values["choice"][0])
            spec = slot.choices[choice]
            self._slots[slot.name] = choice
            from unienv_sim.state.kinematics import compose_pose

            options = dict(values["choices"][spec.name])
            options["pose"] = compose_pose(values["pose"], options["pose"])
            yield slot_asset_key(slot.name, spec.name), spec, options

    def build(self, scene, sample, physics_assets, visual_assets, roles):
        self._drop()
        # A split RTX renderer is USD-only. MJWarp cannot initialize an
        # empty physics model, so the render-only context uses Kit's manager.
        physx = self.physx or (self.kit and "physics" not in roles)
        physics = launch(kit=self.kit, physx=physx, device=self.device)
        from isaaclab.sim import SimulationCfg, SimulationContext
        from pxr import UsdGeom
        from ._cameras import Cameras

        self.scene, self.roles = scene, roles
        self._scales = scene_scales(scene, self.backend_name)
        self._built_asset_irs = {}
        self._entries, self._rigids, self._slots, self._visuals = {}, {}, {}, {}
        self._contact_paths = {}
        self._build_sample = sample
        self._visual_paths = {}
        self._visual_irs = {}
        self._fixed_visual_paths = {}
        self._sync_state = None
        self._sync_rows = None
        self._did_step = False
        self._valid_contacts = torch.zeros(self.batch_size, dtype=torch.bool, device=self.device)
        self._cameras = Cameras(self, scene, sample, _REGEX) if "render" in roles else None
        if not physx:
            physics.load_visual_shapes = not self.kit and bool(self._cameras and self._cameras.configs)
        self._sim = SimulationContext(SimulationCfg(
            physics=physics, device=self.device, dt=self._dt, gravity=scene.physics.gravity,
            create_stage_in_memory=True, save_logs_to_file=False,
        ))
        try:
            stage = self._sim.stage
            UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
            UsdGeom.SetStageMetersPerUnit(stage, 1.)
            UsdGeom.Xform.Define(stage, _ENV0)
            if self._cameras and self._cameras.configs:
                self._cameras.author_lights()
            if "physics" in roles:
                for i, (name, spec, values) in enumerate(self._entities(scene, sample)):
                    scale = self._scales.get(name, 1.)
                    handle = scaled(physics_assets[name], scale, name)
                    visual = scaled(visual_assets[name], scale, name) if self._cameras and self._cameras.configs else None
                    self._built_asset_irs[name] = handle.ir
                    self._spawn_physics(i, name, spec, values, handle, visual)
            else:
                self._spawn_visuals(scene, visual_assets)
                self.prepare()
                self.compile()
        except BaseException:
            self._drop()
            raise

    def _spawn_physics(self, index, name, spec, values, handle, visual):
        from isaaclab.actuators import ImplicitActuatorCfg
        from isaaclab.assets import ArticulationCfg, AssetBaseCfg, RigidObjectCfg
        from pxr import UsdGeom, UsdPhysics
        from unienv_sim.assets.ir import Plane
        from ._usd import attach_visuals, set_pose, spawn_physics

        ir = handle.ir
        for joint in ir.movable_joints:
            if joint.type == "floating" or (joint.type == "planar" and self.physx):
                raise NotImplementedError(f"Isaac Lab does not bind internal {joint.type} joint {joint.name!r}")
        path, regex = f"{_ENV0}/Entity{index}", f"{_REGEX}/Entity{index}"
        poses = values.get("base_pose", values.get("pose"))
        fixed = spec.fixed_base if hasattr(spec, "fixed_base") else spec.fixed
        _, links, joints = spawn_physics(self._sim.stage, path, handle, poses[0], fixed, newton=not self.physx)
        articulated = bool(joints)
        # Static planes and welded statics stay USD colliders. Single rigid boxes
        # get a movable fixed frame for resets; the renderer follows the native body.
        static = fixed and not articulated and (len(links) != 1 or any(
            isinstance(geom.geometry, Plane) for link in ir.links for geom in link.collisions))
        if not static and not articulated and fixed:
            body = links[ir.root]
            api = UsdPhysics.RigidBodyAPI.Apply(body)
            api.CreateKinematicEnabledAttr(True)
        if visual is not None and self._cameras.configs:
            owner = name.split("/", 1)[0]
            destinations = links
            if self.kit and fixed and not static and not articulated:
                # PhysX's kinematic actor updates the physics transform without
                # publishing it to Kit's render partition until a physics tick.
                # A fixed visual only moves on an explicit write, so author its
                # Xform then, independently of the next PhysX step.
                suffix = f"/FixedVisual{index}"
                prim = UsdGeom.Xform.Define(self._sim.stage, _ENV0 + suffix).GetPrim()
                set_pose(prim, poses[0])
                destinations = {ir.root: prim}
                self._fixed_visual_paths[owner] = suffix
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
        cfg = (ArticulationCfg(prim_path=regex, spawn=None,
                               init_state=ArticulationCfg.InitialStateCfg(joint_pos=defaults or {".*": 0.}), actuators={
                   "drives": ImplicitActuatorCfg(joint_names_expr=[".*"], stiffness=None, damping=None),
               }) if articulated else
               (AssetBaseCfg if static else RigidObjectCfg)(prim_path=regex, spawn=None))
        self._entries[name] = (cfg, ir, fixed, poses, joints, {key: p.GetName() for key, p in links.items()}, static)
        owner = name.split("/", 1)[0]
        if not static and any(node.entity == owner for node in self._contact_nodes):
            self._contact_paths[owner] = {key: str(p.GetPath()).replace(_ENV0, _REGEX, 1) for key, p in links.items()}
            if self.physx:
                from isaaclab.sim.schemas import activate_contact_sensors

                activate_contact_sensors(path, stage=self._sim.stage)

    def _spawn_visuals(self, scene, assets):
        from isaaclab.assets import AssetBaseCfg, RigidObjectCfg
        from pxr import UsdGeom, UsdPhysics
        from ._usd import attach_visuals, set_pose

        if scene.slots:
            raise NotImplementedError("Isaac Lab split rendering does not support object slots yet")
        for i, spec in enumerate((*scene.robots, *scene.objects)):
            handle = scaled(assets[spec.name], self._scales.get(spec.name, 1.), spec.name)
            self._visual_irs[spec.name] = handle.ir
            label = partial(self._cameras.label_visual, spec.name)
            for j, link in enumerate(handle.ir.links):
                suffix = f"/VisualEntity{i}_{j}"
                prim = UsdGeom.Xform.Define(self._sim.stage, _ENV0 + suffix).GetPrim()
                set_pose(prim, (0., 0., 0., 1., 0., 0., 0.))
                if not self.kit:
                    UsdPhysics.RigidBodyAPI.Apply(prim)
                    UsdPhysics.MassAPI.Apply(prim).CreateMassAttr(1.)
                attach_visuals(self._sim.stage, handle, {link.name: prim}, label=label)
                self._visual_paths[spec.name, j] = suffix
                self._visuals[spec.name, j] = (AssetBaseCfg if self.kit else RigidObjectCfg)(prim_path=_REGEX + suffix, spawn=None)

    def prepare(self, mask=None):
        from isaaclab.cloner import CloneCfg, clone_plan_from_env_0, replicate, usd_replicate
        from isaaclab.utils import instantiate

        cfgs = [e[0] for e in self._entries.values()] + list(self._visuals.values())
        cfgs += [cfg for _, cfg in self._cameras.configs] if self._cameras else []
        positions = np.zeros((self.batch_size, 3), dtype=np.float64)
        width = math.ceil(math.sqrt(self.batch_size))
        positions[:, 0] = np.arange(self.batch_size) % width * self._spacing
        positions[:, 1] = np.arange(self.batch_size) // width * self._spacing
        self._origins = self._array(positions)
        plan = clone_plan_from_env_0(CloneCfg(clone_template=_ENV), cfgs, self.batch_size, self._spacing, positions=positions)
        self._native_assets = {k: instantiate(e[0]) for k, e in self._entries.items() if not e[-1]}
        self._visuals = {} if self.kit else {key: instantiate(cfg) for key, cfg in self._visuals.items()}
        if self._cameras:
            self._cameras.instantiate()
        # Clone the authored env tree for USD-backed sensors and the RTX stage.
        # The Newton cloner imports only the prototype, then replicates native bodies.
        usd_replicate(self._sim.stage, [_ENV0], [_ENV], np.arange(self.batch_size), positions=positions)
        replicate(plan)
        for node in self._contact_nodes:
            node.configure(self._contact_paths[node.entity])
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
        self._sim.reset()
        spaces, self._index = {}, {}
        for name, (_, ir, fixed, poses, joints, bodies, _) in self._entries.items():
            canonical = next((slot for slot, choice in self._slots.items()
                              if name == slot_asset_key(slot, self._slots_by_name[slot].choices[choice].name)), name)
            binding = Binding(self, ir, self._native_assets.get(name), fixed, poses, joints, bodies)
            self._rigids[canonical] = binding
            self._index[canonical] = binding.index
            space = spaces[canonical] = entity_state_space(ir, self.batch_size, backend=self.backend,
                                                           device=self.device, dtype=torch.float32)
            if canonical in self._slots:
                names = [obj.name for obj in self._slots_by_name[canonical].choices]
                space[f.SLOT_CHOICE] = BoxSpace(self.backend, shape=(self.batch_size,), low=0, high=len(names)-1,
                                               dtype=torch.int32, device=self.device,
                                               metadata=proprio_metadata(choices=names))
        self._space = DictSpace(self.backend, spaces, device=self.device)

    def state(self, mask=None):
        if self._cache is None:
            rows = self._rows(None)
            self._cache = {key: binding.read(rows) for key, binding in self._rigids.items()}
            for name, choice in self._slots.items():
                self._cache[name][f.SLOT_CHOICE] = torch.full((self.batch_size,), choice, dtype=torch.int32, device=self.device)
        if mask is None:
            return self._with_controller_state(self._cache)
        rows = self._rows(mask)
        return self._with_controller_state({name: {key: value[rows] for key, value in data.items()}
                                            for name, data in self._cache.items()}, mask)

    def write_state(self, fields, mask=None):
        fields, commit = self._stage_controller_write(fields, mask)
        rows = self._rows(mask)
        updates = {}
        for name, data in fields.items():
            bind, space = self._rigids[name], self._space[name]
            patch = updates[name] = {}
            for key, value in data.items():
                if key in f.OPTIONAL_FIELDS:
                    continue
                leaf = space[key]
                array = self._array(value, leaf.dtype).clone()
                if array.shape != (len(rows), *leaf.shape[1:]) or not torch.isfinite(array).all():
                    raise ValueError(f"Invalid shape or nonfinite state for {name}.{key}")
                if key == f.SLOT_CHOICE:
                    if (array != self._slots[name]).any():
                        raise ValueError(f"Slot {name!r} requires a full reload to change choice")
                    continue
                if key == f.ROOT_TWIST and bind.fixed and array.any():
                    raise ValueError(f"Cannot set nonzero twist on fixed entity {name!r}")
                norms = [slice(3, 7)] if key == f.ROOT_POSE else []
                if key == f.JOINT_POS:
                    norms.extend(slice(p + n - 4, p + n) for p, n, _, _ in bind.slices.values() if n in (4, 7))
                for coords in norms:
                    length = array[:, coords].norm(dim=-1, keepdim=True)
                    if (length == 0).any():
                        raise ValueError(f"Zero quaternion for {name}.{key}")
                    array[:, coords] /= length
                if key == f.ROOT_POSE and bind.native is None and not torch.allclose(array, bind.pose[rows]):
                    raise NotImplementedError(f"Static collider {name!r} cannot move without a full reload")
                patch[key] = array
        if len(rows):
            self._cache = None
            if self._cameras:
                self._cameras.invalidate()
            if updates:
                self._valid_contacts[rows] = False
            for name, patch in updates.items():
                self._rigids[name].write(rows, patch)
                suffix = self._fixed_visual_paths.get(name)
                if suffix is not None and f.ROOT_POSE in patch:
                    self._write_visual_xforms(rows, [(suffix, patch[f.ROOT_POSE])])
        commit()

    def set_actuator_targets(self, entity, kind, values, actuator_ids=None, mask=None):
        bind = self._rigids[entity]
        matching = {i for i, actuator in enumerate(bind.ir.actuators) if actuator.kind == kind}
        ids = sorted(matching) if actuator_ids is None else list(actuator_ids)
        if any(i not in matching for i in ids) or len(set(ids)) != len(ids):
            raise ValueError(f"Invalid {kind} actuator IDs for {entity!r}")
        rows = self._rows(mask)
        values = self._array(values)
        if values.shape != (len(rows), len(ids)) or not torch.isfinite(values).all():
            raise ValueError("Expected finite actuator values with shape (selected rows, selected actuators)")
        if len(rows) and ids:
            self._cache = None
            bind.targets[TARGET[kind]][rows[:, None], self._ids_tensor(ids)] = values
            bind.update_targets(rows)

    def reset_envs(self, mask=None):
        rows = self._rows(mask)
        for asset in self._native_assets.values():
            asset.reset(env_ids=rows)
        self._cache = None

    def step(self):
        for bind in self._rigids.values():
            bind.step()
        self._sim.step(render=False)
        self._did_step = True
        self._valid_contacts.fill_(True)
        for node in self._contact_nodes:
            for sensor in node._sensors:
                sensor.update(self._dt)
        for native in self._native_assets.values():
            native.update(self._dt)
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
        self._sync_rows = rows
        self._sync_state = {name: self._array(state[name][f.BODY_POSE]) for name in self._visual_irs}
        self._cameras.invalidate()
        if self.kit:
            self._write_visual_xforms(rows, [(suffix, self._sync_state[name][:, i])
                                             for (name, i), suffix in self._visual_paths.items()])
        else:
            for (name, i), obj in self._visuals.items():
                pose = self._sync_state[name][:, i]
                physical = torch.cat((pose[:, :3] + self._origins[rows], xyzw(pose[:, 3:])), dim=1)
                obj.write_root_link_pose_to_sim_index(root_pose=physical.contiguous(), env_ids=rows)
        self._sim.forward()

    def _write_visual_xforms(self, rows, updates):
        from pxr import Sdf
        from ._usd import set_pose

        indices = rows.tolist()
        host = [(suffix, poses.cpu().numpy()) for suffix, poses in updates]
        with Sdf.ChangeBlock():
            for suffix, poses in host:
                for env, pose in zip(indices, poses, strict=True):
                    prim = self._sim.stage.GetPrimAtPath(_ENV.format(env) + suffix)
                    set_pose(prim, pose)

    def _mount_pose(self, entity, link, rows):
        from unienv_sim.state.kinematics import compose_pose

        fused = "physics" in self.roles
        ir = self._rigids[entity].ir if fused else self._visual_irs[entity]
        frame = next((frame for frame in ir.frames if frame.name == link), None)
        link = frame.link if frame is not None else link
        idx = next(i for i, item in enumerate(ir.links) if item.name == link)
        if fused:
            pose = self.body_poses(entity)[rows, idx]
        else:
            pose = self._sync_state[entity][torch.searchsorted(self._sync_rows, rows), idx]
        if frame is not None:
            local = self._array((*frame.origin.position, *frame.origin.quat)).expand_as(pose)
            pose = compose_pose(pose, local, self.backend)
        return pose

    def apply_reset_sample(self, sample, mask=None):
        from unienv_sim.assets.runtime_overrides import checked_draw
        from .components import BodyProperties

        body_properties = BodyProperties(self)
        rows = self._rows(mask)
        requested = scene_scales(self.scene, self.backend_name)
        if requested != self._scales:
            raise ValueError(f"{self.backend_name}: changing ObjectSpec.scale requires a full reload")
        for name, bind in self._rigids.items():
            asset_key = name
            fields = sample.values.get(name, {})
            if name in self._slots:
                choice = self._slots_by_name[name].choices[self._slots[name]].name
                fields = fields.get("choices", {}).get(choice, {})
                asset_key = slot_asset_key(name, choice)
            for prop in ("mass", "friction", "restitution"):
                if prop not in fields:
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
                if override.scope != "link" or override.field != "mass" or bind.native is None:
                    raise NotImplementedError(f"{self.backend_name}: unsupported runtime override {override}")
                body = bind.index.native_body_ids[bind.index.body_names.index(override.target)]
                values = self._array(checked_draw(override, values, name))[:, None] * self._scales.get(asset_key, 1.)**3
                body_properties._set_mass(bind.native, (body,), rows, values, scale_inertia=override.scale_inertia)
        self.update_scene(sample, mask)

    def update_scene(self, sample, mask=None):
        if self._cameras:
            self._cameras.update(sample, self._rows(mask))

    def render(self, requests, mask=None):
        return self._cameras.render(requests, self._rows(mask)) if requests else {}

    def output_metadata(self, camera, output, renderer):
        data = {"render_device": self.device}
        if output == "normals":
            data.update(frame="camera", invalid="nan")
        return data


class KitWorld(IsaacWorld):
    kit = physx = True
    spec = KIT


class NewtonWorld(IsaacWorld):
    kit = physx = False
    spec = NEWTON


class NewtonKitWorld(IsaacWorld):
    kit = True
    physx = False
    spec = HYBRID
