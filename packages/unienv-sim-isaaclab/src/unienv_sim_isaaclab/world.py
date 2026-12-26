"""Isaac Lab 3 World and Renderer on the shared USD scene pipeline."""

import math
from contextlib import contextmanager
from functools import lru_cache, partial
from hashlib import sha256
from types import MappingProxyType

import numpy as np
import torch
from unienv_interface.backends.pytorch import PyTorchComputeBackend
from unienv_interface.space import DictSpace

from unienv_sim.assets.ir import SCALAR_JOINT_TYPES
from unienv_sim.scene import ObjectSpec, RobotSpec
from unienv_sim.state import fields as f
from unienv_sim.state.arrays import host_array
from unienv_sim.state.layout import slot_asset_key, slot_entity
from unienv_sim.state.kinematics import compose_pose, link_pose_map
from unienv_sim.state.spaces import deformable_state_space, entity_state_space, slot_active_space, slot_choice_space
from unienv_sim.world.timing import physics_substep
from unienv_sim.world import Renderer, SimWorld
from unienv_sim.plugins.torch_cuda import cuda_metadata
from unienv_sim.world.index import EntityIndex

from . import _native_options
from ._binding import Binding, NativeEntry, TARGET, xyzw
from ._deformables import NodalBinding, author as author_deformable, author_attachments
from ._overrides import apply_sampled_overrides
from ._report import physics_decisions, render_decisions
from ._runtime import cuda_device, launch, optix_unavailable, require_newton_mujoco, require_optix
from ._state import checked_state, pack_slots, plan_slot_writes
from ._scale import ScaledAsset, scaled, scene_scales
from ._visual_mirror import ENV as _ENV, ENV0 as _ENV0, REGEX as _REGEX, VisualMirror
from .spec import NEWTON, OVPHYSX


@lru_cache(maxsize=256)
def _index_tensor(device, indices):
    return torch.tensor(indices, device=device, dtype=torch.long)


