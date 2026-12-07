"""CUDA-resident MuJoCo Warp physics and fused/split rendering."""

import math
import time

import mujoco_warp as mjw
import numpy as np
import torch
import warp as wp
from unienv_interface.backends.pytorch import PyTorchComputeBackend
from unienv_interface.space import BinarySpace, BoxSpace, DictSpace
from unienv_interface.space.space_utils.metadata_utils import metadata
from unienv_sim_mujoco import _native_options
from unienv_sim_mujoco._checkpoint import Checkpoint
from unienv_sim_mujoco._flex import attach_flexes, configure_flex_integrator
from unienv_sim_mujoco._scene import attach_entities
from unienv_sim_mujoco._scale import validate_scene_scales
from unienv_sim_mujoco.model import mj
from unienv_sim.state import fields as f
from unienv_sim.state.kinematics import _rotate, body_poses_from_joints
from unienv_sim.state.layout import joint_slices, split_slot_assets
from unienv_sim.state.spaces import deformable_state_space, entity_state_space
from unienv_sim.world import EntityIndex, Renderer, SimWorld

from . import kernels
from .device import Cuda
from .render import RayRenderer, _BATCH_LIGHTS
from .spec import BACKEND

TARGET = {"position": f.ACTUATOR_TARGET_POS, "velocity": f.ACTUATOR_TARGET_VEL, "effort": f.ACTUATOR_EFFORT}
# Data fields that feed the next solve, not its recomputable work buffers.
_INTEGRATION = ("time", "qpos", "qvel", "act", "history", "plastic", "qacc_warmstart", "ctrl",
                "qfrc_applied", "xfrc_applied", "eq_active", "mocap_pos", "mocap_quat", "userdata")
_CAPACITY = {"nconmax", "nccdmax", "njmax", "njmax_nnz"}


