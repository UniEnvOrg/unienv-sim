"""CUDA-resident MuJoCo Warp physics and fused/split rendering."""
from __future__ import annotations

import logging
import time
import warnings
from collections.abc import Sequence
from functools import cache

from ._upstream import mjw  # isort: skip  (check the pair before loading the shared model code)
# isort: split
import numpy as np
import torch
import warp as wp
from unienv_interface.backends.pytorch import PyTorchComputeBackend
from unienv_interface.space import DictSpace
from unienv_sim.assets.asset import Assets
from unienv_sim.errors import NativeStateMismatch, UnienvSimError
from unienv_sim.scene.sample import SceneSample
from unienv_sim.scene.spec import SceneSpec
from unienv_sim.state import fields as f
from unienv_sim.state.arrays import host_array
from unienv_sim.state.fields import StateDict
from unienv_sim.state.kinematics import body_poses_from_joints, rotate
from unienv_sim.state.layout import (
    quaternion_slices,
    resolve_actuator_ids,
    split_slot_assets,
)
from unienv_sim.state.slots import (
    assign_active_choices,
    set_empty_slot_pose,
    slot_choice_out_of_range,
)
from unienv_sim.state.spaces import deformable_state_space, entity_state_space
from unienv_sim.world import Renderer, SimWorld
from unienv_sim.world._mjwarp_capacity import collider_bodies, contact_floor
from unienv_sim.world._runtime_writes import batched_body_properties, dynamic_body_properties, runtime_body_properties_option
from unienv_sim.world.sim_world import ActuatorTargetKind, Role
from unienv_sim_mujoco.assembly import attach_entities
from unienv_sim_mujoco.components import apply_fixed_properties
from unienv_sim_mujoco.bindings import (
    build_state_spaces,
)
from unienv_sim_mujoco.checkpoint import Checkpoint
from unienv_sim_mujoco.contacts import (
    PARKED_PAIR_MARGIN,
    check_warp_state,
    direct_restitution_mask,
    parked_pair_groups,
    uses_pyramidal_newton,
    warn_warp_contact_conditioning,
)
from unienv_sim_mujoco.flex import attach_flexes, configure_flex
from unienv_sim_mujoco.model import mj
from unienv_sim_mujoco.options import (
    apply_physics_options,
    new_spec,
    observe,
    physics_options,
)
from unienv_sim_mujoco.overrides import (
    CONSTANT_FIELDS,
    bind_native_overrides,
    prepare_native_drives,
)
from unienv_sim_mujoco.scaling import validate_scene_scales
from unienv_sim_mujoco.world_hooks import FamilyWorldMixin

from . import kernels
from ._parts import WarpFlex, WarpPart
from . import _native_slots, _park
from ._pid import physics_speed
from ._schedule import ScheduledStep
from .components import (
    BATCHED_CONSTANTS,
    PROPERTY_FIELDS,
    BodyProperties,
    apply_native_overrides,
    apply_scene_properties,
)
from .device import Cuda
from .render import _BATCH_LIGHTS, RayRenderer
from .spec import BACKEND, PID_RULES, RESTITUTION_RULES, select_capabilities
from .tactile import tactile
from .tendons import validate_spatial_tendons

# Data fields that feed the next solve, not its recomputable work buffers.
_INTEGRATION = ("time", "qpos", "qvel", "act", "history", "plastic", "qacc_warmstart", "ctrl",
                "qfrc_applied", "xfrc_applied", "eq_active", "mocap_pos", "mocap_quat", "userdata")
_CAPACITY = {"nconmax", "nccdmax", "njmax", "njmax_nnz"}


@cache
def _log_nativeccd_opt_out():
    logging.getLogger(__name__).info(
        "mjwarp: explicit option.disableflags replaces the default. Include 'nativeccd' to keep "
        "the primitive box-box solver and avoid inverted contacts on thin objects."
    )


def _solver_capacity(model, data, options, warp_model=None, *, report=None, initial=None):
    """Budget ordinary rigid contacts formed after the initial host forward pass."""
    explicit = {key: options[key] for key in _CAPACITY & options.keys()}
    if explicit or model.nflex or model.nhfield or np.any(model.geom_type == mj.mjtGeom.mjGEOM_SDF):
        if report is not None:
            report["mode"] = "manual" if explicit else "native"
        return explicit

    ncon, nefc = initial or (data.ncon, data.nefc)
    collidable, bodies = collider_bodies(model)
    count = len(bodies)
    contacts = contact_floor(count)
    cmax = int(max(model.geom_condim[collidable].max(initial=1), model.pair_dim.max(initial=1)))
    elliptic = model.opt.cone == mj.mjtCone.mjCONE_ELLIPTIC
    rows_per_contact = cmax if elliptic else max(1, 2 * (cmax - 1))
    eq = mj.mjtEq
    widths = {eq.mjEQ_CONNECT: 3, eq.mjEQ_WELD: 6, eq.mjEQ_JOINT: 1, eq.mjEQ_TENDON: 1}
    fixed_rows = int(np.count_nonzero(model.jnt_limited) + np.count_nonzero(model.dof_frictionloss > 0)
                     + np.count_nonzero(model.tendon_limited) + np.count_nonzero(model.tendon_frictionloss > 0)
                     + sum(width * np.count_nonzero(model.eq_type == kind) for kind, width in widths.items()))
    njmax = max(contacts * rows_per_contact + fixed_rows, nefc)
    capacity = {"nconmax": max(contacts, ncon), "njmax": njmax}
    if warp_model is not None and warp_model.is_sparse:
        capacity["njmax_nnz"] = njmax * min(model.nv, int(warp_model.max_efc_J_rownnz))
    if report is not None:
        report.update(mode="automatic", count=count, contacts=contacts, cmax=cmax,
                      cone="elliptic" if elliptic else "pyramidal", rows_per_contact=rows_per_contact,
                      fixed_rows=fixed_rows, initial_ncon=ncon, initial_nefc=nefc)
    return capacity