class IsaacWorld(SimWorld, Renderer):
    """One live Isaac Lab simulation per process; all environments share it."""

    backend = PyTorchComputeBackend
    uses_newton = uses_ovphysx = False

    def __init__(self, scene=None, *, num_envs, device=None, seed=None, options=None):
        backend_name = self.spec.name
        self.capabilities = self.spec.physics.capabilities
        self.render_capabilities = self.spec.render.capabilities
        device = cuda_device(device)
        if scene is None:
            Renderer.__init__(self, num_envs=num_envs, device=device, backend_name=backend_name)
            # Renderer-only worlds do not run SimWorld.__init__.
            self._world_debug = self._debug_from_env()
            self.options = {}
        else:
            if self.uses_newton:
                require_newton_mujoco()
            scene_scales(scene, backend_name)
            super().__init__(scene, num_envs=num_envs, device=device, seed=seed, options=options, backend_name=backend_name)
        unknown = self.options.keys() - {*_native_options.adapter_keys(self.backend_name), self.physics_options_group}
        if unknown:
            raise ValueError(f"{self.backend_name}: unknown options {sorted(unknown)}")
        self._dt = (float(self.options["timestep"]) if "timestep" in self.options else
                    physics_substep(scene.control_dt, .005, rounding="ceil") if scene else .005)
        if self.uses_newton:
            self.options = _native_options.newton_contact_options(self.options)
        else:
            from ._native_options import PHYSX_LIMIT_OPTION, PHYSX_LIMIT_STIFFNESS

            self._tendon_limit_stiffness = float(self.options.get(PHYSX_LIMIT_OPTION, PHYSX_LIMIT_STIFFNESS))
            if not math.isfinite(self._tendon_limit_stiffness) or self._tendon_limit_stiffness <= 0.:
                raise ValueError(f"{PHYSX_LIMIT_OPTION} must be finite and positive")
            self._convex_contact_floor = _native_options.convex_contact_floor(self.options)
        self._runtime_materials_on_cpu = self.options.get(_native_options.OVPHYSX_HOST_MATERIALS, False)
        if type(self._runtime_materials_on_cpu) is not bool:
            raise ValueError("ovphysx: runtime_materials_on_cpu must be a bool")
        self._spacing = float(self.options.get("env_spacing", 4.))
        if not math.isfinite(self._spacing) or self._spacing <= 0:
            raise ValueError("env_spacing must be positive and finite")
        self.world_timestep = self._dt
        self._solver_overflow = None
        self._park_callback = None
        self._rigid_slots = {}
        self._warned_multiccd_step = False
        self._native_sensors = []
        self._soft_cfgs, self._deformables = {}, {}
        self._attachment_mounts = {}
        self._native_assets = {}
        self._raw_assets = False
        self._interval_remaining = 0
        self._sim = self._cameras = None
        self._speed_clamp = None
        self._mirror = VisualMirror(self)
        self._cache = None
        self._all_rows = None
        self._mask_indices = None
        self._target_ids = {}
        self._reset_selection = None
        self._entries, self._rigids, self._choices = {}, {}, {}
        self._unloaded, self._slot_sources, self._variant_names = {}, {}, {}
        self._sensor_paths, self._splats, self._splat_poses = {}, {}, {}
        self._scales = {}
        self._scaled_handles = []
        self._native_visual_plans = {}
        self._native_visual_proofs = {}
        self._composed_usd = {}
        self._pid_layers = {}
        self._restitution = {}
        self._limit_count = 0
        self._collider_paths = {}
        self._geom_identity = None
        self._index, self._space = {}, None
        self._park_visuals = None
        self._origins = self._clone_plan = self._build_sample = self._valid_contacts = None
        self._did_step = False
        self._native_checkpoint = None
        self._native_checkpoint_refusal = None
        self._sidecar = None

    @property
    def native(self):
        return self._sim

    @property
    def native_assets(self):
        """Isaac Lab asset instances keyed by the authored entity/variant names."""
        # A retained handle can read finite differences or submit targets and
        # wrenches behind our back. Keep the original cadence from here on.
        if self.uses_ovphysx:
            for slot in self._rigid_slots.values():
                slot.release()
            self._rigid_slots.clear()
        self._raw_assets = True
        self._flush_assets()
        return MappingProxyType(self._native_assets)

    @property
    def index(self):
        return self._index

    @property
    def state_space(self):
        return self.overlay_controller_space(self._space)

    def _array(self, data, dtype=torch.float32):
        return self.backend.asarray(data, device=self.device, dtype=dtype)

    def _zeros(self, *shape):
        return torch.zeros(shape, device=self.device)

    def _ids_tensor(self, data):
        if isinstance(data, (tuple, list)):
            return _index_tensor(self.device, tuple(data))
        return self._array(data, torch.long)

    def _row_ids(self, mask):
        if mask is None:
            return super()._row_ids(mask)
        return self._rows(mask)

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
        self._tactile = None
        self._checkpoint_sensors = {}
        self._first_step_data = None
        self._pair_reader = None
        self._sidecar = None
        self._native_visual_plans = {}
        self._native_visual_proofs = {}
        self._built_visual_assets = {}
        self._composed_usd = {}
        self._speed_clamp = None
        if self._sim is None:
            self._clear_pid_layers()
            return
        sim, self._sim = self._sim, None
        try:
            if self.uses_newton:
                if self._cameras:
                    self._cameras.flush_cells()
                if self._park_callback is not None:
                    sim.backend_manager.unregister_post_solver_substep_callback(self._park_callback)
                    self._park_callback = None
                if self._solver_overflow is not None:
                    self._solver_overflow.flush()
                    sim.backend_manager.release_solver_observables(self._solver_overflow)
                    self._solver_overflow = None
                sim.backend_manager.release_solver_observables(self)
            elif self.uses_ovphysx:
                for slot in self._rigid_slots.values():
                    slot.view.close()
            if self._park_visuals is not None:
                self._park_visuals.close()
                self._park_visuals = None
            self._mirror.close_writer()
            type(sim).clear_instance()
        finally:
            self._rigid_slots.clear()
            self._rigids = {}
            self._deformables.clear()
            self._soft_cfgs.clear()
            self._attachment_mounts.clear()
            self._target_ids.clear()
            self._mask_indices = None
            self._splats = {}
            self._native_assets = {}
            self._native_sensors.clear()
            self._cameras = None
            self._cache = None
            self._mirror.reset()
            self._clear_pid_layers()

    def _clear_pid_layers(self):
        for _, temp in self._pid_layers.values():
            temp.cleanup()
        self._pid_layers.clear()

    def close(self):
        try:
            super().close()
        finally:
            self._drop()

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
        proxy_bodies = []
        if "physics" in roles and scene.deformables:
            # Match the actual prototype set: reload slots contain only the
            # chosen asset while park slots contain every variant.
            names = [item.name for item in (*scene.robots, *scene.objects)]
            for slot in scene.slots:
                for i, obj in enumerate(slot.choices):
                    if self.slot_modes[slot.name] != "reload" or int(sample.values[slot.name]["choice"][0]) == i:
                        names.append(slot_asset_key(slot.name, obj.name))
            if self.uses_newton:
                from ._deformables import refuse as refuse_deformable

                for element, owner, role, _, _ in self.native_inputs.bindings:
                    if (role != "physics" or element.kind != "sensor"
                            or element.data.get("type") not in {"contact_group", "contact_force"}):
                        continue
                    if element.data.get("partner") is not None:
                        from unienv_sim.components.contracts import refuse_contact_partner

                        refuse_contact_partner(self.backend_name, owner or element.name,
                                               "Newton's coupled rigid/deformable solver has no contact sensor")
                    refuse_deformable(self.backend_name, scene.deformables[0], "rigid_coupling",
                                      "cannot use contact sensors with experimental Newton coupling")
                proxy_bodies = [f"{_REGEX}/Entity{i}" for i, name in enumerate(names)
                                if any(link.collisions for link in physics_assets[name].ir.links)]
        if self.uses_newton and "physics" in roles:
            _native_options.validate_newton_contacts(physics_assets)
        self._drop()
        self._built_visual_assets = visual_assets
        routes = self.render_plan.routes if "render" in roles else {}
        if any(variant == "optix" for outputs in routes.values() for _, variant in outputs):
            if scene.splats:
                raise optix_unavailable("Newton OptiX cannot share a model with Gaussian splats")
            require_optix(self.device)
        ovrtx_outputs = {key for outputs in routes.values() for key, variant in outputs if variant == "ovrtx"}
        if ovrtx_outputs and "physics" not in roles and any(s.representation == "cloth" for s in scene.deformables):
            from ._graphics import check_split_cloth_shading

            check_split_cloth_shading(self.backend_name, self.render_options)
        if "rgb" in ovrtx_outputs:
            from ._ovrtx import require_rgb

            require_rgb(self.device, self.backend_name)
        options = self.options if "physics" in roles else None
        if options is not None and self.uses_newton:
            options = _native_options.rigid_contact_options(
                options, physics_assets, dense_defaults=not (scene.deformables or scene.slots))
        physics = launch(device=self.device, ovphysx=self.uses_ovphysx,
                         ovrtx=bool(ovrtx_outputs),
                         options=options,
                         physics_scene=scene if "physics" in roles else None, proxy_bodies=proxy_bodies)
        from isaaclab.sim import SimulationCfg, SimulationContext
        from pxr import UsdGeom
        from ._cameras import Cameras

        self.scene = scene
        self._start_build(scene, sample)
        self._cameras = Cameras(self, scene, sample, _REGEX) if "render" in roles else None
        if self.uses_newton:
            physics.load_visual_shapes = bool(self._cameras and self._cameras.configs)
        self._sim = SimulationContext(SimulationCfg(
            physics=physics, device=self.device, dt=self._dt, gravity=scene.physics.gravity,
            create_stage_in_memory=True, save_logs_to_file=False,
        ))
        try:
            stage = self._sim.stage
            UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
            UsdGeom.SetStageMetersPerUnit(stage, 1.)
            UsdGeom.Xform.Define(stage, _ENV0)
            self._backdrop = self._mirror.backdrop(visual_assets) if self._cameras else None
            if self._cameras and self._cameras.splats:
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
                    self.record_built_asset_ir(name, handle.ir)
                    self._spawn_physics(i, name, spec, values, handle, visual)
                _native_options.observe(self, self._sim.cfg.physics)
                for i, spec in enumerate(scene.deformables):
                    self._soft_cfgs[spec.name] = author_deformable(self, spec, i)
            else:
                self._mirror.spawn(scene, visual_assets)
                self.prepare()
                self.compile()
        except BaseException:
            self._drop()
            raise

    def _start_build(self, scene, sample):
        self._mirror.reset()
        self._scales = scene_scales(scene, self.backend_name)
        self.record_built_assets({}, dict(self._scales))
        self._entries, self._rigids, self._choices = {}, {}, {}
        self._unloaded = {}
        self._slot_sources = {slot_asset_key(slot.name, spec.name): (slot.name, i)
                              for slot in scene.slots for i, spec in enumerate(slot.choices)}
        self._variant_names = {slot_entity(slot.name, spec.name): slot_asset_key(slot.name, spec.name)
                               for slot in scene.slots for spec in slot.choices}
        self._sensor_paths = {}
        self._build_sample = sample
        self._scaled_handles = []
        self._composed_usd = {}
        self._pid_layers = {}
        self._restitution = {}
        self._limit_count = 0
        self._collider_paths = {}
        self._geom_identity = None
        self._splats = {}
        self._splat_poses = {}
        self._did_step = False
        self._native_checkpoint = None
        self._native_checkpoint_refusal = None
        self._valid_contacts = torch.zeros(self.batch_size, dtype=torch.bool, device=self.device)
        self._checkpoint_contacts = {}
        self._checkpoint_sensors = {}
        self._tactile = None
        self._checkpoint_contact_rows = torch.zeros_like(self._valid_contacts)

    def _scale_asset(self, handle, scale, name):
        consumer = (f"{self.backend_name}:physics" if handle.role == "physics"
                    else f"{self.backend_name}.{next(iter(self.render_plan.lighting), self.render_capabilities.renderers[0])}")
        result = scaled(handle, scale, name, consumer)
        if isinstance(result, ScaledAsset):
            self._scaled_handles.append(result)
        return result

    def _spawn_physics(self, index, name, spec, values, handle, visual):
        from isaaclab.actuators import IdealPDActuatorCfg, ImplicitActuatorCfg
        from isaaclab.assets import ArticulationCfg, RigidObjectCfg
        from pxr import UsdGeom
        from ._usd import attach_visuals, set_pose, spawn_physics

        ir = handle.ir
        path, regex = f"{_ENV0}/Entity{index}", f"{_REGEX}/Entity{index}"
        poses = values.get("base_pose", values.get("pose"))
        fixed = spec.fixed_base if isinstance(spec, RobotSpec) else spec.fixed
        base = ir.scene_base_joint
        native_root = base.child if base is not None else ir.root
        if base is not None and not np.allclose(poses, poses[:1], rtol=0., atol=1e-7):
            raise ValueError("An anchored Isaac scene wrapper needs the same local placement in every clone")
        resolved = None
        if self.uses_newton and any(a.kind == 'pid' for a in ir.actuators):
            from ._pid import plant_layer
            key = id(handle)
            if key not in self._pid_layers:
                self._pid_layers[key] = plant_layer(handle)
            resolved = self._pid_layers[key][0]
        elif handle.composition is not None:
            from ._composition import composed_stage

            key = id(handle)
            if key not in self._composed_usd:
                resolved = composed_stage(handle, consumer=self.backend_name, newton=self.uses_newton)
                # Anonymous opinions cannot be checked against disk during G7.
                root = resolved[1].GetRootLayer()
                pin = None
                if self.uses_newton and root.anonymous and (ir.couplings or ir.loop_closures):
                    pin = sha256(root.ExportToString().encode()).hexdigest()
                self._composed_usd[key] = resolved, pin
            resolved, _ = self._composed_usd[key]  # Own the anonymous layer for the lifetime of its references.
        # Preserve the world weld and each link, even after the last DOF is removed.
        frozen_fixed_base = (fixed and isinstance(spec, RobotSpec) and bool(ir.frozen_joints)
                             and all(j is ir.standalone_scene_base for j in ir.movable_joints))
        links, joints, mapped_restitution, empty_frames, collider_paths, limit_count = spawn_physics(
            self._sim.stage, path, handle, poses[0], fixed, newton=self.uses_newton,
            isolate_clones=self.batch_size > 1 and self.uses_ovphysx, consumer=self.backend_name,
            overrides=self.physics_plan.override_bindings.get(name, ()), resolved=resolved,
            disable_gravity=spec.disable_gravity, frozen_fixed_base=frozen_fixed_base)
        self._limit_count += limit_count
        self._collider_paths[name] = collider_paths
        self._restitution[name] = mapped_restitution, "restitution" in values
        articulated = bool(joints) or frozen_fixed_base
        if visual is not None and self._cameras.configs:
            destinations = links
            if fixed and not articulated and base is None:
                prim = links[ir.root]
                destinations = {ir.root: prim}
                for j, (link, local) in enumerate(link_pose_map(ir).items()):
                    if link != ir.root:
                        child = UsdGeom.Xform.Define(self._sim.stage, prim.GetPath().AppendChild(f"WeldedVisual{j}"))
                        set_pose(child.GetPrim(), (*local.position, *local.quat))
                        destinations[link] = child.GetPrim()
            label = partial(self._cameras.label_visual, name)
            plan = None
            if (self.uses_newton and fixed and not handle.native and not articulated and base is None and len(destinations) == 1
                    and set(self._cameras.passes) == {"ovrtx"} and not self._cameras.passes["ovrtx"].levels
                    and isinstance(spec, ObjectSpec)
                    and spec.render_visibility == "normal"  # hidden objects need per-visual authoring
                    and spec.name == name):  # slot/runtime representations are not changed on this route
                from unienv_sim.assets._native_visual import attach_native_visual, native_visual

                plan = native_visual(visual)
            if plan is None:
                attach_visuals(self._sim.stage, visual, destinations, label=label)
            else:
                proof = attach_native_visual(self._sim.stage, plan, destinations[ir.root])
                self._native_visual_plans[name] = plan, proof['rigid_prim']
        defaults = {}
        for j in ir.movable_joints:
            if j.type not in SCALAR_JOINT_TYPES or j.limits is None:
                continue
            lo, hi = j.limits.lower, j.limits.upper
            # USD degree conversion and then PhysX float32 can narrow bounds by
            # an ulp. Lab's build-time defaults are only a validation seed.
            margin = min(1e-5, (hi - lo) / 3)
            defaults[joints[j.name]] = max(lo + margin, min(j.default_position, hi - margin))
        # USD Physics dispatch maps the PD gains above. Armature is an
        # independent generalized inertia and cannot be recovered from them.
        scalar = [j for j in ir.movable_joints if j.type in SCALAR_JOINT_TYPES]
        armature = {joints[j.name]: j.armature for j in scalar if j.armature}
        # Newton consumes the actuator-config field directly. PhysX uses
        # the absolute tensor friction channels when the simulation binds.
        friction = {joints[j.name]: j.friction for j in scalar if j.friction} if self.uses_newton else {}
        pinned_base = ir.standalone_scene_base if fixed else None
        if base is not None and pinned_base is None:
            regex = str(links[native_root].GetPath()).replace(_ENV0, _REGEX, 1)
        groups = {}
        if joints:
            from re import escape

            pid_joints = {joints[a.joint] for a in ir.actuators if a.kind == 'pid'} if self.uses_newton else set()
            other = sorted(j for j in joints.values() if isinstance(j, str) and j not in pid_joints) if pid_joints else ['.*']
            if other:
                members = set(other)
                groups['drives'] = ImplicitActuatorCfg(joint_names_expr=[escape(j) for j in other] if pid_joints else other,
                    stiffness=None, damping=None,
                    armature={k:v for k,v in armature.items() if not pid_joints or k in members} or None,
                    friction={k:v for k,v in friction.items() if not pid_joints or k in members} or None)
            if pid_joints:
                # spawn=None: Lab must claim these DOFs for native stepping and
                # reset, but the pre-authored DrivePID prims own the actual law.
                # This group is not a portable PD fallback and must never spawn
                # an implicit or explicit Lab actuator.
                groups['native_pid'] = IdealPDActuatorCfg(joint_names_expr=[escape(j) for j in sorted(pid_joints)],
                                                          stiffness=0., damping=0.)
        cfg = (ArticulationCfg(prim_path=regex, spawn=None,
                               init_state=(ArticulationCfg.InitialStateCfg(joint_pos={}, joint_vel={}) if frozen_fixed_base
                                           else ArticulationCfg.InitialStateCfg(joint_pos=defaults or {".*": 0.})),
                               actuators=groups)
               if articulated else
               RigidObjectCfg(prim_path=regex, spawn=None))
        bodies = {key: (p if articulated else links[native_root]).GetName() for key, p in links.items()}
        if pinned_base is not None:
            self.record_built_asset_ir(name, ir.with_pinned_scene_base())
        self._entries[name] = NativeEntry(cfg, ir, fixed, poses, joints, bodies, empty_frames,
                                          pinned_base is not None, frozen_fixed_base)
        sensor_links = (links if articulated or base is not None else {ir.root: links[ir.root]})
        self._sensor_paths[name] = {key: str(p.GetPath()).replace(_ENV0, _REGEX, 1) for key, p in sensor_links.items()}

    def native_entry(self, entity):
        """Return the pending native config for a build-scoped sensor."""
        return self._entries.get(entity)

    def sensor_paths(self, entity):
        """Native sensor mount paths are available only for ordinary entities."""
        return None if entity in self._slot_sources else self._sensor_paths.get(entity)

    @property
    def native_sensor_count(self):
        return len(self._native_sensors)

    @staticmethod
    def numbered_path(path, index):
        return path.replace(_REGEX, _ENV.format(index), 1)

    def activate_contact(self, path):
        from isaaclab.sim.schemas import activate_contact_sensors

        for i in range(self.batch_size):
            activate_contact_sensors(self.numbered_path(path, i), stage=self._sim.stage)

    def track_native_sensor(self, sensor):
        self._native_sensors.append(sensor)
        return sensor

    def read_mount_motion(self, entity, link):
        bind = self._rigids[entity]
        col = bind.index.body_names.index(link)
        pose = self.body_poses(entity)[:, col]
        if bind.index.native_body_ids[col] < 0 or (bind.fixed and not bind.joints and not bind.scene_base):
            zero = self._zeros(self.batch_size, 3)
            return pose, zero, zero
        twist = bind.native.data.body_link_vel_w.torch[:, bind.index.native_body_ids[col]]
        return pose, twist[:, :3], twist[:, 3:]

    def prepare(self, mask=None):
        from isaaclab.cloner import CloneCfg, clone_plan_from_env_0
        from isaaclab.utils import instantiate

        from dataclasses import replace

        # Newton imports only the declared clone source subtrees. The tensor
        # view for a scene wrapper selects the mobile base, but cloning must
        # import its enclosing prototype to keep scenery, joints and filters.
        cfgs = [replace(e.cfg, prim_path=e.cfg.prim_path.split('/Asset/', 1)[0])
                if e.ir.scene_base and self.uses_newton else e.cfg for e in self._entries.values()]
        cfgs += list(self._mirror.configs.values()) + list(self._splats.values())
        if "physics" not in self.roles and not cfgs and (self._mirror.cloths or self.scene.stains):
            from ._ovrtx_cloth import clone_anchor

            cfgs.append(clone_anchor(self))
        if self.uses_newton:
            from ._cable import author_cable_attachments

            for spec in self.scene.deformables:
                if spec.representation == "rod" and spec.attachments:
                    author_cable_attachments(self, spec, self._soft_cfgs[spec.name])
        cfgs += list(self._soft_cfgs.values())
        if self._backdrop is not None:
            cfgs.append(self._backdrop)
        if self.batch_size > 1 and self._cameras and "ovrtx" in self._cameras.passes:
            from ._ovrtx import route_ovrtx_clones

            # Fused assets and replay views both use pre-authored USD (spawn=None).
            route_ovrtx_clones(cfgs, newton=self.uses_newton)
        cfgs += [cfg for _, cfg in self._cameras.configs] if self._cameras else []
        positions = np.zeros((self.batch_size, 3), dtype=np.float64)
        width = math.ceil(math.sqrt(self.batch_size))
        positions[:, 0] = np.arange(self.batch_size) % width * self._spacing
        positions[:, 1] = np.arange(self.batch_size) // width * self._spacing
        self._origins = self._array(positions)
        if self._cameras and "ovrtx" in self._cameras.passes:
            from ._ovrtx import placement_extent, product_settings

            settings = product_settings(placement_extent(self.scene, self._build_sample, positions))
            for _, cfg in self._cameras.passes["ovrtx"].configs:
                cfg.render_settings = settings.copy()
        if "physics" not in self.roles and self.scene.stains and self._cameras and "ovrtx" in self._cameras.passes:
            from ._ovrtx_stains import StainMirror

            for spec in self.scene.stains:
                self._mirror.stains[spec.name] = StainMirror(self, spec, positions)
        plan = clone_plan_from_env_0(CloneCfg(clone_template=_ENV), cfgs, self.batch_size, self._spacing, positions=positions)
        self._raw_assets = False
        self._native_assets = {k: instantiate(e.cfg) for k, e in self._entries.items()}
        self._native_assets.update({k: instantiate(cfg) for k, cfg in self._soft_cfgs.items()})
        self._mirror.instantiate(instantiate)
        self._splats = {key: instantiate(cfg) for key, cfg in self._splats.items()}
        if self._cameras:
            try:
                self._cameras.instantiate()
            except (ImportError, OSError, RuntimeError) as exc:
                if "ovrtx" in self._cameras.passes:
                    from ._ovrtx import unavailable

                    raise unavailable(f"renderer initialization failed: {exc}", self.backend_name) from exc
                raise
        # Newton reads just the prototype, but the USD collision-group query
        # scans *the entire stage* on each source import. Expand the env tree
        # afterwards, unless native elements can address clones before compile.
        self._clone_plan = plan
        self._defer_usd = self.uses_newton and not self.native_inputs.bindings
        if self.uses_ovphysx and "physics" in self.roles:
            from ._ovphysx import share_physics_materials

            share_physics_materials(self._sim.stage, _ENV0)
        if not self._defer_usd:
            self._clone_usd()

    def _clone_usd(self):
        from isaaclab.cloner import usd_replicate

        usd_replicate(self._sim.stage, [_ENV0], [_ENV], np.arange(self.batch_size), positions=self._clone_plan.positions)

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

        # Whole-environment replication provides native rigid clone isolation.
        # Deformables instead need USD parsing and an explicit group per clone.
        physx_deformables = not self.uses_newton and bool(self._soft_cfgs)
        if "physics" in self.roles and self._suctions:
            from ._suction import replicate_with_welds

            replicate_with_welds(self, replicate)
        else:
            replicate(self._clone_plan)
        if self._defer_usd:
            self._clone_usd()
        if self.batch_size > 1 and (physx_deformables or (self.uses_ovphysx and self._entries)):
            from isaaclab.cloner import filter_collisions

            filter_collisions(self._sim.stage, self._sim.cfg.physics_prim_path, "/World/UniEnvCollisionGroups",
                              [_ENV.format(i) for i in range(self.batch_size)])
        if not self.uses_newton and self._soft_cfgs:
            for spec in self.scene.deformables:
                if spec.attachments:
                    author_attachments(self, spec, self._soft_cfgs[spec.name])
                    for attachment in spec.attachments:
                        entry = self._entries[attachment.entity]
                        if entry.fixed and not entry.joints:
                            self._attachment_mounts[attachment.entity] = spec
        if self.uses_newton:
            for spec in self.scene.deformables:
                for attachment in spec.attachments:
                    if spec.representation == "rod":
                        self._attachment_mounts[attachment.entity] = spec
        if self._cameras:
            self._cameras.author_lights()
        if self.uses_newton and "physics" in self.roles:
            from ._speed import DeviceClamp, capped, reject, selection

            caps = {name: limits for name, entry in self._entries.items() if (limits := capped(entry.ir))}
            for name, limits in caps.items():
                if selection(self.scene, self._entries[name].ir) is None:
                    reject(name, next(iter(limits)), "no allowed fallback for this asset")
            if caps:
                self._speed_clamp = DeviceClamp(self, caps)
            if self.scene.contact_pairs is not None:
                from ._contact_pairs import NewtonPairs

                self._pair_reader = NewtonPairs(self)
            if not self.scene.deformables and not self._sim.cfg.physics.solver_cfg.use_mujoco_cpu:
                from ._newton_overflow import SolverOverflow

                self._solver_overflow = SolverOverflow(self)
        try:
            if self.uses_newton and "physics" in self.roles:
                from ._newton_immovable import reset_with_filters

                reset_with_filters(self)
            else:
                self._sim.reset()
        except RuntimeError as exc:
            if self.uses_ovphysx:
                from ._ovphysx import check_material_capacity

                check_material_capacity(exc, self._sim.stage, _ENV0, self.batch_size)
            if self._cameras and "optix" in self._cameras.passes and "optix" in str(exc).lower():
                raise optix_unavailable(exc) from exc
            if self._cameras and "ovrtx" in self._cameras.passes and any(
                    term in str(exc).lower() for term in ("ovrtx", "rtx renderer", "gpu driver", "render backend")):
                from ._ovrtx import unavailable

                raise unavailable(f"renderer initialization failed: {exc}", self.backend_name) from exc
            raise
        render_options = {}
        if self._cameras and "optix" in self._cameras.passes:
            cells = self._cameras.passes["optix"].cells
            if cells.extent is not None:
                render_options["optix"] = {"extent": cells.extent}
            # Verify every registered camera backend, including distinct semantic filters.
            for _, cfg in self._cameras.passes["optix"].configs:
                renderer = self._sim.get_or_create_backend(cfg.renderer_cfg)
                if renderer.newton_sensor.backend != "optix":
                    raise optix_unavailable("Newton did not select OptiX; refusing Warp fallback")
        if self._cameras and "ovrtx" in self._cameras.passes:
            from ._ovrtx import tune_products

            capture = self._cameras.passes["ovrtx"]
            capture.ovrtx_renderer = tune_products(
                self._sim, capture.configs, self.backend_name,
                isolate_clones=self.batch_size > 1)
            slots = [s for s in self.slot_specs if "physics" not in self.roles or self.slot_modes[s] == "park"]
            if slots:
                from ._ovrtx_park import ParkVisuals

                self._park_visuals = ParkVisuals(self, slots, capture)
            for mirror in (*self._mirror.cloths.values(), *self._mirror.stains.values()):
                mirror.bind(capture.ovrtx_renderer)
            if self._native_visual_plans:
                from unienv_sim.assets._native_visual import read_attachment

                self._native_visual_proofs = {name: read_attachment(self._sim.stage, plan, path)
                                              for name, (plan, path) in self._native_visual_plans.items()}
                self._native_visual_plans.clear()
            render_options["ovrtx"] = {"async_rendering": self._cameras.ovrtx_async}
        if render_options:
            from unienv_sim.world.native_options import publish

            publish(self, "render", render_options)
        self._update_splats(self._build_sample, self._rows(None))
        if "physics" not in self.roles:
            return
        spaces, self._index = {}, {}
        def schema(ir, *, body_pose):
            return entity_state_space(ir, self.batch_size, backend=self.backend, device=self.device,
                                      dtype=torch.float32, body_pose=body_pose)

        contact_floor_results = {}
        for name, entry in self._entries.items():
            ir = entry.ir
            bind = self._rigids[name] = Binding(
                self, entry, self._native_assets[name], slot_source=self._slot_sources.get(name),
                overrides=self.physics_plan.override_bindings.get(name, ()))
            if not self.uses_newton and not entry.fixed and not entry.joints:
                from ._physx_contact import apply_convex_floor

                contact_floor_results[name] = apply_convex_floor(
                    self._sim.stage, bind.native.root_view, self._convex_contact_floor)
            if self.uses_newton and self._restitution[name][1] and bind.restitution_groups is None:
                from ._refusals import refuse

                refuse(self.backend_name, "physics.isaac.restitution.unsupported", f"entity/{name}",
                       f"{self.backend_name}: sampled restitution needs colliders on every selected body")
            if self.uses_ovphysx and not bind.welded_static:
                if name in self._slot_sources:
                    slot, _ = self._slot_sources[name]
                    values = self._build_sample.values[slot]["choices"][name.split("/", 1)[1]]
                else:
                    values = self._build_sample.values.get(name, {})
                if self._runtime_materials_on_cpu or {"restitution", "friction"} & values.keys():
                    from ._ovphysx import material_views

                    bind.material_views = material_views(self, name, bind, self._sensor_paths[name])
            damping_dofs = [(bind.joints[j.name][0], j.damping) for j in ir.movable_joints
                            if j.damping and j.name not in bind.drive_damped and len(bind.joints[j.name]) == 1]
            handle = self.physics_assets.get(name)
            if bind.drive_damped and handle is not None and handle.supplied:
                # A supplied USD may already author native viscous friction.
                # Clear that channel for a damping value owned by the drive.
                authored = {j.name for j in ir.movable_joints if j.damping}
                authored.update(d.target for d in self.physics_plan.override_bindings.get(name, ())
                                if d.scope == "joint" and d.field == "damping")
                damping_dofs.extend((bind.joints[j.name][0], 0.) for j in ir.movable_joints
                                    if j.name in bind.drive_damped and j.name in authored)
            if damping_dofs:
                indices, values = zip(*damping_dofs, strict=True)
                damping = self._array(values)[None, :].expand(self.batch_size, -1).contiguous()
                bind.native.write_joint_viscous_friction_coefficient_to_sim_index(
                    joint_viscous_friction_coeff=damping, joint_ids=self._ids_tensor(indices))
            if not self.uses_newton:
                if ir.tendons:
                    from ._tendons import write_physx_limits

                    write_physx_limits(self, name, bind)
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
                self._index[name], spaces[name] = bind.index, schema(bind.ir, body_pose=bind.has_link_poses)
        if self.uses_newton and "physics" in self.roles:
            for surface in self._surface_velocities:
                surface.bind(self)
            for cup in self._suctions:
                cup.bind()
        if not self.uses_newton:
            _native_options.publish_contact_coverage(self, contact_floor_results)
        if self._speed_clamp is not None:
            self._speed_clamp.bind(self, self._rigids)
        if self.uses_newton and "physics" in self.roles and not self.scene.deformables:
            self._first_step_data = _native_options.bind_newton_capacity(self)
            if self._first_step_data is not None:
                self._solver_overflow.bind(self, self._first_step_data)
        if self._pair_reader is not None:
            self._pair_reader.bind(self)
        for slot in self.scene.slots:
            split = slot.name in self.split_slots
            # A shared alias must be readable for every resident variant.
            variants = (self._rigids.get(slot_asset_key(slot.name, obj.name)) for obj in slot.choices)
            poses = not split and all(b.has_link_poses for b in variants if b is not None)
            space = spaces[slot.name] = schema(None if split else self.asset_ir(slot.name), body_pose=poses)
            space[f.SLOT_CHOICE] = slot_choice_space((obj.name for obj in slot.choices), self.batch_size,
                                                     backend=self.backend, device=self.device, dtype=torch.int32,
                                                     semantic=False, allow_empty=slot.allow_empty)
            if split:
                self._index[slot.name] = EntityIndex((), (slot.name,), (), ())
            for obj in slot.choices:
                key = slot_asset_key(slot.name, obj.name)
                bind = self._rigids.get(key)
                if split:
                    name = slot_entity(slot.name, obj.name)
                    spaces[name] = variant_space = schema(self.asset_ir(key),
                                                          body_pose=bind is not None and bind.has_link_poses)
                    if bind is None:
                        self._unloaded[key] = {field: self._zeros(*variant_space[field].shape) for field in variant_space.keys()}
                        ir = self.asset_ir(key)
                        self._index[name] = EntityIndex(tuple(j.name for j in ir.movable_joints),
                                                        tuple(link.name for link in ir.links), (), ())
                    else:
                        self._index[name] = bind.index
                    variant_space[f.ACTIVE] = slot_active_space(self.batch_size, backend=self.backend, device=self.device, semantic=False)
                elif bind is not None:
                    self._index.setdefault(slot.name, bind.index)
        from ._cable import CableBinding

        for spec in self.scene.deformables:
            name = spec.name
            cls = CableBinding if spec.representation == "rod" else NodalBinding
            self._deformables[name] = cls(self, spec, self._native_assets[name])
            spaces[name] = deformable_state_space(spec, self.rest_geometry(name), self.batch_size,
                                                  backend=self.backend, device=self.device, dtype=torch.float32)
        self._space = DictSpace(self.backend, spaces, device=self.device)
        # Park buffers must exist even when this compile's initial draw
        # happens to activate this variant in every row.
        for key, (slot, choice) in self._slot_sources.items():
            if self.slot_modes[slot] == "park":
                binding = self._rigids[key]
                if self.uses_newton and self._build_sample.values[slot]["choice"][0] != choice:
                    # Split choices need their own authored pose when thawed,
                    # not the offstage prototype used for solver construction.
                    binding.write(self._rows(None), {f.ROOT_POSE: binding.pose[:1].expand(self.batch_size, -1).clone()})
                binding.saved = binding.read(self._rows(None))
                binding.parked = torch.zeros_like(self._valid_contacts)
        if self.uses_newton and "park" in self.slot_modes.values():
            from ._newton_park import bind_parking

            self._park_callback = bind_parking(self)
        elif self.uses_ovphysx and not self._raw_assets and "park" in self.slot_modes.values():
            from ._ovphysx_park import bind_parking

            bind_parking(self)

    def _bindings(self, entity, rows):
        if entity in self._choices:
            for i, spec in enumerate(self.slot_specs[entity].choices):
                key = slot_asset_key(entity, spec.name)
                if key in self._rigids:
                    yield self._rigids[key], self._choices[entity][rows] == i
        else:
            key = self._variant_names.get(entity, entity)
            yield self._rigids[key], None

    def state(self, mask=None, *, include_native=False):
        if include_native:
            return {**self.state(mask), **self.native_state(mask)}
        if self._solver_overflow is not None and self.debug:
            self._solver_overflow.flush(self._rows(mask))
        if self._cache is None:
            rows = self._rows(None)
            self._cache = {key: binding.read(rows) for key, binding in self._rigids.items() if key not in self._slot_sources}
            self._cache.update({key: binding.read(rows) for key, binding in self._deformables.items()})
            pack_slots(self, rows, self._cache)
        if mask is None:
            return self.overlay_controller_state(self._cache)
        rows = self._rows(mask)
        return self.overlay_controller_state({name: {key: value[rows] for key, value in data.items()}
                                            for name, data in self._cache.items()}, mask)

    def write_state(self, fields, mask=None):
        if f.NATIVE in fields:
            self.write_native_state({f.NATIVE: fields[f.NATIVE]}, mask)
            return
        fields, commit = self.stage_controller_write(fields, mask)
        rows = self._rows(mask)
        updates = checked_state(self, fields, rows)
        for name in self._attachment_mounts:
            patch = updates.get(name, {})
            if f.ROOT_POSE in patch:
                # Initial placement and snapshots echo the immutable mount pose.
                # Do not read it back from the GPU just to compare it.
                patch.pop(f.ROOT_POSE)
        for name, patch in updates.items():
            if name in self._rigids and self._rigids[name].fixed:
                patch.pop(f.ROOT_TWIST, None)
        self.complete_slot_writes(fields, updates, rows, mask)
        changes, actions = plan_slot_writes(self, rows, updates)
        for cup in self._suctions:
            cup._release_writes(fields, rows)
        if len(rows) and updates:
            self._cache = None
            if self._cameras:
                self._cameras.invalidate()
            if rows is self._all_rows:
                self._valid_contacts.fill_(False)
            else:
                self._valid_contacts.index_fill_(0, rows, False)
            if self._pair_reader is not None:
                self._pair_reader.invalidate(rows)
            poses_changed = False
            for name, choice in changes.items():
                self._choices[name][rows] = choice
                if name in self._rigid_slots and not self._raw_assets:
                    self._rigid_slots[name].write(rows, updates[name])
                    poses_changed = True
            for name, selected, patch, active in actions:
                bind = self._rigids.get(name)
                if not len(selected):
                    continue
                if name in self._deformables:
                    poses_changed |= f.VERTEX_POS in patch
                    self._deformables[name].write(selected, patch)
                    continue
                if bind is None:
                    for field, values in patch.items():
                        self._unloaded[name][field][selected] = values
                    continue
                poses_changed |= active is not None or bool(patch.keys() & {f.ROOT_POSE, f.JOINT_POS})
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
            if poses_changed and self._native_sensors:
                # Ray samplers are due by time. Teleporting rows advances no clock.
                from isaaclab.sensors.ray_caster.base_ray_caster import BaseRayCaster
                for sensor in self._native_sensors:
                    if isinstance(sensor, BaseRayCaster):
                        sensor.reset(env_ids=rows)
            if self.uses_ovphysx and poses_changed and self._cameras and self._cameras.passes:
                # Publish geometric edits required by an active camera pass only.
                self._sim.forward()
        commit()

    def _write_binding(self, name, rows, patch):
        if not len(rows) or not patch:
            return
        self._rigids[name].write(rows, patch)
        if self._target_ramps and name in self._target_ramps and f.ACTUATOR_TARGET_POS in patch:
            self._target_ramps[name].reset(self._position_target_cache(name), rows)

    def _park(self, key, rows, pose=None):
        if not len(rows):
            return
        slot, i = self._slot_sources[key]
        bind = self._rigids[key]
        pose = self.slot_parking_pose(slot, i, len(rows)) if pose is None else pose
        bind.freeze(rows, pose)

    def park_slot_choice(self, slot, choice, pose, mask):
        if self.uses_ovphysx and slot in self._rigid_slots:
            # An explicit custom parking pose bypasses the grouped slot write.
            self._rigid_slots.pop(slot).release()
        key = slot_asset_key(slot, self.slot_specs[slot].choices[choice].name)
        self._park(key, self._rows(mask), pose)
        self._cache = None

    def set_actuator_targets(self, entity, kind, values, actuator_ids=None, mask=None):
        key = entity, kind, None if actuator_ids is None else tuple(actuator_ids)
        if (plan := self._target_ids.get(key)) is None:
            ir = self.asset_ir(entity)
            matching = {i for i, actuator in enumerate(ir.actuators) if actuator.command_kind == kind}
            ids = tuple(sorted(matching)) if actuator_ids is None else key[2]
            if any(i not in matching for i in ids) or len(set(ids)) != len(ids):
                raise ValueError(f"Invalid {kind} actuator IDs for {entity!r}")
            plan = ids, self._ids_tensor(ids), ids == tuple(range(len(ir.actuators)))
            if len(self._target_ids) >= 256:
                self._target_ids.clear()
            self._target_ids[key] = plan
        ids, cols, all_columns = plan
        rows = self._rows(mask)
        if isinstance(values, torch.Tensor):
            host = values if values.device.type == "cpu" else None
        else:
            host = host_array(values)
        values = torch.as_tensor(host, dtype=torch.float32) if host is not None else self._array(values)
        if host is not None and not values.isfinite().all():
            raise ValueError("Expected finite actuator values")
        if values.shape != (len(rows), len(ids)):
            raise ValueError("Expected actuator values with shape (selected rows, selected actuators)")
        values = values.to(self.device) if host is not None else values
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
            if kind == "position" and self._target_ramps and entity in self._target_ramps:
                self._target_ramps[entity].reset(self._position_target_cache(entity), (rows[:, None], cols))

    def env_ids(self, mask):
        if self._reset_selection is not None and mask is self._reset_selection[0]:
            return self._reset_selection[1]
        return super().env_ids(mask)

    def reset(self, *, seed=None, mask=None, **kwargs):
        if not self.is_built:
            return super().reset(seed=seed, mask=mask, **kwargs)
        ids = self.env_ids(mask)
        rows = self._rows(None) if len(ids) == self.batch_size else self._ids_tensor(ids)
        previous, self._reset_selection = self._reset_selection, (mask, ids, rows)
        try:
            return super().reset(seed=seed, mask=mask, **kwargs)
        finally:
            self._reset_selection = previous

    def convert_initial_state_array(self, value, space):
        # Sampling already happens on the CPU. Keep the packed state there
        # through validation instead of copying it back to check finite values.
        return torch.as_tensor(value, dtype=space.dtype)

    def _flush_assets(self):
        for bind in self._rigids.values():
            bind.flush()

    def reset_envs(self, mask=None):
        rows = self._rows(mask)
        if self.uses_ovphysx and self.debug and len(rows) == self.batch_size:
            for name, slot in list(self._rigid_slots.items()):
                if not slot.check(name):
                    self._rigid_slots.pop(name).release()
        if self._cameras and len(rows) == self.batch_size:
            self._cameras.flush_cells()
        if self._solver_overflow is not None and (mask is None or self.debug):
            self._solver_overflow.flush(rows)
        for bind in self._rigids.values():
            bind.flush()
            bind.dirty = bool(bind.targets)
        for asset in self._native_assets.values():
            asset.reset(env_ids=rows)
        for sensor in self._native_sensors:
            sensor.reset(env_ids=rows)
        if self._cameras:
            self._cameras.reset()
        self._checkpoint_contact_rows[rows] = False
        self._valid_contacts[rows] = False
        if self._pair_reader is not None:
            self._pair_reader.reset(rows)
        self._cache = None

    def bind_joint_force_reader(self, entity, names, quantity):
        from .sensors import projected_joint_force

        return projected_joint_force(self, entity, names)

    @contextmanager
    def control_interval(self, ticks, dt, *, defer_targets=False, return_state=False, fold=False):
        with super().control_interval(ticks, dt, defer_targets=defer_targets, return_state=return_state) as scope:
            previous = self._interval_remaining
            self._interval_remaining = ticks
            try:
                yield scope
            finally:
                self._interval_remaining = previous
                self._flush_assets()  # also on early exit

    def step(self):
        schedule = None
        if self.uses_newton:
            self._staging_ticks = 0
            schedule = self._target_schedule
            if schedule is not None:
                # Both explicit drives and native servos consume targets in bind.step().
                schedule.apply(self, schedule.tick)
            for binding in self._deformables.values():
                if isinstance(binding, NodalBinding):
                    binding.update_pins(self._rows(None))
        managed = self.uses_newton and not self._raw_assets
        for bind in self._rigids.values():
            # Native drives consume persistent control buffers in Newton's
            # physics graph. Passive asset state writes already go to sim.
            if not managed or bind.dirty or bind.explicit:
                if self.uses_ovphysx and bind.slot_source and bind.slot_source[0] in self._rigid_slots:
                    bind.pending_slot = None  # Lab's next update refreshes the root buffers.
                    continue
                bind.step()
        if self._suctions:
            self._begin_suction()
        self._sim.step(render=False)
        if self._suctions:
            self._end_suction()
        if self._first_step_data is not None:
            _native_options.publish_newton_peaks(self, self._first_step_data)
            self._first_step_data = None
        self._did_step = True
        if self._tactile is not None:
            self._tactile.pending = True
        self._valid_contacts.fill_(True)
        self._checkpoint_contact_rows.zero_()
        for sensor in self._native_sensors:
            sensor.update(self._dt)
        # Only defer inside a declared interval. Update at the penultimate
        # tick too: even a first native read at the boundary then sees the
        # last substep's finite differences, not an interval average.
        defer = self._interval_remaining > 2
        if self._interval_remaining:
            self._interval_remaining -= 1
        if managed:
            for bind in self._rigids.values():
                # Passive slot variants have no per-tick consumers. Keep their
                # Lab caches lazy until a read/write, unless an eager consumer
                # is bound. Exposing native_assets disables managed stepping.
                bind.advance(defer or (bind.parked is not None and not bind.ir.actuators))
            for bind in self._deformables.values():
                bind.native.update(self._dt)
        else:
            for native in self._native_assets.values():
                native.update(self._dt)
        if not self.uses_newton:
            for slot in self._rigid_slots.values():
                slot.stale = True
            for key in self._slot_sources:
                bind = self._rigids.get(key)
                if bind is not None and bind.park_write is not None:
                    bind.write(*bind.park_write)
        self._cache = None
        if self._cameras:
            self._cameras.invalidate()
        if schedule is not None:
            self._finish_target_tick(schedule)
        return self._dt

    def reset_render_history(self):
        """Invalidate cached camera outputs and clear OVRTX temporal history.

        In async mode Lab also drains pending captures and resets the OVRTX
        cameras' timestamps and frame counters before the next capture.
        """
        if self._cameras and "ovrtx" in self._cameras.passes:
            self._cameras.reset()
            # Before the first capture there's no history. Resetting OVRTX
            # here drops pending cloned visuals in multi-env products.
            draw = self._cameras.passes["ovrtx"]
            if draw._has_capture:
                draw.ovrtx_renderer.reset()

    def sync(self, state, mask=None):
        if "physics" not in self.roles:
            rows = self._rows(mask)
            self._mirror.sync(state, rows)

    def _mount_pose(self, entity, link, rows):
        return self._mirror.mount_pose(entity, link, rows)

    def apply_reset_sample(self, sample, mask=None):
        apply_sampled_overrides(self, sample, mask)

    def _update_splats(self, sample, rows):
        for key, native in self._splats.items():
            if key in sample.values:
                self._splat_poses[key][rows] = self._array(sample.values[key]["pose"])
                pose = self._splat_poses[key][rows]
                packed = torch.cat((pose[:, :3] + self._origins[rows], xyzw(pose[:, 3:])), dim=1)
                native.write_root_link_pose_to_sim_index(root_pose=packed.contiguous(), env_ids=rows)

    def update_scene(self, sample, mask=None):
        if self._cameras:
            # Split reset packets also carry runtime camera edits. Only a
            # reload unambiguously marks a split reporting boundary.
            if sample.phase == "reload" and len(sample.env_ids) == self.batch_size:
                self._cameras.flush_cells()
            if self._mirror.stains:
                changed = False
                for name in self._mirror.stains.keys() & sample.values.keys():
                    changed |= self._mirror.stains[name].write(sample)
                if changed:
                    # Reprojecting a translucent decal leaves a ghost even after
                    # all its triangles are gone. Reset once per edited packet.
                    self.reset_render_history()
                if not sample.values.keys() - self._mirror.stains.keys():
                    return
            rows = self._rows(mask)
            self._update_splats(sample, rows)
            self._cameras.update(sample, rows)

    def update_render_lighting(self, sample):
        if self._cameras:
            self._cameras.update_lighting(sample)

    def render(self, requests, mask=None):
        return self._cameras.render(requests, self._rows(mask)) if requests else {}

    def physics_adapter_decisions(self):
        decisions = physics_decisions(self)
        if not self.uses_newton:
            return decisions
        from ._pid import RULES

        pid = [RULES.decide('physics.isaaclab-newton.pid.native', f'entity/{key}/actuator/{d.name}',
                           subject=d.name, consumer='isaaclab-newton:physics', role='physics',
                           detail=f'{d.pid!r}; control range {d.ctrl_range!r}; gear {d.gear}')
               for key, entry in self._entries.items() for d in entry.ir.actuators if d.kind == 'pid']
        return (*decisions, *pid)

    def render_adapter_decisions(self, sample, variants):
        return render_decisions(self, super().render_adapter_decisions(sample, variants), variants, sample)

    def output_metadata(self, camera, output, renderer):
        data = cuda_metadata(renderer, torch.device(self.device))
        if renderer == "ovrtx":
            data["render_device"] = "nvidia:rtx"
            data["latency_frames"] = int(self._cameras.ovrtx_async)
            if proofs := getattr(self, "_native_visual_proofs", None):
                data["render_asset_realizations"] = dict(proofs)
        if output == "seg_visual" and self._cameras and self._cameras.usd_labels.merges:
            data["merged_visual_ids"] = dict(self._cameras.usd_labels.merges)
        if output == "normals":
            data.update(frame="camera", invalid="nan")
        return data