class MjWarpWorld(Cuda, RayRenderer, SimWorld, Renderer):
    capabilities = BACKEND.physics.capabilities
    render_capabilities = BACKEND.render.capabilities

    def __init__(self, scene=None, *, num_envs, device=None, seed=None, options=None):
        if scene is not None:
            validate_scene_scales(scene, "mjwarp")
        self._render_only = scene is None
        self._spec = self._model = self._data = None
        self._graphs = {}
        self._contexts = {}
        if self._render_only:
            Renderer.__init__(self, num_envs=num_envs, device=device)
        else:
            SimWorld.__init__(self, scene, num_envs=num_envs, device=device, seed=seed, options=options)
            unknown = self.options.keys() - {"option", "timestep", "substeps", "iterations", "integrator", "cone", "impratio",
                                             "defer_step_graph"} - _CAPACITY
            if unknown:
                raise ValueError(f"mjwarp: unknown physics options {sorted(unknown)}")
            self._defer_step_graph = self.options.get("defer_step_graph", False)
            if type(self._defer_step_graph) is not bool:
                raise ValueError("mjwarp: defer_step_graph must be a boolean")
            self.world_subtimestep = float(self.options.get("timestep", scene.control_dt / max(1, round(scene.control_dt / .002))))
            self._substeps = self.options.get("substeps", 1)
            for key in {"substeps", "iterations"} | _CAPACITY:
                val = self.options.get(key, 1)
                if type(val) is not int or val < (0 if key in {"nconmax", "nccdmax"} else 1):
                    raise ValueError(f"mjwarp: invalid integer {key}={val!r}")
            if not math.isfinite(self.world_subtimestep) or self.world_subtimestep <= 0:
                raise ValueError("mjwarp: timestep must be positive and finite")
            self.world_timestep = self.world_subtimestep * self._substeps
        self.backend = PyTorchComputeBackend
        self._init_cuda(device)
        self._all_rows = torch.arange(num_envs, device=self.device)

    def _dispose(self):
        if self._data is not None or self._contexts:
            torch.cuda.synchronize(self.device)
        self._contexts.clear()
        self._graphs.clear()
        self._cached = None
        self._model = self._data = self._host = None
        self._view = {}
        self._choices = {}
        self._poses = self._wp_poses = self._contact = self._wp_contact = self._wp_reset = None
        self._parked = ()
        self._reset_mask = None
        self._parts = self._ordinary = self._slots = self._split_owner = {}
        self._visuals = []
        self._dispose_render()

    def build(self, scene, sample, physics_assets, visual_assets, roles):
        self._dispose()
        self.scene, self.roles = scene, roles
        self._spec = mj.MjSpec()
        self._spec.option.disableflags |= int(mj.mjtDisableBit.mjDSBL_FILTERPARENT)
        self._spec.compiler.alignfree = False
        self._spec.compiler.fusestatic = False
        self._spec.copy_during_attach = True
        if self._render_only:
            self.split_slots = split_slot_assets(scene, physics_assets)
        else:
            opt = self._spec.option
            opt.timestep, opt.gravity = self.world_subtimestep, scene.physics.gravity
            opt.iterations = self.options.get("iterations", opt.iterations)
            opt.impratio = self.options.get("impratio", opt.impratio)
            if not math.isfinite(opt.impratio) or opt.impratio <= 0:
                raise ValueError("mjwarp: impratio must be positive and finite")
            for name, enum, prefix, default in (("cone", mj.mjtCone, "mjCONE_", "pyramidal"),
                    ("integrator", mj.mjtIntegrator, "mjINT_", "implicitfast")):
                value = str(self.options.get(name, default)).upper()
                try:
                    setattr(opt, name, enum.__members__[prefix + value])
                except KeyError as exc:
                    raise ValueError(f"mjwarp: unknown {name} {value!r}") from exc
            _native_options.apply(mj, self._spec.option, self.options.get("option", {}), "mjwarp")
        self._parts, self._ordinary, self._slots, self._split_owner, self._visuals, self._static_backdrop = attach_entities(
            self._spec, scene, sample, physics_assets, visual_assets, roles, render_only=self._render_only,
            split_slots=self.split_slots, slot_modes={} if self._render_only else self.slot_modes, backend="mjwarp",
            backdrop_geometry=getattr(self, "_backdrop_geometry", None))
        self._flexes = attach_flexes(self._spec, scene, physics_assets, self._ordinary, sample, "mjwarp", self._render_only)
        if self._flexes and not self._render_only:
            _native_options.configure_flex(self._spec, self._flexes, self.options.get("option", {}), self.options, configure_flex_integrator)
        self._built_asset_scales = {key: part.scale for key, part in self._parts.items() if part.scale != 1.}
        self._built_asset_irs = {key: self._parts[key].ir for key in self._built_asset_scales}
        if "render" in roles:
            self._build_render(sample)
        if self._render_only:
            self.compile()

    @property
    def native(self):
        if self._model is None:
            return self._spec
        # A retained native handle can modify device arrays without notifying us.
        self._render_native_exposed = True
        return self._model, self._data

    @property
    def index(self):
        return self._index

    @property
    def state_space(self):
        return self._with_controller_space(self._space)

    def _entity_parts(self, name):
        if name in self._parts:
            return (self._parts[name],)
        if name in self._slots:
            return self._slots[name]
        slot, i = self._split_owner[name]
        return (self._slots[slot][i],)

    def _space_for(self, part):
        return entity_state_space(None if part is None else part.ir, self.batch_size, backend=self.backend,
                                  device=self.device, dtype=torch.float32, body_pose=part is not None)

    def _build_spaces(self):
        spaces, self._index = {}, {}
        for name, part in self._ordinary.items():
            spaces[name], self._index[name] = self._space_for(part), part.index
        for name, parts in self._slots.items():
            split = name in self.split_slots
            part = next(p for p in parts if p.present)
            space = spaces[name] = self._space_for(None if split else part)
            self._index[name] = EntityIndex((), (), (), ()) if split else part.index
            space[f.SLOT_CHOICE] = BoxSpace(self.backend, low=0, high=len(parts)-1, shape=(self.batch_size,),
                dtype=torch.int32, device=self.device,
                metadata=metadata("slot_choice", choices=[obj.name for obj in self._slots_by_name[name].choices]))
            for variant in parts:
                self._index[variant.key] = variant.index
                if split:
                    v = spaces[variant.entity] = self._space_for(variant)
                    v[f.ACTIVE] = BinarySpace(self.backend, (self.batch_size,), device=self.device, metadata=metadata("active"))
                    self._index[variant.entity] = variant.index
            if not split and f.JOINT_POS in space.keys() and len(parts) > 1:
                bounds = [self._space_for(p)[f.JOINT_POS] for p in parts]
                old = space[f.JOINT_POS]
                space[f.JOINT_POS] = BoxSpace(self.backend, low=torch.stack([b.low for b in bounds]).amin(0),
                    high=torch.stack([b.high for b in bounds]).amax(0), shape=old.shape, dtype=old.dtype,
                    device=self.device, metadata=old.metadata)
        for name, flex in self._flexes.items():
            spaces[name] = deformable_state_space(flex.spec, flex.rest, self.batch_size, backend=self.backend,
                                                  device=self.device, dtype=torch.float32)
        self._space = DictSpace(self.backend, spaces, device=self.device)

    def _indexer(self, a):
        if len(a) and np.all(np.diff(a) == 1):
            return slice(int(a[0]), int(a[-1]) + 1)
        return self._tensor(a, torch.long)

    def _bind_part(self, part):
        if part.present:
            part.bind(self._host)
        else:
            j, b = tuple(j.name for j in part.ir.movable_joints), tuple(l.name for l in part.ir.links)
            part.index = EntityIndex(j, b, (-1,) * len(j), (-1,) * len(b))
        part.qidx, part.vidx = self._indexer(part.q), self._indexer(part.v)
        bids = np.asarray(part.index.native_body_ids, dtype=np.intp)
        part.bidx = self._indexer(np.maximum(bids, 0))
        part.virtual = bool(np.any(bids < 0))
        part.real_bodies = self._tensor(bids >= 0)
        part.active = (self._choices[part.slot] == part.choice if part.slot
                       else torch.ones(self.batch_size, device=self.device, dtype=torch.bool))
        base = self._space_for(part)
        part.values = {key: torch.zeros(base[key].shape, device=self.device, dtype=base[key].dtype)
                       for key in base.keys() if key in TARGET.values() or
                       (part.slot and key not in f.OPTIONAL_FIELDS)}
        part.drives = {}
        for kind in TARGET:
            ids = [i for i, a in enumerate(part.ir.actuators) if a.kind == kind and part.present]
            part.drives[kind] = (self._tensor(ids, torch.long),
                self._tensor([part.control[i][0] for i in ids], torch.long),
                self._tensor([part.control[i][1] for i in ids], torch.float32))
        if part.slot:
            part.values[f.ROOT_POSE][:, 3] = 1
            if f.JOINT_POS in part.values:
                for q, n, _, _ in joint_slices(part.ir).values():
                    if n in (4, 7):
                        part.values[f.JOINT_POS][:, q+n-4] = 1
        if part.slot and part.present and self.slot_modes[part.slot] == "park":
            m = self._host
            if np.isin(m.pair_geom1, part.gids).any() or np.isin(m.pair_geom2, part.gids).any():
                raise ValueError(f"mjwarp: explicit contact pairs are unsupported for park-mode slot {part.slot!r}")
            if np.any(m.geom_type[part.gids] == mj.mjtGeom.mjGEOM_PLANE):
                raise ValueError(f"mjwarp: infinite planes cannot be parked ({part.key!r})")
            part.parking = self._park_pose(part.slot, part.choice, 1)
            q = np.r_[np.arange(part.qroot, part.qroot+7) if not part.fixed else np.empty(0, np.intp), part.q]
            v = np.r_[np.arange(part.vroot, part.vroot+6) if not part.fixed else np.empty(0, np.intp), part.v]
            part.park_q = wp.zeros((self.batch_size, len(q)), dtype=float)
            part.park_args = (wp.from_torch(part.active), wp.array(q, dtype=int), wp.array(v, dtype=int), part.park_q)
            part.park_dim = max(len(q), len(v))

    def compile(self):
        from .components import BATCHED_PROPERTIES
        from unienv_sim_mujoco._overrides import bind_native_overrides, prepare_native_drives

        if not self._render_only:
            prepare_native_drives(self)
        self._host = self._spec.compile()
        if "render" in self.roles:
            self._prepare_render_model()
            if self._cameras and not np.any(self._host.geom_group == 0):
                # MJWarp 4.0.1 cannot build a scene BVH with zero primitives.
                # An alpha-zero, noncolliding sentinel is ignored by all camera outputs.
                self._spec.worldbody.add_geom(name="__ray_empty", type=mj.mjtGeom.mjGEOM_SPHERE,
                    size=(.001, 0, 0), contype=0, conaffinity=0, rgba=(0, 0, 0, 0))
                self._host = self._spec.compile()
                self._prepare_render_model()
        m = self._host
        # Reject topologies for which not even spatial parking can isolate inactive objects.
        if not self._render_only and "park" in self.slot_modes.values():
            self._validate_parking_planes()
        d = mj.MjData(m)
        mj.mj_forward(m, d)
        for flex in self._flexes.values():
            flex.bind(m)
            flex.q_flat = self._indexer(flex.q.ravel())
            flex.v_flat = self._indexer(flex.v.ravel())
            flex.origin_gpu = self._tensor(flex.origin, torch.float32)
        fields = set() if self._render_only else set(BATCHED_PROPERTIES) | bind_native_overrides(self, m)
        if any(flex.equalities for flex in self._flexes.values()):
            fields.add("eq_data")
        self._checkpoint_fields = sorted(fields)
        self._checkpoint = Checkpoint("mjwarp")
        if "render" in self.roles:
            fields.update(("geom_rgba", *_BATCH_LIGHTS))
            if self._slots:
                fields.add("mat_rgba")
        with self._cuda():
            self._model = mjw.put_model(m, batch_sizes=dict.fromkeys(fields, self.batch_size))
            if not self._render_only:
                _native_options.observe(self, mj, m.opt, "mjwarp", self._model.opt)
            self._data = mjw.put_data(m, d, nworld=self.batch_size,
                                      **{key: self.options[key] for key in _CAPACITY & self.options.keys()}
                                      if not self._render_only else {})
            if "render" in self.roles:
                self._bind_render()
            if self._render_only:
                return
            self._choices = {name: self._tensor(v["choice"], torch.int32)
                             for name, v in self.sampled_scene().values.items() if name in self._slots}
            for part in self._parts.values():
                self._bind_part(part)
            self._build_spaces()
            self._wp_poses = wp.empty((self.batch_size, m.nbody, 7), dtype=float)
            self._poses = wp.to_torch(self._wp_poses)
            self._wp_contact = wp.full((self.batch_size, m.nbody), wp.vec3(float("nan")), dtype=wp.vec3)
            self._contact = wp.to_torch(self._wp_contact)
            self._wp_reset = wp.zeros(self.batch_size, dtype=bool)
            self._reset_mask = wp.to_torch(self._wp_reset)
            self._parked = tuple(p for p in self._parts.values() if hasattr(p, "park_args") and p.park_dim)
            self._apply_scene_properties(self.sampled_scene(), None)
            self._prepare_sensor_frames()
            start = time.perf_counter()
            if not self._defer_step_graph:
                self._graphs["step"] = self._capture(self._step_graph)
            self._graphs["pose"] = self._capture(self._refresh_poses)
            self._graphs["reset"] = self._capture(lambda: mjw.reset_data(self._model, self._data, self._wp_reset))
            self.graph_capture_seconds = time.perf_counter() - start
            self._launch(self._graphs["pose"])

    def _validate_parking_planes(self):
        # Collision masks are unbatched upstream. Ensure world planes face the parking region.
        d = mj.MjData(self._host)
        mj.mj_kinematics(self._host, d)
        for gid in np.flatnonzero(self._host.geom_type == mj.mjtGeom.mjGEOM_PLANE):
            bid = self._host.geom_bodyid[gid]
            if (self._host.geom_contype[gid] or self._host.geom_conaffinity[gid]) and (
                self._host.body_rootid[bid] and self._host.body_dofnum[self._host.body_rootid[bid]]
                or not np.allclose(d.geom_xmat[gid].reshape(3, 3)[:, 2], [0, 0, 1], atol=1e-6)
            ):
                raise ValueError("mjwarp: park-mode slots require contact planes with fixed +Z normals")

    def tensor(self, name):
        """Zero-copy Torch view of a native Data array, for native extensions."""
        if name == "qpos" and self._flexes:
            # Flex render vertices are recovered from qpos. Mutations via a
            # retained native view do not go through canonical invalidation.
            self._render_native_exposed = True
        return self._data_view(name)

    def _data_view(self, name):
        if name not in self._view:
            self._view[name] = wp.to_torch(getattr(self._data, name))
        return self._view[name]

    def _refresh_poses(self):
        m, d = self._model, self._data
        mjw.kinematics(m, d)
        wp.launch(kernels.gather_poses, (self.batch_size, m.nbody), [d.xpos, d.xquat, self._wp_poses])

    def _prepare_sensor_frames(self):
        from unienv_sim_mujoco.sensors import host_model

        nodes = [row for row in self._sensor_choices.values()
                 if row["computed"] == "derived" and row["kind"] in {"ForceTorque", "Tactile"}]
        mounts = dict.fromkeys(tuple(row["config"]["mount"]) for row in nodes)
        self._sensor_frame_ids = {mount: i for i, mount in enumerate(mounts)}
        self._sensor_rne = any(row["kind"] == "ForceTorque" for row in nodes)
        if mounts:
            bids = [self._ordinary[entity].body_id(host_model(self), link) for entity, link in mounts]
            self._wp_sensor_bids = wp.array(bids, dtype=wp.int32)
            self._wp_sensor_frames = wp.full((self.batch_size, len(bids), 7), float("nan"), dtype=wp.float32)
            self._sensor_frames = wp.to_torch(self._wp_sensor_frames)

    def _step_graph(self):
        m, d = self._model, self._data
        for _ in range(self._substeps):
            mjw.step(m, d)
            for p in self._parked:
                wp.launch(kernels.park, (self.batch_size, p.park_dim),
                          [*p.park_args, d.qpos, d.qvel, d.qacc_warmstart])
        # Contacts and reaction wrenches belong to the *last solved* pose,
        # not the subsequently integrated pose used for state and rendering.
        if self._sensor_rne and not m.sensor_rne_postconstraint:
            mjw.rne_postconstraint(m, d)
        if self._sensor_frame_ids:
            wp.launch(kernels.gather_sensor_frames, (self.batch_size, len(self._sensor_frame_ids)),
                      [self._wp_sensor_bids, d.xpos, d.xquat, self._wp_sensor_frames])
        self._wp_contact.zero_()
        if d.naconmax and m.ngeom:
            c = d.contact
            wp.launch(kernels.contact_sum, d.naconmax, [m.opt.cone, c.frame, c.friction, c.dim, c.efc_address,
                c.worldid, c.adhesion, c.geom, d.efc.force, d.njmax, d.nacon, m.geom_bodyid, self._wp_contact])
        self._refresh_poses()

    def _sensor_motion(self, entity, link):
        from unienv_sim_mujoco.sensors import motion

        return motion(self, entity, link)

    def _sensor_joint_effort(self, entity, names):
        from unienv_sim_mujoco.sensors import joint_effort

        return joint_effort(self, entity, names)

    def _sensor_wrench(self, entity, link):
        from unienv_sim_mujoco.sensors import wrench

        return wrench(self, entity, link)

    def _sensor_tactile(self, entity, link, pose, size, shape, depth):
        from .tactile import tactile

        return tactile(self, entity, link, pose, size, shape, depth)

    def step(self):
        if "step" not in self._graphs:
            # CUDA capture records launches without executing them. Launch the
            # recorded graph exactly once below, as with eager capture.
            start = time.perf_counter()
            self._graphs["step"] = self._capture(self._step_graph)
            self.graph_capture_seconds += time.perf_counter() - start
        self._launch(self._graphs["step"])
        self._invalidate_render_transforms()
        self._cached = None
        return self.world_timestep

    def reset_envs(self, mask=None):
        if mask is None:
            self._reset_mask.fill_(True)
            self._contact.fill_(torch.nan)
        else:
            self._reset_mask.copy_(self._mask(mask))
            self._contact[self._reset_mask] = torch.nan
        self._launch(self._graphs["reset"])
        self._invalidate_render_transforms()
        self._cached = None

    def _read(self, p, field, rows=slice(None)):
        if not p.present:
            return p.values[field][rows]
        if field == f.ROOT_POSE:
            value = self._poses[rows, p.root]
        elif field == f.ROOT_TWIST:
            if p.fixed:
                if p.slot:
                    return p.values[field][rows]
                return self._poses[rows, p.root, :6].new_zeros((self._poses[rows, p.root].shape[0], 6))
            v = self._data_view("qvel")[rows, p.vroot:p.vroot+6]
            value = torch.cat((v[:, :3], _rotate(self._poses[rows, p.root, 3:], v[:, 3:], self.backend)), dim=1)
        elif field in (f.JOINT_POS, f.JOINT_VEL):
            idx = p.qidx if field == f.JOINT_POS else p.vidx
            value = self._data_view("qpos" if field == f.JOINT_POS else "qvel")[rows]
            value = value[:, idx]
        else:
            return p.values[field][rows]
        return torch.where(p.active[rows, None], value, p.values[field][rows]) if p.slot else value

    def _body(self, p, rows=slice(None)):
        def fk():
            return body_poses_from_joints(p.ir, self._read(p, f.ROOT_POSE, rows),
                self._read(p, f.JOINT_POS, rows) if p.ir.movable_joints else None,
                backend=self.backend, device=self.device)

        if not p.present:
            return fk()
        value = self._poses[rows][:, p.bidx]
        if p.slot or p.virtual:
            real = p.real_bodies[None, :, None]
            if p.slot:
                real = real & p.active[rows, None, None]
            value = torch.where(real, value, fk())
        return value

    def _read_entity(self, name, field, rows=slice(None)):
        parts = self._entity_parts(name)
        read = self._body if field == f.BODY_POSE else lambda p, r: self._read(p, field, r)
        if name not in self._slots:
            return read(parts[0], rows)
        active = [p for p in parts if p.present]
        out = read(active[0], rows)
        for part in active[1:]:
            flag = part.active[rows].reshape((-1,) + (1,) * (out.ndim-1))
            out = torch.where(flag, read(part, rows), out)
        return out

    def state(self, mask=None, *, include_native=False):
        if include_native:
            if self._host.opt.enableflags & mj.mjtEnableBit.mjENBL_SLEEP:
                raise ValueError("mjwarp: native checkpoints do not support sleeping")
            rows = self._rows(mask)
            packed = self.batch_size if mask is None else len(rows)

            def copy(tree):
                return {k: copy(v) if isinstance(v, dict) else v[rows].clone() for k, v in tree.items()}

            return self._checkpoint.pack(self.state(mask), copy(self._checkpoint_layout()), packed)
        if mask is None and self._cached is not None:
            return self._with_controller_state(self._cached)
        rows = self._rows(mask)
        out = {}
        for name in self._space.keys():
            if (flex := self._flexes.get(name)) is not None:
                out[name] = {f.VERTEX_POS: self._data_view("qpos")[:, flex.q_flat][rows].reshape(-1, *flex.origin.shape) + flex.origin_gpu,
                             f.VERTEX_VEL: self._data_view("qvel")[:, flex.v_flat][rows].reshape(-1, *flex.origin.shape)}
                continue
            out[name] = {k: (self._choices[name][rows] if k == f.SLOT_CHOICE else
                             self._entity_parts(name)[0].active[rows] if k == f.ACTIVE else
                             self._read_entity(name, k, rows)) for k in self._space[name].keys()}
        if mask is None:
            # Native reads are views; the public snapshot must survive later steps.
            out = {name: {key: value.clone() for key, value in ent.items()} for name, ent in out.items()}
            self._cached = out
        return self._with_controller_state(out, mask)

    def _put(self, target, rows, columns, value):
        if isinstance(rows, slice) or isinstance(columns, slice) or isinstance(columns, int):
            target[rows, columns] = value
        else:
            target[rows[:, None], columns] = value

    def _write_native(self, p, rows, values):
        pose = values.get(f.ROOT_POSE)
        twist = values.get(f.ROOT_TWIST)
        if p.fixed:
            if pose is not None:
                self._data_view("mocap_pos")[rows, p.mocap] = pose[:, :3]
                self._data_view("mocap_quat")[rows, p.mocap] = pose[:, 3:]
        else:
            if pose is not None or twist is not None:
                # Changing orientation alone preserves the world-frame angular velocity.
                previous = self._data_view("qpos")[rows, p.qroot:p.qroot+7]
                quat = previous[:, 3:] if pose is None else pose[:, 3:]
                if twist is None:
                    v = self._data_view("qvel")[rows, p.vroot:p.vroot+6]
                    twist = torch.cat((v[:, :3], _rotate(previous[:, 3:], v[:, 3:], self.backend)), dim=1)
                v = torch.cat((twist[:, :3], _rotate(torch.cat((quat[:, :1], -quat[:, 1:]), 1),
                                                     twist[:, 3:], self.backend)), dim=1)
                self._data_view("qvel")[rows, p.vroot:p.vroot+6] = v
                if pose is not None:
                    self._data_view("qpos")[rows, p.qroot:p.qroot+7] = pose
        for key, array, idx in ((f.JOINT_POS, "qpos", p.qidx), (f.JOINT_VEL, "qvel", p.vidx)):
            if key in values:
                self._put(self._data_view(array), rows, idx, values[key])
        if p.control:
            for kind, key in TARGET.items():
                if key in values:
                    idx, aid, scale = p.drives[kind]
                    self._put(self._data_view("ctrl"), rows, aid, values[key][:, idx] * scale)

    def _pack_slot(self, p, rows, parking_pose=None):
        if not p.present:
            return
        values = {k: v[rows] for k, v in p.values.items()}
        if hasattr(p, "park_args"):
            active = p.active[rows, None]
            values[f.ROOT_POSE] = torch.where(active, values[f.ROOT_POSE],
                                             p.parking if parking_pose is None else parking_pose)
            for k in (f.ROOT_TWIST, f.JOINT_VEL, *TARGET.values()):
                if k in values:
                    values[k] = torch.where(active, values[k], 0.)
            q = ([values[f.ROOT_POSE]] if not p.fixed else []) + ([values[f.JOINT_POS]] if f.JOINT_POS in values else [])
            if q:
                wp.to_torch(p.park_q)[rows] = torch.cat(q, dim=1)
        self._write_native(p, rows, values)
        self._set_visibility(p, rows)

    def _validate_write(self, fields, n):
        patches = {}
        for name, values in fields.items():
            patch = patches[name] = {}
            for key, value in values.items():
                leaf = self._space[name][key]
                arr = self._tensor(value)
                if arr.shape != (n, *leaf.shape[1:]):
                    raise ValueError(f"mjwarp: wrong shape for {name}.{key}: {tuple(arr.shape)}")
                if key in f.OPTIONAL_FIELDS:
                    continue
                if key == f.SLOT_CHOICE and (arr.is_floating_point() or arr.is_complex() or arr.dtype == torch.bool
                         or bool(((arr < 0) | (arr >= len(self._slots[name]))).any())):
                    raise ValueError(f"mjwarp: invalid choice for {name!r}")
                if key == f.ACTIVE and arr.dtype != torch.bool:
                    raise ValueError(f"mjwarp: {name}.active must be boolean")
                arr = arr.to(leaf.dtype).clone()
                ranges = [slice(3, 7)] if key == f.ROOT_POSE else []
                if key == f.JOINT_POS:
                    ranges.extend(slice(q+n-4, q+n) for q, n, _, _ in joint_slices(self.asset_ir(name)).values() if n in (4, 7))
                for coords in ranges:
                    arr[:, coords] = arr[:, coords] / torch.linalg.vector_norm(arr[:, coords], dim=1, keepdim=True)
                patch[key] = arr
        checks = [torch.isfinite(a).all() for d in patches.values() for a in d.values()]
        if checks and not bool(torch.stack(checks).all()):
            raise ValueError("mjwarp: nonfinite state or invalid quaternion")
        return patches

    def _checkpoint_layout(self):
        return {
            "integration": {k: self._data_view(k) for k in _INTEGRATION},
            "parameters": {k: wp.to_torch(getattr(self._model, k)) for k in self._checkpoint_fields},
            "choices": self._choices,
            "active": {p.key: p.active for parts in self._slots.values() for p in parts},
            "parking": {p.key: wp.to_torch(p.park_q) for p in self._parked},
            "values": {p.key: p.values for p in self._parts.values()},
        }

    def _restore_checkpoint(self, fields, mask):
        rows = self._rows(mask)
        n = self.batch_size if mask is None else len(rows)
        layout = self._checkpoint_layout()
        payload = self._checkpoint.validate(fields, n, layout, self._tensor)
        _, commit = self._stage_controller_write({k: v for k, v in fields.items() if k != f.NATIVE}, mask)
        if not n:
            return

        def restore(target, source):
            for k, v in source.items():
                if isinstance(v, dict):
                    restore(target[k], v)
                else:
                    target[k][rows] = v

        restore(layout, payload)
        for parts in self._slots.values():
            for part in parts:
                self._set_visibility(part, rows)
        self._contact[rows] = torch.nan
        self._launch(self._graphs["pose"])
        self._invalidate_render_transforms()
        self._cached = None
        commit()

    def write_state(self, fields, mask=None):
        if f.NATIVE in fields:
            self._restore_checkpoint(fields, mask)
            return
        rows = self._rows(mask)
        n = self.batch_size if mask is None else len(rows)
        fields, commit = self._stage_controller_write(fields, mask)
        patches = self._validate_write(fields, n)
        if not n or not any(patches.values()):
            commit()
            return
        checks, updates = [], []
        for name, p in self._ordinary.items():
            patch = patches.get(name, {})
            if p.fixed and f.ROOT_TWIST in patch:
                checks.append((patch[f.ROOT_TWIST] == 0).all())
        for name, parts in self._slots.items():
            alias = patches.get(name, {})
            split = name in self.split_slots
            if not alias and not (split and any(p.entity in patches for p in parts)):
                continue
            previous = self._choices[name][rows]
            chosen = alias.get(f.SLOT_CHOICE)
            if chosen is None:
                chosen = previous.clone()
                if split:
                    for p in parts:
                        flag = patches.get(p.entity, {}).get(f.ACTIVE)
                        if flag is not None:
                            chosen = torch.where(flag, p.choice, chosen)
            if self.slot_modes[name] == "reload":
                checks.append((chosen == previous).all())
            saved = {k: self._read_entity(name, k, rows) for k in self._space[name].keys()
                     if not split and k not in (f.SLOT_CHOICE, f.BODY_POSE)}
            values = []
            for p in parts:
                selected = chosen == p.choice
                patch = patches.get(p.entity, {}) if split else {}
                if f.ACTIVE in patch:
                    checks.append((patch[f.ACTIVE] == selected).all())
                merged = {}
                for k in p.values:
                    value = patch.get(k, self._read(p, k, rows))
                    if k in alias or k in saved:
                        same = (selected & (previous == chosen))[:, None]
                        transfer = alias.get(k, saved.get(k))
                        if k == f.ROOT_TWIST and p.fixed:
                            if k in alias:
                                checks.append((torch.where(selected[:, None], transfer, 0.) == 0).all())
                            transfer = torch.zeros_like(transfer)
                        value = torch.where(selected[:, None] if k in alias else (selected[:, None] & ~same), transfer, value)
                    if k == f.ROOT_TWIST and p.fixed:
                        checks.append((value == 0).all())
                    merged[k] = value
                values.append((p, selected, merged))
            updates.append((name, chosen, values))
        if checks and not bool(torch.stack(checks).all()):
            raise ValueError("mjwarp: invalid slot activity/choice (reload slots are immutable) or nonzero fixed-root twist")
        for name, p in self._ordinary.items():
            patch = patches.get(name, {})
            if patch:
                for k in p.values.keys() & patch.keys():
                    p.values[k][rows] = patch[k]
                self._write_native(p, rows, patch)
        for name, chosen, values in updates:
            self._choices[name][rows] = chosen
            for p, selected, merged in values:
                p.active[rows] = selected
                for k, value in merged.items():
                    p.values[k][rows] = value
                self._pack_slot(p, rows)
        for name, flex in self._flexes.items():
            patch = patches.get(name, {})
            if f.VERTEX_POS in patch:
                self._put(self._data_view("qpos"), rows, flex.q_flat, (patch[f.VERTEX_POS] - flex.origin_gpu).reshape(n, -1))
            if f.VERTEX_VEL in patch:
                self._put(self._data_view("qvel"), rows, flex.v_flat, patch[f.VERTEX_VEL].reshape(n, -1))
        self._data_view("qacc_warmstart")[rows] = 0
        self._contact[rows] = torch.nan
        self._launch(self._graphs["pose"])
        self._invalidate_render_transforms()
        self._cached = None
        commit()

    def bind_deformable_attachments(self, mask=None):
        rows = self._rows(mask)
        state = self.state(mask)
        with self._cuda():
            eq_data = wp.to_torch(self._model.eq_data)
            for name, flex in self._flexes.items():
                for vertex, entity, link, eq in flex.equalities:
                    part = self._ordinary[entity]
                    pose = state[entity][f.BODY_POSE][:, part.index.body_names.index(link)]
                    q = torch.cat((pose[:, 3:4], -pose[:, 4:]), dim=-1)
                    eq_data[rows, eq, 3:6] = _rotate(q, state[name][f.VERTEX_POS][:, vertex] - pose[:, :3], self.backend)

    def _park_pose(self, slot, choice, nrows):
        # The conventional ground plane faces +Z; park above it.
        i = tuple(self.slot_modes).index(slot)
        return self._tensor([1e6*(choice+1), 1e6*(i+1), 1e6, 1, 0, 0, 0], torch.float32).expand(nrows, 7)

    def park_slot_choice(self, slot, choice, pose, mask):
        p = self._slots[slot][choice]
        rows = self._rows(mask)
        n = self.batch_size if mask is None else len(rows)
        if not n:
            return
        if self.slot_modes[slot] != "park" or bool(p.active[rows].any()):
            raise ValueError("mjwarp: only inactive park-mode slot choices can be parked")
        pose = self._tensor(pose, torch.float32)
        if pose.shape != (n, 7):
            raise ValueError("mjwarp: parking pose must match the selected environments")
        self._pack_slot(p, rows, parking_pose=pose)
        self._launch(self._graphs["pose"])
        self._invalidate_render_transforms()
        self._cached = None

    def set_actuator_targets(self, entity, kind, values, actuator_ids=None, mask=None):
        if kind not in TARGET:
            raise ValueError(f"mjwarp: unknown actuator kind {kind!r}")
        ir = self.asset_ir(entity)
        targets = [i for i, a in enumerate(ir.actuators) if a.kind == kind] if actuator_ids is None else list(actuator_ids)
        if (any(not isinstance(i, (int, np.integer)) or not 0 <= i < len(ir.actuators) or ir.actuators[i].kind != kind
                for i in targets) or len(set(targets)) != len(targets)):
            raise ValueError(f"mjwarp: invalid {kind} actuator IDs for {entity!r}")
        rows = self._rows(mask)
        n = self.batch_size if mask is None else len(rows)
        value = self._tensor(values, torch.float32)
        if value.shape != (n, len(targets)) or not bool(torch.isfinite(value).all()):
            raise ValueError("mjwarp: targets must be finite and match selected environment / actuator counts")
        if not targets or not n:
            return
        idx = self._tensor(targets, torch.long)
        for p in self._entity_parts(entity):
            subset, val = rows, value
            if entity in self._slots:
                hit = p.active[rows]
                subset = self._all_rows[hit] if mask is None else rows[hit]
                val = value[hit]
            self._put(p.values[TARGET[kind]], subset, idx, val)
            if p.present:
                aid = self._tensor([p.control[i][0] for i in targets], torch.long)
                scale = self._tensor([p.control[i][1] for i in targets], torch.float32)
                if p.slot:
                    val = torch.where(p.active[subset, None], val, 0.)
                self._put(self._data_view("ctrl"), subset, aid, val * scale)
        self._cached = None

    def reload_envs(self, sample, mask):
        # The masked sampler retains reload-mode slot choices and compiled scales.
        # Reset selected solver state, then apply newly sampled row-local values.
        self.reset_envs(mask)
        self.apply_reset_sample(sample, mask)

    def apply_reset_sample(self, sample, mask=None):
        self._apply_scene_properties(sample, mask)
        if "render" in self.roles:
            self.update_scene(sample, mask)

    def _apply_scene_properties(self, sample, mask):
        from .components import apply_native_overrides, apply_scene_properties
        apply_scene_properties(self, sample, mask)
        apply_native_overrides(self, sample, mask)

    def close(self):
        if not self._render_only:
            SimWorld.close(self)
        self._dispose()
        self._spec = None