class MjWarpWorld(FamilyWorldMixin, Cuda, RayRenderer, SimWorld, Renderer):
    backend = PyTorchComputeBackend
    family_name = "mjwarp"
    capabilities = BACKEND.physics.capabilities
    render_capabilities = BACKEND.render.capabilities

    def __init__(self, scene=None, *, num_envs, device=None, seed=None, options=None):
        if scene is not None:
            validate_scene_scales(scene, "mjwarp")
        self._render_only = scene is None
        self._spec = self._model = self._data = None
        self._graphs = {}
        self._target_metadata = {}
        self._scheduled_step = None
        self._contexts = {}
        self._debug_checks = False
        if self._render_only:
            Renderer.__init__(self, num_envs=num_envs, device=device)
        else:
            SimWorld.__init__(self, scene, num_envs=num_envs, device=device, seed=seed, options=options)
            self._debug_checks = self.options.get("debug_checks", False)
            if type(self._debug_checks) is not bool:
                raise ValueError("mjwarp: debug_checks must be a boolean")
            self._overflow = self.options.get("overflow", "native")
            if self._overflow not in ("native", "raise", "warn", "ignore"):
                raise ValueError("mjwarp: overflow must be 'native', 'raise', 'warn' or 'ignore'")
            self.capabilities = select_capabilities(BACKEND.physics.capabilities, self.options)
            self._defer_step_graph = self.options.get("defer_step_graph", False)
            if type(self._defer_step_graph) is not bool:
                raise ValueError("mjwarp: defer_step_graph must be a boolean")
            self.world_subtimestep, self._substeps, self._physics_options = physics_options(scene, self.options, BACKEND)
            self.world_timestep = self.world_subtimestep * self._substeps
        self._init_cuda(device)
        self._all_rows = torch.arange(num_envs, device=self.device)

    def _dispose(self):
        message = self._overflow_message()
        if self._data is not None or self._contexts:
            torch.cuda.synchronize(self.device)
        self._contexts.clear()
        self._graphs.clear()
        self._state_graphs = {}
        self._pair_reader = self._tactile = None
        self._checkpoint_sensors = {}
        self._target_metadata.clear()
        self._scheduled_step = None
        self._cached = None
        self._model = self._data = self._host = None
        self._sidecar = None
        self._view = {}
        self._choices = {}
        self._poses = self._wp_poses = self._contact = self._wp_contact = self._wp_reset = None
        self._rigid_slots = {}
        self._parked = ()
        self._variants = {}
        self._reset_mask = None
        self._parts = self._ordinary = self._slots = self._split_owner = {}
        self._visuals = []
        self._dispose_render()
        self._report_overflow(message)

    def build(self, scene: SceneSpec, sample: SceneSample, physics_assets: Assets,
              visual_assets: Assets, roles: frozenset[Role]) -> None:
        if "physics" in roles:
            physics_speed.validate_build(scene, physics_assets)
        self._dispose()
        self.scene = scene
        self._spec = new_spec()
        if self._render_only:
            self.split_slots = split_slot_assets(scene, physics_assets)
        else:
            # MJWarp 4.1 dispatches box-box to the generic convex solver unless
            # nativeccd is disabled. Like CPU MuJoCo, use the dedicated primitive.
            nativeccd = int(mj.mjtDisableBit.mjDSBL_NATIVECCD)
            self._spec.option.disableflags |= nativeccd
            apply_physics_options(self._spec.option, scene, self.world_subtimestep, self._physics_options,
                                  self.options.get("option", {}), BACKEND.name, native=mjw, implied=("jacobian", "impratio"))
            if not self._spec.option.disableflags & nativeccd:
                _log_nativeccd_opt_out()
        self._parts, self._ordinary, self._slots, self._split_owner, self._visuals, self._static_backdrop = attach_entities(
            self._spec, scene, sample, physics_assets, visual_assets, roles, render_only=self._render_only,
            split_slots=self.split_slots, slot_modes={} if self._render_only else self.slot_modes, backend="mjwarp", part_factory=WarpPart,
            backdrop_geometry=self.render_plan.backdrop_geometry,
            record_option=lambda key, item: self._parity.add(item, scope=f"entity/{key}"))
        if not self._render_only:
            for name, parts in self._slots.items():
                if self.slot_modes[name] == "native":
                    _native_slots.validate(parts)
        self._flexes = attach_flexes(self._spec, scene, physics_assets, self._ordinary, sample, "mjwarp", self._render_only,
                                     flex_factory=WarpFlex)
        if not self._render_only:
            configure_flex(self._spec, self._flexes, self.options)
        self._record_built_assets()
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

    def mujoco_sidecar(self):
        if self._render_only or not self._compiled or self._model is None:
            return super().mujoco_sidecar()
        if self._variants:
            _native_slots.refuse(next(iter(self._variants)), 'MuJoCo sidecar cannot represent per-world collision meshes')
        if self._sidecar is None:
            from .mujoco_sidecar import MujocoSidecar

            self._sidecar = MujocoSidecar(self, _INTEGRATION)
        return self._sidecar

    @property
    def index(self):
        return self._index

    @property
    def state_space(self):
        return self.overlay_controller_space(self._space)

    def _space_for(self, part):
        return entity_state_space(None if part is None else part.ir, self.batch_size, backend=self.backend,
                                  device=self.device, dtype=torch.float32, body_pose=part is not None, coupling_active=True)

    def _build_spaces(self):
        def merge_bounds(parts):
            bounds = [self._space_for(p)[f.JOINT_POS] for p in parts]
            return torch.stack([b.low for b in bounds]).amin(0), torch.stack([b.high for b in bounds]).amax(0)

        spaces, self._index, _ = build_state_spaces(self, self._space_for, int_dtype=torch.int32,
                                                          device=self.device, merge_bounds=merge_bounds)
        for name, flex in self._flexes.items():
            spaces[name] = deformable_state_space(flex.spec, flex.rest, self.batch_size, backend=self.backend,
                                                  device=self.device, dtype=torch.float32)
        self._space = DictSpace(self.backend, spaces, device=self.device)

    def _indexer(self, a):
        if len(a) and np.all(np.diff(a) == 1):
            return slice(int(a[0]), int(a[-1]) + 1)
        return self._tensor(a, torch.long)

    def _bind_part(self, part):
        if part.present and part.ir.couplings:
            part.eq_ids = part.coupling_ids(self.host_model)
            part.eq_columns = self._indexer(part.eq_ids)
        part.qidx, part.vidx = self._indexer(part.q), self._indexer(part.v)
        bids = np.asarray(part.index.native_body_ids, dtype=np.intp)
        part.bidx = self._indexer(np.maximum(bids, 0))
        part.virtual = bool(np.any(bids < 0))
        part.real_bodies = self._tensor(bids >= 0)
        part.active = (self._choices[part.slot] == part.choice if part.slot
                       else torch.ones(self.batch_size, device=self.device, dtype=torch.bool))
        base = self._space_for(part)
        part.values = {key: torch.zeros(base[key].shape, device=self.device, dtype=base[key].dtype)
                       for key in base.keys() if key in f.ACTUATOR_TARGET_FIELDS.values() or
                       (part.slot and key not in f.OPTIONAL_FIELDS)}
        part.drives = {}
        for kind in f.ACTUATOR_TARGET_FIELDS:
            ids = [i for i, a in enumerate(part.ir.actuators) if a.command_kind == kind and part.present]
            part.drives[kind] = (self._tensor(ids, torch.long),
                self._tensor([part.control[i][0] for i in ids], torch.long),
                self._tensor([part.control[i][1] for i in ids], torch.float32))
        if part.slot:
            part.values[f.ROOT_POSE][:, 3] = 1
            if f.JOINT_POS in part.values:
                for coords in quaternion_slices(part.ir):
                    part.values[f.JOINT_POS][:, coords.start] = 1
        if part.slot and part.present and self.slot_modes[part.slot] == "park":
            m = self._host
            if np.any(m.geom_type[part.gids] == mj.mjtGeom.mjGEOM_PLANE):
                raise ValueError(f"mjwarp: infinite planes cannot be parked ({part.key!r})")
            part.parking = self.slot_parking_pose(part.slot, part.choice, 1)
            part.margin_ids = self._indexer(part.gids)
            part.active_margin = self._tensor(m.geom_margin[part.gids], torch.float32)
            q = np.r_[np.arange(part.qroot, part.qroot+7) if not part.fixed else np.empty(0, np.intp), part.q]
            v = np.r_[np.arange(part.vroot, part.vroot+6) if not part.fixed else np.empty(0, np.intp), part.v]
            part.park_q = wp.zeros((self.batch_size, len(q)), dtype=float)
            part.park_args = (wp.from_torch(part.active), wp.array(q, dtype=int), wp.array(v, dtype=int), part.park_q)
            part.park_dim = max(len(q), len(v))

    def compile(self) -> None:
        if not self._render_only and "debug_checks" not in self.options:
            self._debug_checks = self.debug
        m, d, fields, initial, report = self._compile_host()
        self._uses_direct_restitution = False
        if not self._render_only:
            warn_warp_contact_conditioning(m, "mjwarp")
            self._uses_direct_restitution = bool(direct_restitution_mask(m.geom_solref, m.geom_solimp).any())
        with self._cuda():
            self._build_model_and_data(m, d, fields, initial, report)
            if "render" in self.roles:
                self._bind_render()
            if self._render_only:
                return
            self._choices = {name: self._tensor(v["choice"], torch.int32)
                             for name, v in self.sampled_scene().values.items() if name in self._slots}
            for part in self._parts.values():
                self._bind_part(part)
            self._rigid_slots = _park.groups(self)
            self._park_pairs = tuple((tuple(self._parts[key] for key in keys), self._indexer(ids),
                                      self._tensor(m.pair_margin[ids], torch.float32))
                                     for keys, ids in parked_pair_groups(m, (p for p in self._parts.values()
                                                                            if p.parking is not None)))
            self._update_park_pairs(slice(None))
            self._build_spaces()
            self._wp_poses = wp.empty((self.batch_size, m.nbody, 7), dtype=float)
            self._poses = wp.to_torch(self._wp_poses)
            self._wp_contact = wp.full((self.batch_size, m.nbody), wp.vec3(float("nan")), dtype=wp.vec3)
            self._contact = wp.to_torch(self._wp_contact)
            self._wp_reset = wp.zeros(self.batch_size, dtype=bool)
            self._reset_mask = wp.to_torch(self._wp_reset)
            for variant in self._variants.values():
                variant.bind(self)
            self._parked = tuple(p for p in self._parts.values() if p.park_dim)
            self._apply_scene_properties(self.sampled_scene(), None)
            self._tactile = None
            self._checkpoint_sensors = {}
            self._native_sensor_rows = torch.zeros(self.batch_size, device=self.device, dtype=torch.bool)
            self._native_sensor_rows_dirty = False
            self._prepare_sensor_frames()
            for cup in self._suctions:
                cup._bind_model(m)
            self._checkpoint = Checkpoint(self)
            if self.scene.contact_pairs is not None:
                from ._contact_pairs import MjwarpPairs
                self._pair_reader = MjwarpPairs(self)
            if self._variants:
                _native_slots.switch(self)
                self._graphs["variants"] = self._capture(lambda: _native_slots.switch(self))
            self._capture_graphs()
            self._launch(self._graphs["pose"])

    def physics_adapter_decisions(self):
        pid = tuple(PID_RULES.decide('physics.mjwarp.pid.native', f'entity/{part.key}/actuator/{d.name}',
                                    subject=d.name, consumer='mjwarp:physics', role='physics',
                                    detail=f'{d.pid!r}; control range {d.ctrl_range!r}; gear {d.gear}')
                    for part in self._parts.values() for d in part.ir.actuators if d.name in part.mapped_pid)
        if not self._uses_direct_restitution:
            return pid
        elliptic = self._host.opt.cone == mj.mjtCone.mjCONE_ELLIPTIC
        mode = "elliptic" if elliptic else "pyramidal"
        detail = ("Direct solref; realistic-inertia impact matrix matched MuJoCo within 0.05 under elliptic"
                  if elliptic else "Pyramidal cone matched 72/72 impacts within 0.003 at sliding friction .05; the build-time friction heuristic "
                                   "warns about possible float32 Newton conditioning problems. Use elliptic for mapped restitution.")
        return (*pid, RESTITUTION_RULES.decide(f"physics.mjwarp.restitution.{mode}", "physics/restitution",
                                        consumer="mjwarp:physics", role="physics", detail=detail),)

    def _compile_host(self):
        if not self._render_only:
            prepare_native_drives(self)
            self._dynamic_properties = dynamic_body_properties(self.scene)
            self._variants = _native_slots.compress(self)
            for cup in self._suctions:
                cup._add_welds()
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
        if not self._render_only:
            validate_spatial_tendons(m)
            for part in self._parts.values():
                part.bind(m)
            apply_fixed_properties(self, m, skip_slots=self._variants)
            for variant in self._variants.values():
                variant.prepare_host(m)
            self._sampled_property_fields = None if runtime_body_properties_option(self) else self._dynamic_properties
            self._property_writers = BodyProperties.bind_writers(self)
        d = mj.MjData(m)
        report = {}
        initial = None
        if not self._render_only and (self._variants or "park" in self.slot_modes.values()):
            # Leave the first actual assignment in d for put_data, even when
            # capacities are explicit: overlapping inactive geoms may not fit.
            peak = (0, 0)
            if self._variants:
                # The CPU BVH belongs to the representative shape. Probe the
                # union without it, and keep all mesh ids legal for put_model.
                from copy import copy
                probe = copy(m)
                probe.opt.disableflags |= int(mj.mjtDisableBit.mjDSBL_MIDPHASE)
            else:
                probe = m
            choices = {name: self._scene_values[name]["choice"] for name in self._variants}
            for row, poses in self._initial_templates(report):
                for name, variant in self._variants.items():
                    i = int(choices[name][row])
                    variant.probe(probe, i)
                    selected = poses[variant.parts[max(0, i)].key]
                    for part in variant.parts:
                        del poses[part.key]
                    poses[variant.parts[0].key] = selected
                for key, pose in poses.items():
                    part = self._parts[key]
                    if part.fixed:
                        d.mocap_pos[part.mocap], d.mocap_quat[part.mocap] = pose[:3], pose[3:]
                    else:
                        d.qpos[part.qroot:part.qroot+7] = pose
                mj.mj_forward(probe, d)
                peak = max(peak[0], d.ncon), max(peak[1], d.nefc)
            initial = peak
        else:
            mj.mj_forward(m, d)
        for flex in self._flexes.values():
            flex.bind(m)
            flex.q_flat = self._indexer(flex.q.ravel())
            flex.v_flat = self._indexer(flex.v.ravel())
            flex.origin_gpu = self._tensor(flex.origin, torch.float32)
        fields = set()
        if not self._render_only:
            fields = bind_native_overrides(self, m, parts=(p for p in self._parts.values()
                                                          if p.slot not in self._variants))
            from unienv_sim_mujoco.surface import enable_surfaces

            enable_surfaces(self, m, fields)
            for surface in self._surface_velocities:
                surface._bind_model(self, m)
            for prop in batched_body_properties(self.scene, self):
                fields.update(PROPERTY_FIELDS[prop])
            if self._variants or fields & CONSTANT_FIELDS:
                fields.update(BATCHED_CONSTANTS)
        if not self._render_only and "park" in self.slot_modes.values():
            fields.add("geom_margin")
            if m.npair:
                fields.add("pair_margin")
        if (not self._render_only and self._suctions) or any(flex.equalities for flex in self._flexes.values()):
            fields.add("eq_data")
        # Immutable variant fields (including the extra dataid row at N=1)
        # are reconstructed from the choice, not stored in checkpoints.
        self._checkpoint_fields = sorted(fields)
        if self._variants:
            fields.update(_native_slots.FIELDS)
        self._property_fields = frozenset(fields)
        if "render" in self.roles:
            fields.update(("geom_rgba", *_BATCH_LIGHTS))
            if self._slots:
                fields.add("mat_rgba")
        return m, d, fields, initial, report

    def _build_model_and_data(self, m, d, fields, initial, report):
        self._batched_fields = frozenset(fields)
        sizes = dict.fromkeys(fields, self.batch_size)
        if self._variants and self.batch_size == 1:
            # MJWarp only checks dataid == -1 for *batched* mesh ids.
            sizes["geom_dataid"] = 2
        self._model = mjw.put_model(m, batch_sizes=sizes)
        if not self._render_only:
            if self.options.get("deterministic", False):
                # Select upstream's public flag before allocating data and capturing graphs.
                self._model.opt.deterministic = mjw.DeterminismType.ALL
            observe(self, mj, m.opt, "mjwarp", self._model.opt)
            # Warp 4.1's device printf is independent of its sticky flags.
            if self._overflow == "ignore":
                self._model.opt.warn_overflow = 0
        capacity = {} if self._render_only else _solver_capacity(
            m, d, self.options, self._model, report=report, initial=initial)
        self._data = mjw.put_data(m, d, nworld=self.batch_size, **capacity)
        if not self._render_only:
            self._overflow_warned = False
            report.update(nconmax=self._data.naconmax // self.batch_size, njmax=self._data.njmax,
                          njmax_nnz=self._data.njmax_nnz, sparse=self._model.is_sparse,
                          overflow=self._overflow, warn_overflow=int(self._model.opt.warn_overflow))
            self._native_effective["physics"]["solver_capacity"] = report
        if any(role == "physics" and element.kind == "sensor" and element.data.get("type") == "partner_net_contact"
               for element, _, role, _, _ in self.native_inputs.bindings):
            # Size the match buffer from both solver allocations. This is
            # not a bound on candidate matches under constraint overflow.
            self._model.opt.contact_sensor_maxmatch = max(self._model.opt.contact_sensor_maxmatch,
                                                           min(self._data.naconmax, self._data.njmax))

    def _capture_graphs(self):
        start = time.perf_counter()
        if not self._defer_step_graph:
            self._graphs["step"] = self._capture(self._step_graph)
        self._graphs["pose"] = self._capture(self._refresh_poses)
        self._graphs["reset"] = self._capture(lambda: mjw.reset_data(self._model, self._data, self._wp_reset))
        self.graph_capture_seconds = time.perf_counter() - start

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

        nodes = [row for row in self.sensor_selections.values()
                 if row["computed"] == "derived" and row["kind"] in {"ForceTorque", "Tactile"}]
        mounts = dict.fromkeys(tuple(row["config"]["mount"]) for row in nodes)
        self._sensor_frame_ids = {mount: i for i, mount in enumerate(mounts)}
        # Reuse contact_sum's world forces instead of decoding every point again per pad.
        self._taxel_forces = (wp.empty(self._data.naconmax, dtype=wp.spatial_vector)
                              if any(row["kind"] == "Tactile" for row in nodes) else None)
        self._sensor_rne = any(row["kind"] == "ForceTorque" for row in nodes)
        if mounts:
            bids = [self._ordinary[entity].body_id(self.host_model, link) for entity, link in mounts]
            self._wp_sensor_bids = wp.array(bids, dtype=wp.int32)
            self._wp_sensor_frames = wp.full((self.batch_size, len(bids), 7), float("nan"), dtype=wp.float32)
            self._sensor_frames = wp.to_torch(self._wp_sensor_frames)

    def _step_graph(self, ticks=1):
        m, d = self._model, self._data
        for tick in range(ticks * self._substeps):
            mjw.step(m, d)
            if self._pair_reader is not None:
                self._pair_reader.collect(last=tick + 1 == ticks * self._substeps)
            for p in self._parked:
                wp.launch(kernels.park, (self.batch_size, p.park_dim),
                          [*p.park_args, d.qpos, d.qvel, d.qacc_warmstart])
        # Contacts and reaction wrenches belong to the *last solved* pose,
        # not the subsequently integrated pose used for state and rendering.
        for cup in self._suctions:
            cup._solution.frames(d)
        if self._sensor_rne and not m.sensor_rne_postconstraint:
            mjw.rne_postconstraint(m, d)
        if self._sensor_frame_ids:
            wp.launch(kernels.gather_sensor_frames, (self.batch_size, len(self._sensor_frame_ids)),
                      [self._wp_sensor_bids, d.xpos, d.xquat, self._wp_sensor_frames])
        self._wp_contact.zero_()
        if d.naconmax and m.ngeom:
            c = d.contact
            wp.launch(kernels.contact_sum, d.naconmax, [m.opt.cone, c.frame, c.friction, c.dim, c.efc_address,
                c.worldid, c.adhesion, c.geom, d.efc.force, d.nacon, m.geom_bodyid, self._wp_contact, self._taxel_forces])
        self._refresh_poses()

    def sensor_field(self, key: str) -> torch.Tensor:
        return self.tensor(key)

    def bind_mount_wrench_reader(self, entity, link):
        model = self.host_model
        bid = self._ordinary[entity].body_id(model, link)
        root = int(model.body_rootid[bid])
        col = self._sensor_frame_ids[entity, link]

        def read():
            spatial = torch.where(torch.isnan(self._contact[:, :1, 0]), torch.nan, self.sensor_field("cfrc_int")[:, bid])
            return self._sensor_frames[:, col], self.sensor_field("subtree_com")[:, root], spatial[:, 3:], spatial[:, :3]

        return read

    bind_tactile_reader = tactile

    def _scheduled_graph(self, schedule):
        if schedule.device_state is None:
            controls = tuple(control for control, _, _ in schedule.pending)
            if self._scheduled_step is None or self._scheduled_step.controls != controls:
                start = time.perf_counter()
                with self._cuda():
                    self._scheduled_step = ScheduledStep(self, controls)
                self.graph_capture_seconds += time.perf_counter() - start
            self._scheduled_step.upload(self, schedule)
            schedule.device_state = self._scheduled_step
        return schedule.device_state.graph

    def _can_fold(self):
        return (self._target_schedule is None and not self._parked
                and not (self._pair_reader is not None and self._pair_reader.spec.union))

    def step(self):
        ticks = self._fold_ticks()
        if not ticks:
            return self.world_timestep
        self._staging_ticks = 0
        if self._native_sensor_rows_dirty:
            self._native_sensor_rows.zero_()
            self._native_sensor_rows_dirty = False
        if self._target_schedule is not None:
            graph = self._scheduled_graph(self._target_schedule)
        else:
            key = "step" if ticks == 1 else ("step", ticks)
            if key not in self._graphs:
                # CUDA capture records launches without executing them. Launch the
                # recorded graph exactly once below, as with eager capture.
                start = time.perf_counter()
                self._graphs[key] = self._capture(lambda: self._step_graph(ticks))
                self.graph_capture_seconds += time.perf_counter() - start
            graph = self._graphs[key]
        if self._suctions:
            self._begin_suction()
        self._launch(graph)
        if self._suctions:
            self._end_suction(ticks)
        if self._tactile is not None:
            self._tactile.pending = True
        if self._target_schedule is not None:
            self._finish_target_tick(self._target_schedule)
        if self._pair_reader is not None:
            self._pair_reader.pending = not self._pair_reader.spec.union
        self._invalidate_render_transforms()
        self._cached = None
        return self.world_timestep

    def reset_envs(self, mask: torch.Tensor | np.ndarray | None = None) -> None:
        if mask is None:
            self._reset_mask.fill_(True)
            self._contact.fill_(torch.nan)
        else:
            self._reset_mask.copy_(self._mask(mask))
            self._contact[self._reset_mask] = torch.nan
        if self._native_sensor_rows_dirty:
            self._native_sensor_rows[self._reset_mask] = False
            if mask is None:
                self._native_sensor_rows_dirty = False
        # Snapshot only the rows about to be cleared; other worlds retain their
        # sticky flags. Launch reset before raising so a retry can proceed.
        message = self._overflow_message(mask)
        if self._pair_reader is not None:
            # A masked reset may clear the *whole batch* native contact count.
            self._pair_reader.flush()
        if self._tactile is not None and mask is not None:
            self._tactile.flush()
        self._launch(self._graphs["reset"])
        if self._pair_reader is not None:
            rows = self._all_rows if mask is None else self._rows(mask)
            self._pair_reader.reset(rows)
        self._invalidate_render_transforms()
        self._cached = None
        self._report_overflow(message)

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
            value = torch.cat((v[:, :3], rotate(self._poses[rows, p.root, 3:], v[:, 3:], self.backend)), dim=1)
        elif field == f.COUPLING_ACTIVE:
            value = self._data_view("eq_active")[rows][:, p.eq_columns]
        elif field in (f.JOINT_POS, f.JOINT_VEL):
            idx = p.qidx if field == f.JOINT_POS else p.vidx
            value = self._data_view("qpos" if field == f.JOINT_POS else "qvel")[rows]
            value = value[:, idx]
        else:
            return p.values[field][rows]
        if p.slot and p.slot not in self._variants:
            return torch.where(p.active[rows, None], value, p.values[field][rows])
        return value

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
        if name in self._variants and field == f.BODY_POSE:
            return self._poses[rows, self._variants[name].bid, None]
        if name not in self._slots or name in self._variants:
            return read(parts[0], rows)
        active = [p for p in parts if p.present]
        out = read(active[0], rows)
        for part in active[1:]:
            flag = part.active[rows].reshape((-1,) + (1,) * (out.ndim-1))
            out = torch.where(flag, read(part, rows), out)
        return out

    def _overflow_message(self, mask=None, *, debug=False):
        if self._render_only or self._data is None or self._overflow == "ignore" or self._overflow_warned:
            return None
        if self._overflow == "native" and not debug:
            return None
        rows = self._rows(mask)
        values = self._data_view("overflow")[rows].cpu().numpy()
        bits = int(np.bitwise_or.reduce(values, initial=0))
        if not bits:
            return None
        indices = np.flatnonzero(values)
        if mask is not None:
            indices = rows.cpu().numpy()[indices]
        flags = mjw.OverflowType(bits)
        ncon = self._data.naconmax // self.batch_size
        nj = self._data.njmax
        current = f"nconmax={ncon}, njmax={nj}"
        suggested_nj = max(512, 2 * nj)
        suggested = f"nconmax={max(128, 2 * ncon)}, njmax={suggested_nj}"
        if self._model.is_sparse:
            nnz = self._data.njmax_nnz
            width = min(self._model.nv, self._model.max_efc_J_rownnz)
            current += f", njmax_nnz={nnz}"
            suggested += f", njmax_nnz={max(2 * nnz, suggested_nj * width)}"
        return (f"mjwarp: native overflow ({flags.name or hex(bits)}) in worlds {indices.tolist()}; "
                f"current {current}; for capacity overflow try {suggested}")

    def _report_overflow(self, message):
        if message is None:
            return
        if self._overflow == "warn":
            warnings.warn(message, RuntimeWarning, stacklevel=3)
            self._overflow_warned = True
        else:
            raise UnienvSimError(message)

    def _check_step_state(self):
        self._report_overflow(self._overflow_message(debug=True))
        positions, velocities = self._data_view("qpos"), self._data_view("qvel")
        check_warp_state(torch.isfinite(positions).all() & torch.isfinite(velocities).all(), "mjwarp",
                         pyramidal_newton=uses_pyramidal_newton(self._host))

    def state(self, mask: torch.Tensor | np.ndarray | None = None, *, include_native: bool = False) -> StateDict:
        rows = self._rows(mask)
        result = self._state_rows(mask, rows)
        return {**result, **self._native_state_rows(mask, rows)} if include_native else result

    def _state_rows(self, mask, rows):
        if self._debug_checks:
            self._check_step_state()
        if mask is None and self._cached is not None:
            return self.overlay_controller_state(self._cached)
        if (mask is None and self._parts and len(self._slots) == len(self._rigid_slots) and not self._flexes
                and all(p.present and not p.virtual for p in self._parts.values())):
            # The compiled model owns all input buffers until _dispose.
            out = self._torch_graph(self._state_graphs, "state", lambda: self._pack_state(rows))
        else:
            out = self._pack_state(rows)
        if mask is None:
            # Native views and graph results are reused; the public snapshot must survive later steps.
            out = {name: {key: value.clone() for key, value in ent.items()} for name, ent in out.items()}
            self._cached = out
        return self.overlay_controller_state(out, mask, rows=rows if mask is not None else None)

    def _pack_state(self, rows):
        out = {}
        for name in self._space.keys():
            if (flex := self._flexes.get(name)) is not None:
                out[name] = {f.VERTEX_POS: self._data_view("qpos")[:, flex.q_flat][rows].reshape(-1, *flex.origin.shape) + flex.origin_gpu,
                             f.VERTEX_VEL: self._data_view("qvel")[:, flex.v_flat][rows].reshape(-1, *flex.origin.shape)}
                continue
            if name in self._rigid_slots:
                gathered = self._rigid_slots[name].gather(self, rows)
                out[name] = {k: gathered[k] for k in self._space[name].keys()}
            else:
                out[name] = {k: (self._choices[name][rows] if k == f.SLOT_CHOICE else
                                 self._entity_parts(name)[0].active[rows] if k == f.ACTIVE else
                                 self._read_entity(name, k, rows)) for k in self._space[name].keys()}
            if (slot := self.slot_specs.get(name)) is not None and slot.allow_empty:
                fields = out[name]
                empty = fields[f.SLOT_CHOICE] == -1
                alias = {key: torch.zeros_like(value[:1]) for key, value in fields.items() if key != f.SLOT_CHOICE}
                set_empty_slot_pose(alias, self._slots[name][0].ir)
                fields.update({key: torch.where(empty.view((-1,) + (1,) * (value.ndim - 1)), value, fields[key])
                               for key, value in alias.items()})
        return out

    def _put(self, target, rows, columns, value):
        if isinstance(rows, slice) or isinstance(columns, (slice, int)):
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
                    twist = torch.cat((v[:, :3], rotate(previous[:, 3:], v[:, 3:], self.backend)), dim=1)
                v = torch.cat((twist[:, :3], rotate(torch.cat((quat[:, :1], -quat[:, 1:]), 1),
                                                     twist[:, 3:], self.backend)), dim=1)
                self._data_view("qvel")[rows, p.vroot:p.vroot+6] = v
                if pose is not None:
                    self._data_view("qpos")[rows, p.qroot:p.qroot+7] = pose
        if f.COUPLING_ACTIVE in values:
            self._put(self._data_view("eq_active"), rows, p.eq_columns, values[f.COUPLING_ACTIVE])
        for key, array, idx in ((f.JOINT_POS, "qpos", p.qidx), (f.JOINT_VEL, "qvel", p.vidx)):
            if key in values:
                self._put(self._data_view(array), rows, idx, values[key])
        if p.control:
            for kind, key in f.ACTUATOR_TARGET_FIELDS.items():
                if key in values:
                    idx, aid, scale = p.drives[kind]
                    self._put(self._data_view("ctrl"), rows, aid, values[key][:, idx] * scale)

    def _pack_slot(self, p, rows, parking_pose=None):
        if not p.present:
            return
        values = {k: v[rows] for k, v in p.values.items()}
        # A fixed mocap part still needs parking even without solver DOFs.
        if p.parking is not None:
            active = p.active[rows, None]
            # Non-explicit rigid and rigid/flex contacts use the sum of the two
            # margins. Keep the parked pose as well, to avoid broad-phase work.
            self._put(wp.to_torch(self._model.geom_margin), rows, p.margin_ids,
                      torch.where(active, p.active_margin, -1e8))
            values[f.ROOT_POSE] = torch.where(active, values[f.ROOT_POSE],
                                             p.parking if parking_pose is None else parking_pose)
            for k in (f.ROOT_TWIST, f.JOINT_VEL, *f.ACTUATOR_TARGET_FIELDS.values()):
                if k in values:
                    values[k] = torch.where(active, values[k], 0.)
            q = ([values[f.ROOT_POSE]] if not p.fixed else []) + ([values[f.JOINT_POS]] if f.JOINT_POS in values else [])
            if q:
                wp.to_torch(p.park_q)[rows] = torch.cat(q, dim=1)
        self._write_native(p, rows, values)
        self._set_visibility(p, rows)

    def _update_park_pairs(self, rows):
        for parts, columns, base_margin in self._park_pairs:
            active = parts[0].active[rows]
            for p in parts[1:]:
                active = active & p.active[rows]
            self._put(wp.to_torch(self._model.pair_margin), rows, columns,
                      torch.where(active[:, None], base_margin, PARKED_PAIR_MARGIN))

    def _validate_write(self, fields, n):
        patches = {}
        for name, values in fields.items():
            patch = patches[name] = {}
            for key, value in values.items():
                leaf = self._space[name][key]
                if key == f.SLOT_CHOICE and (host := host_array(value)) is not None:
                    slot = self.slot_specs[name]
                    if host.dtype.kind in "iu" and slot_choice_out_of_range(
                            host, len(slot.choices), allow_empty=slot.allow_empty).any():
                        raise ValueError(f"mjwarp: invalid choice for slot {name!r}")
                arr = self._tensor(value)
                if arr.shape != (n, *leaf.shape[1:]):
                    raise ValueError(f"mjwarp: wrong shape for {name}.{key}: {tuple(arr.shape)}")
                if key in f.OPTIONAL_FIELDS:
                    continue
                if key == f.SLOT_CHOICE and (arr.is_floating_point() or arr.is_complex() or arr.dtype == torch.bool):
                    raise ValueError(f"mjwarp: {name}.choice must use an integer dtype")
                if key in (f.ACTIVE, f.COUPLING_ACTIVE) and arr.dtype != torch.bool:
                    raise ValueError(f"mjwarp: {name}.{key} must be boolean")
                arr = arr.to(leaf.dtype).clone()
                ranges = [slice(3, 7)] if key == f.ROOT_POSE else []
                if key == f.JOINT_POS:
                    ranges.extend(quaternion_slices(self.asset_ir(name)))
                for coords in ranges:
                    arr[:, coords] = arr[:, coords] / torch.linalg.vector_norm(arr[:, coords], dim=1, keepdim=True)
                patch[key] = arr
        return patches

    def _require_checkpoint(self):
        self._require_native_state()
        if self._host.opt.enableflags & mj.mjtEnableBit.mjENBL_SLEEP:
            self._require_native_state("native checkpoints do not support sleeping")

    @property
    def native_state_space(self):
        self._require_checkpoint()
        return self._checkpoint.space(self._checkpoint_layout())

    def native_state(self, mask=None):
        return self._native_state_rows(mask, self._rows(mask))

    def _native_state_rows(self, mask, rows):
        self._require_checkpoint()

        def copy(tree):
            return {k: copy(v) if isinstance(v, dict) else v.clone() if mask is None else v[rows]
                    for k, v in tree.items()}

        layout = self._checkpoint_layout()
        layout["solved_sensors"] = {k: sensor() for k, sensor in self._checkpoint_sensors.items()}
        return self._checkpoint.pack(copy(layout))

    def _checkpoint_layout(self):
        return {
            "integration": {k: v for k in _INTEGRATION if (v := self._data_view(k)).numel()},
            "parameters": {k: v for k in self._checkpoint_fields if (v := wp.to_torch(getattr(self._model, k))).numel()},
            "choices": self._choices,
            **({"slot_draws": {k: s.draws for k, s in self._variants.items()}} if self._variants else {}),
            "active": {p.key: p.active for parts in self._slots.values() for p in parts},
            "parking": {p.key: wp.to_torch(p.park_q) for p in self._parked},
            "values": {p.key: p.values for p in self._parts.values()},
            "controllers": self.native_controller_arrays(),
            **({"suctions": {c.name: c._arrays for c in self._suctions}} if self._suctions else {}),
            "contact_force": self._contact,
            "sensor_inputs": self._checkpoint_sensor_inputs(),
            "solved_sensors": {k: sensor.saved for k, sensor in self._checkpoint_sensors.items()},
        }

    def _checkpoint_sensor_inputs(self):
        fields = ("sensordata",) if self._host.nsensordata else ()
        derived = {row["kind"] for row in self.sensor_selections.values() if row["computed"] == "derived"}
        if "JointTorque" in derived:
            fields += ("qfrc_actuator",)
        if "IMU" in derived:
            fields += ("cvel", "subtree_com")
        if "ForceTorque" in derived:
            fields += ("cfrc_int",) + (() if "IMU" in derived else ("subtree_com",))
        fields += self._joint_force_fields()
        result = {k: self._data_view(k) for k in fields}
        if self._sensor_frame_ids:
            result["frames"] = self._sensor_frames
        return result

    def _check_host_choice(self, path, value):
        if path[2] != "choices" or (host := host_array(value)) is None or host.dtype.kind not in "iu":
            return
        slot = self.slot_specs[path[-1]]
        if slot_choice_out_of_range(host, len(slot.choices), allow_empty=slot.allow_empty).any():
            name = ".".join(path)
            raise NativeStateMismatch("index", f"{name}: checkpoint index out of range", path=name)

    def write_native_state(self, fields, mask=None):
        self._require_checkpoint()
        rows = self._rows(mask)
        n = self.batch_size if mask is None else len(rows)
        layout = self._checkpoint_layout()
        payload = self._checkpoint.validate(fields, n, layout, lambda value, _: self._tensor(value),
                                            check_host_leaf=self._check_host_choice)
        commit = self.stage_native_controller_write(payload.pop("controllers"), mask,
                                                     rows=rows if mask is not None else None)
        if not n:
            return

        def restore(target, source):
            for k, v in source.items():
                if isinstance(v, dict):
                    restore(target[k], v)
                else:
                    target[k][rows] = v

        if self._pair_reader is not None:
            self._pair_reader.invalidate(self._all_rows if mask is None else rows)
        if self._variants:
            restore(layout, {key: payload.pop(key) for key in ("choices", "slot_draws")})
            for s in self._variants.values():
                s.dirty[rows] = True
            self._launch(self._graphs["variants"])
        restore(layout, payload)
        for name, ramp in (self._target_ramps or {}).items():
            ramp.reset(rows, self._ordinary[name].values[f.ACTUATOR_TARGET_POS][rows])
        if mask is None:
            self._native_sensor_rows.fill_(True)
        else:
            self._native_sensor_rows.index_fill_(0, rows, True)
        self._native_sensor_rows_dirty = True
        for parts in self._slots.values():
            for part in parts:
                self._set_visibility(part, rows)
        self._launch(self._graphs["pose"])
        self._invalidate_render_transforms()
        self._cached = None
        commit()

    def _plan_state_write(self, rows, patches):
        """Resolve slot transfers and check the whole write before mutating buffers."""
        updates = []
        for name, parts in self._slots.items():
            if name in self._variants:
                continue
            alias = patches.get(name, {})
            split = name in self.split_slots
            if not alias and not (split and any(p.entity in patches for p in parts)):
                continue
            previous = self._choices[name][rows]
            chosen = alias.get(f.SLOT_CHOICE)
            if chosen is None:
                chosen = previous.clone()
                if split:
                    chosen = assign_active_choices(
                        chosen, ((p.choice, patches.get(p.entity, {}).get(f.ACTIVE)) for p in parts),
                        assign=lambda choice, flag, i: torch.where(flag, i, choice))
            if self.slot_modes[name] == "reload":
                chosen = previous
            if name in self._rigid_slots:
                updates.append((name, chosen, alias))
                continue
            values = []
            for p in parts:
                selected = chosen == p.choice
                patch = patches.get(p.entity, {}) if split else {}
                merged = {}
                for k in p.values:
                    value = patch.get(k, self._read(p, k, rows))
                    if k in alias:
                        value = torch.where(selected[:, None], alias[k], value)
                    if k == f.ROOT_TWIST and p.fixed:
                        value = torch.zeros_like(value)
                    merged[k] = value
                values.append((p, selected, merged))
            updates.append((name, chosen, values))
        return updates

    def write_state(self, fields: StateDict, mask: torch.Tensor | np.ndarray | None = None) -> None:
        if f.NATIVE in fields:
            self.write_native_state({f.NATIVE: fields[f.NATIVE]}, mask)
            return
        rows = self._rows(mask)
        n = self.batch_size if mask is None else len(rows)
        fields, commit = self.stage_controller_write(fields, mask, rows=rows if mask is not None else None)
        patches = self._validate_write(fields, n)
        if not n or not any(patches.values()):
            commit()
            return
        self.complete_slot_writes(fields, patches, rows, mask)
        updates = self._plan_state_write(rows, patches)
        if self._pair_reader is not None:
            self._pair_reader.invalidate(self._all_rows if mask is None else rows)
        for cup in self._suctions:
            cup._release_writes(fields, rows)
        for name, p in self._ordinary.items():
            patch = patches.get(name, {})
            if patch:
                for k in p.values.keys() & patch.keys():
                    p.values[k][rows] = patch[k]
                self._write_native(p, rows, patch)
                if f.ACTUATOR_TARGET_POS in patch and self._target_ramps and name in self._target_ramps:
                    self._target_ramps[name].reset(rows, patch[f.ACTUATOR_TARGET_POS])
        if self._variants:
            _native_slots.write(self, rows, patches)
        for name, chosen, values in updates:
            if name in self._rigid_slots:
                self._rigid_slots[name].scatter(self, rows, chosen, values)
                continue
            self._choices[name][rows] = chosen
            for p, selected, merged in values:
                p.active[rows] = selected
                for k, value in merged.items():
                    p.values[k][rows] = value
                self._pack_slot(p, rows)
        if updates:
            self._update_park_pairs(rows)
        for name, flex in self._flexes.items():
            patch = patches.get(name, {})
            if f.VERTEX_POS in patch:
                self._put(self._data_view("qpos"), rows, flex.q_flat, (patch[f.VERTEX_POS] - flex.origin_gpu).reshape(n, -1))
            if f.VERTEX_VEL in patch:
                self._put(self._data_view("qvel"), rows, flex.v_flat, patch[f.VERTEX_VEL].reshape(n, -1))
        self._data_view("qacc_warmstart")[rows] = 0
        self._contact[rows] = torch.nan
        if self._native_sensor_rows_dirty:
            self._native_sensor_rows[rows] = False
            if mask is None:
                self._native_sensor_rows_dirty = False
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
                    eq_data[rows, eq, 3:6] = rotate(q, state[name][f.VERTEX_POS][:, vertex] - pose[:, :3], self.backend)

    def _parking_pose(self, slot, choice):
        # Keep inactive geoms above infinite planes.
        i = tuple(self.slot_modes).index(slot)
        return (1e6*(choice+1), 1e6*(i+1), 1e6, 1, 0, 0, 0)

    def slot_parking_pose(self, slot, choice, nrows):
        return self._tensor(self._parking_pose(slot, choice), torch.float32).expand(nrows, 7)

    def park_slot_choice(self, slot, choice, pose, mask):
        p = self._slots[slot][choice]
        rows = self._rows(mask)
        n = self.batch_size if mask is None else len(rows)
        if not n:
            return
        if self.slot_modes[slot] != "park":
            raise ValueError("mjwarp: only park-mode slot choices can be parked")
        pose = self._tensor(pose, torch.float32)
        if pose.shape != (n, 7):
            raise ValueError("mjwarp: parking pose must match the selected environments")
        if self._pair_reader is not None:
            self._pair_reader.invalidate(self._all_rows if mask is None else rows)
        self._pack_slot(p, rows, parking_pose=pose)
        self._launch(self._graphs["pose"])
        self._invalidate_render_transforms()
        self._cached = None

    def _target_plan(self, entity, kind, actuator_ids):
        if kind not in f.ACTUATOR_TARGET_FIELDS:
            raise ValueError(f"mjwarp: unknown actuator kind {kind!r}")
        key = entity, kind, None if actuator_ids is None else tuple(actuator_ids)
        plan = self._target_metadata.get(key)
        if plan is None:
            targets = resolve_actuator_ids(self.asset_ir(entity), entity, kind, key[2], BACKEND.name)
            idx = self._upload_rows(np.asarray(targets, dtype=np.int64))
            parts = []
            for part in self._entity_parts(entity):
                aid, scale = None, None
                if part.present and len(targets):
                    aid = self._upload_rows(np.asarray([part.control[i][0] for i in targets], dtype=np.int64))
                    scale = torch.tensor([part.control[i][1] for i in targets], dtype=torch.float32).to(
                        self.device, non_blocking=True)
                parts.append((part, aid, scale))
            plan = len(targets), idx, parts
            if len(self._target_metadata) >= 256:
                self._target_metadata.clear()
            self._target_metadata[key] = plan
        return plan

    def coupling_active(self, entity, follower, *, mask=None):
        col = self._coupling_column(entity, follower)
        return self._read_entity(entity, f.COUPLING_ACTIVE, self._rows(mask))[:, col].clone()

    def set_coupling_active(self, entity, follower, active, *, mask=None):
        col = self._coupling_column(entity, follower)
        rows = self._rows(mask)
        n = self.batch_size if mask is None else len(rows)
        active = self._tensor(active)
        if active.shape != (n,) or active.dtype != torch.bool:
            raise ValueError("coupling_active requires one bool per selected environment")
        for p in self._entity_parts(entity):
            values = active
            if p.slot:
                cache = p.values[f.COUPLING_ACTIVE]
                if entity in self._slots:
                    values = torch.where(p.active[rows], active, cache[rows, col])
                cache[rows, col] = values
            if p.present:
                self._data_view("eq_active")[rows, p.eq_ids[col]] = values
        self._cached = None

    def set_actuator_targets(self, entity: str, kind: ActuatorTargetKind, values: torch.Tensor | np.ndarray,
                             actuator_ids: Sequence[int] | None = None, mask: torch.Tensor | np.ndarray | None = None) -> None:
        count, idx, parts = self._target_plan(entity, kind, actuator_ids)
        rows = self._rows(mask)
        n = self.batch_size if mask is None else len(rows)
        value = self._tensor(values, torch.float32)
        if value.shape != (n, count):
            raise ValueError("mjwarp: targets must match selected environment / actuator counts")
        if not count or not n:
            return
        if kind == 'position' and self._target_ramps and entity in self._target_ramps:
            ramp = self._target_ramps[entity]
            self._put(ramp.start, rows, idx, value)
            self._put(ramp.target, rows, idx, value)
            self._put(ramp.step, rows, idx, ramp.length[rows].index_select(1, idx))
        for p, aid, scale in parts:
            subset, val = rows, value
            if entity in self._slots:
                hit = p.active[rows]
                subset = self._all_rows[hit] if mask is None else rows[hit]
                val = value[hit]
            self._put(p.values[f.ACTUATOR_TARGET_FIELDS[kind]], subset, idx, val)
            if p.present:
                if p.slot:
                    val = torch.where(p.active[subset, None], val, 0.)
                self._put(self._data_view("ctrl"), subset, aid, val * scale)
        self._cached = None

    def apply_reset_sample(self, sample: SceneSample, mask: torch.Tensor | np.ndarray | None = None) -> None:
        self._apply_scene_properties(sample, mask)
        if self._variants:
            rows = self._rows(mask)
            for s in self._variants.values():
                s.dirty[rows] = True
        if "render" in self.roles:
            self.update_scene(sample, mask)

    def _apply_scene_properties(self, sample, mask):
        apply_scene_properties(self, sample, mask)
        apply_native_overrides(self, sample, mask)

    def close(self) -> None:
        if not self._render_only:
            SimWorld.close(self)
        self._spec = None
        self._dispose()