class _NewtonRamps:
    """Device state spanning control intervals, outside Lab's physics graph."""

    def __init__(self, cache, binding):
        self.remaining = 0
        self.bounds = binding.static_position_bounds(cache)
        self.start = cache.clone()
        self.target = cache.clone()
        self.step = torch.ones_like(cache, dtype=torch.long)
        self.length = torch.ones_like(self.step)

    def reset(self, cache, index):
        self.start[index] = self.target[index] = cache[index]
        self.step[index] = self.length[index]

    def release(self, cache, columns, values, switch, tick, ticks):
        # Only the scheduled release touches host data. Preempt at the
        # current effective value, not at the previous command endpoint.
        rows, local = np.nonzero(switch == tick)
        index = (torch.as_tensor(rows, device=cache.device),
                 torch.as_tensor(np.asarray(columns)[local], device=cache.device))
        self.start[index] = cache[index]
        self.target[index] = torch.as_tensor(values[rows, local], device=cache.device)
        self.step[index] = 0
        self.length[index] = ticks
        # Conservative host bound: an earlier release in a different row
        # may have a longer period. No CUDA mask readback, even after reset.
        self.remaining = max(self.remaining, ticks)

    def advance(self, world, entity, cache):
        if not self.remaining:
            return
        self.remaining -= 1
        active = self.step < self.length
        self.step.add_(active)
        value = self.start + (self.target - self.start) * (self.step / self.length)
        value = torch.where(self.step == self.length, self.target, value)
        cache.copy_(torch.where(active, value, cache))
        # Explicit drives read the cache; native servos use the same persistent
        # command buffers as a direct write. Both run before the captured solve.
        world._rigids[entity].update_position_ramp(cache, self.bounds)
        world._cache = None


class NewtonWorld(IsaacWorld):
    uses_newton = True
    physics_options_group = "solver"

    def bind_tactile_reader(self, entity, link, pose, size, shape, depth):
        from ._tactile import NewtonTactile

        if self._tactile is None:
            self._tactile = NewtonTactile(self, entity)
        return self._tactile.bind(entity, link, pose, size, shape, depth)

    def _position_target_cache(self, entity):
        return self._rigids[entity].targets[f.ACTUATOR_TARGET_POS]

    def _make_position_ramp(self, entity, cache):
        return _NewtonRamps(cache, self._rigids[entity])

    def _finish_build(self, *, full=True):
        if full and "physics" in self.roles and not self.hosted_physics:
            from ._native_checkpoint import NewtonCheckpoint

            try:
                self._native_checkpoint = NewtonCheckpoint(self)
            except (AttributeError, ValueError) as error:
                self._native_checkpoint_refusal = f"unsupported public Newton checkpoint layout: {error}"
        return super()._finish_build(full=full)

    def mujoco_sidecar(self):
        if not self._compiled or self.native is None or "physics" not in self.roles:
            return super().mujoco_sidecar()
        if self.scene.deformables:
            from unienv_sim.errors import unsupported
            from unienv_sim.world.build_report import WORLD_RULES

            raise unsupported(WORLD_RULES, "world.mujoco_sidecar", "physics/mujoco_sidecar",
                              "Newton deformables, VBD, proxy cloth and flex are not in the rigid MuJoCo model",
                              consumer=self.backend_name, role="physics")
        if self._sidecar is None:
            from .mujoco_sidecar import MujocoSidecar

            self._sidecar = MujocoSidecar(self)
        return self._sidecar

    def _checkpoint(self):
        self._require_native_state(self._native_checkpoint_refusal)
        return self._native_checkpoint

    @property
    def native_state_space(self):
        checkpoint = self._checkpoint()
        return checkpoint.space(checkpoint.layout())

    def native_state(self, mask=None):
        return self._checkpoint().capture(self._rows(mask))

    def write_native_state(self, native, mask=None):
        self._checkpoint().restore(native, self._rows(mask), mask)
        if self._pair_reader is not None:
            self._pair_reader.invalidate(self._rows(mask))

    spec = NEWTON


class OvPhysxWorld(IsaacWorld):
    uses_ovphysx = True
    physics_options_group = "ovphysx"
    spec = OVPHYSX
