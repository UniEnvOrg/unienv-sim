"""The physics role: a UniEnv ``World`` that is the handler of one simulator.

``SimWorld`` implements UniEnv's World lifecycle (reload, reload_stage2, after_reload, reset,
after_reset, step) on top of a small set of backend hooks, and owns everything that must live in
one place: the simulator, canonical <-> native index maps, cache invalidation after a state write,
reset masks and both reload stages. Nothing else writes simulator state.

Backend authors implement:
- ``build``: add the scene's entities (not compiled yet). Called on every full reload.
- ``compile``: compile / start the simulation. Called in after_reload.
- ``step``, ``state``, ``state_space``, ``write_state``, ``set_joint_targets``, ``index``, ``native``.
Optional: ``prepare`` (reload stage 2, e.g. spawn and clone before starting), ``reset_envs``
(clear transient solver state), ``reload_envs`` (masked reload, with the ``masked_reload`` capability).

The core does the rest: it samples the scene per environment, writes the sampled initial states
through ``write_state`` after compile and on every reset, parks inactive slot choices, and checks
capabilities before any simulator is imported.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, FrozenSet, Literal, Mapping, Optional, Sequence

import numpy as np

from unienv_interface.backends import NumpyComputeBackend
from unienv_interface.space import DictSpace
from unienv_interface.world import World

from ..assets.asset import Assets
from ..scene.sample import SceneSample, SceneSampler, _mask_ids
from ..scene.spec import SceneSpec
from ..state import fields as f
from ..state.fields import StateDict
from ..state.kinematics import body_poses_from_joints, compose_pose
from ..viz.api import Viz
from .capabilities import PhysicsCapabilities
from .index import IndexMaps

Role = Literal["physics", "render"]
JointTargetKind = Literal["position", "velocity", "effort"]


class SimWorld(World, ABC):
    """A simulator in the physics role. ``batch_size`` is the number of environments; arrays are on
    ``backend`` / ``device``. ``world_timestep`` is set by the backend (its physics step times its
    substeps) and must divide ``scene.control_dt``."""

    capabilities: PhysicsCapabilities
    scene: SceneSpec
    sampler: SceneSampler
    #: The roles this instance plays in the current pairing ({"physics"} or {"physics", "render"}).
    roles: FrozenSet[Role]
    #: Set by make_world: the render pipeline cameras go through, and the debug-drawing API.
    render_pipeline: Any = None
    viz: Any = None

    def __init__(self, scene: SceneSpec, *, num_envs: int, device: Any = None,
                 seed: Optional[int] = None, options: Optional[Mapping[str, Any]] = None):
        """``options`` are this backend's section of ``scene.physics.backends`` merged with make_world's
        ``options``; unknown keys must raise."""
        self.scene = scene
        self.sampler = SceneSampler(scene, num_envs, seed)
        self.batch_size = num_envs
        self.device = device
        self.options = dict(options or {})
        # Plugins may choose a different backend or an integral physics substep.
        self.backend = NumpyComputeBackend
        self.world_timestep = scene.control_dt
        self.roles = frozenset({"physics"})
        self.viz = Viz()
        self.physics_assets = Assets({}, "physics")
        self.visual_assets = Assets({}, "render")
        caps = getattr(self, "capabilities", PhysicsCapabilities())
        self.slot_modes = {s.name: s.mode or ("native" if caps.heterogeneous_slots else "park")
                           for s in scene.slots}
        self._slots_by_name = {s.name: s for s in scene.slots}
        self._scene_values = {}
        self._compiled = False
        self._pending = None

    def _ids(self, mask):
        if mask is not None and self.backend.is_backendarray(mask):
            mask = self.backend.to_numpy(mask)
        return _mask_ids(mask, self.batch_size)

    def _sample(self, phase, seed, ids):
        if seed is not None and len(ids):
            self.sampler._reseed(seed, ids)
        mask = np.zeros(self.batch_size, dtype=bool)
        mask[ids] = True
        sample = self.sampler.sample(phase, mask)

        def merge(full, update):
            for key, value in update.items():
                if isinstance(value, Mapping):
                    merge(full.setdefault(key, {}), value)
                elif len(ids) == self.batch_size:
                    full[key] = value.copy()
                else:
                    previous = full[key]
                    if previous.shape[1:] != value.shape[1:]:
                        raise ValueError(f"Sampled field {key!r} changed shape across resets")
                    dtype = np.result_type(previous.dtype, value.dtype)
                    if previous.dtype != dtype:
                        full[key] = previous.astype(dtype)
                    full[key][ids] = value

        merge(self._scene_values, sample.values)
        return sample

    def _seed_simulator(self, ids, *, mask, fresh_build=False, explicit_seed=False):
        if not (fresh_build or explicit_seed):
            return
        mode = self.capabilities.seeding
        if mode == "per_env":
            self.seed_rng(self.sampler.env_seeds(ids), mask=mask)
        elif mode == "global" and len(ids) == self.batch_size:
            self.seed_rng(self.sampler.global_seed)

    # ------------------------------------------------------------ lifecycle (implemented by the core)
    def reload(self, *, seed: Optional[int] = None, mask: Any = None, **kwargs) -> None:
        """Full reload samples all fields and calls build; masked reload calls reload_envs."""
        full = mask is None or not self._compiled
        ids = self._ids(mask)
        if full:
            self._compiled = False
            self._scene_values = {}
            # UniEnv can mask observations on the first reset; the first build still needs all envs.
            sample = self._sample("build", seed, self._ids(None))
            self._pending = (True, sample, None)
            self._seed_simulator(sample.env_ids, mask=None, fresh_build=True)
            self.build(self.scene, sample, self.physics_assets, self.visual_assets, self.roles)
            if self.render_pipeline is not None:
                self.render_pipeline._build(sample)
        elif len(ids):
            if not self.capabilities.masked_reload:
                raise ValueError("This physics backend does not support masked reload")
            sample = self._sample("reload", seed, ids)
            self._pending = (False, sample, mask)
            self._seed_simulator(ids, mask=mask, explicit_seed=seed is not None)
            self.reload_envs(sample, mask)
        else:
            self._pending = (False, SceneSample("reload", ids, {}), mask)

    def reload_stage2(self, *, seed: Optional[int] = None, mask: Any = None, **kwargs) -> None:
        """Calls prepare before nodes edit the built, not yet compiled scene."""
        if self._pending is not None:
            _, sample, effective_mask = self._pending
            if len(sample.env_ids):
                self.prepare(mask=effective_mask)

    def after_reload(self, *, seed: Optional[int] = None, mask: Any = None, **kwargs) -> None:
        """Compile after a full reload, then write the sampled initial state."""
        if self._pending is None:
            raise RuntimeError("Call reload() before after_reload()")
        full, sample, effective_mask = self._pending
        if full:
            self.compile()
            if self.render_pipeline is not None:
                self.render_pipeline.check()
        if len(sample.env_ids):
            self._write_initial_state(sample.env_ids, effective_mask)
            if not full and self.render_pipeline is not None:
                self.render_pipeline._update_scene(sample, effective_mask)
        self._pending = None
        self._compiled = True

    def reset(self, *, seed: Optional[int] = None, mask: Any = None, **kwargs) -> None:
        """Reset selected envs from the retained initial scene and freshly sampled reset fields."""
        if not self._compiled:
            raise RuntimeError("Build the world through reload() before calling reset() directly")
        ids = self._ids(mask)
        if len(ids):
            sample = self._sample("reset", seed, ids)
            self._seed_simulator(ids, mask=mask, explicit_seed=seed is not None)
            self.reset_envs(mask=mask)
            self.apply_reset_sample(sample, mask=mask)
            self._write_initial_state(ids, mask)
            if self.render_pipeline is not None:
                self.render_pipeline._update_scene(sample, mask)

    def sampled_scene(self, mask: Any = None) -> SceneSample:
        """A concrete snapshot of the current scene, including values retained from earlier phases.

        This is useful to reload_envs implementations that rebuild from scratch even
        when some fields were not redrawn. Returned NumPy arrays are in env order.
        """
        ids = self._ids(mask)

        def pack(tree):
            return {key: pack(value) if isinstance(value, Mapping) else value[ids]
                    for key, value in tree.items()}

        return SceneSample("build", ids, pack(self._scene_values))

    def _write_initial_state(self, ids, mask):
        fields = {}

        def initial(entity, pose, joints=None, override=None, choices=None, joint_pos=None):
            space = self.state_space[entity]
            data = {f.ROOT_POSE: pose, f.ROOT_TWIST: np.zeros((len(ids), 6))}
            if choices is not None:
                data[f.SLOT_CHOICE] = choices
            if f.JOINT_POS in space.keys():
                if joints is None:
                    raise ValueError(f"No canonical initial joints for {entity!r}")
                overrides = override or {}
                unknown = overrides.keys() - {j.name for j in joints}
                if unknown:
                    raise ValueError(f"Unknown initial joints on {entity!r}: {sorted(unknown)}")
                q = joint_pos if joint_pos is not None else np.column_stack([
                    overrides[j.name][ids] if j.name in overrides else np.full(len(ids), j.default_position)
                    for j in joints
                ])
                zeros = np.zeros_like(q)
                data.update({f.JOINT_POS: q, f.JOINT_VEL: zeros, f.JOINT_TARGET_POS: q,
                             f.JOINT_TARGET_VEL: zeros, f.JOINT_EFFORT: zeros})
            fields[entity] = {key: self.backend.asarray(value, dtype=space[key].dtype, device=self.device)
                              for key, value in data.items() if key in space.keys()}

        for entity in (*self.scene.robots, *self.scene.objects):
            values = self._scene_values[entity.name]
            pose = values["base_pose" if "base_pose" in values else "pose"][ids]
            initial(entity.name, pose, self.asset_ir(entity.name).movable_joints,
                    values.get("initial_joint_positions"))

        for slot in self.scene.slots:
            values = self._scene_values[slot.name]
            indices = values["choice"][ids]
            local = np.empty((len(ids), 7))
            joints = self.asset_ir(slot.name).movable_joints
            q = np.empty((len(ids), len(joints)))
            for i, obj in enumerate(slot.choices):
                selected = indices == i
                local[selected] = values["choices"][obj.name]["pose"][ids[selected]]
                variant = self.asset_ir(f"{slot.name}/{obj.name}")
                q[selected] = [joint.default_position for joint in variant.movable_joints]
            pose = compose_pose(values["pose"][ids], local)
            initial(slot.name, pose, joints=joints, choices=indices, joint_pos=q)
        if fields:
            self.write_state(fields, mask=mask)

        for slot in self.scene.slots:
            if self.slot_modes[slot.name] != "park":
                continue
            indices = self._scene_values[slot.name]["choice"][ids]
            for choice in range(len(slot.choices)):
                inactive = ids[indices != choice]
                if len(inactive):
                    selection = np.zeros(self.batch_size, dtype=bool)
                    selection[inactive] = True
                    self.park_slot_choice(slot.name, choice, self._park_pose(slot.name, choice, len(inactive)),
                                          self.backend.asarray(selection, device=self.device))

    def _park_pose(self, slot, choice, nrows):
        # Keep choices apart even when collision filtering cannot vary per environment.
        slot_index = tuple(self.slot_modes).index(slot)
        pose = (1e6 * (choice + 1), 1e6 * (slot_index + 1), -1e6, 1, 0, 0, 0)
        return self.backend.asarray(np.broadcast_to(pose, (nrows, 7)), device=self.device,
                                    dtype=self.state_space[slot][f.ROOT_POSE].dtype)

    def asset_ir(self, entity: str):
        """Canonical IR of an entity, or an explicitly named ``slot/choice`` asset.

        The unqualified slot name returns the first variant, representative of the
        shared state schema. Use the qualified name for that variant's geometry.
        """
        if entity in self._slots_by_name:
            entity = f"{entity}/{self._slots_by_name[entity].choices[0].name}"
        return self.physics_assets[entity].ir

    def body_poses(self, entity: str, state: Optional[StateDict] = None):
        """Link poses from an existing snapshot, falling back to batched FK when absent."""
        if state is None:
            state = self.state()
        values = state[entity]
        if f.BODY_POSE in values:
            return values[f.BODY_POSE]
        root, joints = values[f.ROOT_POSE], values.get(f.JOINT_POS)

        def fk(ir):
            return body_poses_from_joints(ir, root, joints, backend=self.backend, device=self.device)

        ir = self.asset_ir(entity)
        if entity not in self.slot_modes:
            return fk(ir)
        if len(ir.links) == 1:
            return root[:, None, :]
        poses = fk(ir)
        for i, choice in enumerate(self._slots_by_name[entity].choices[1:], 1):
            match = (values[f.SLOT_CHOICE] == i)[:, None, None]
            poses = self.backend.where(match, fk(self.asset_ir(f"{entity}/{choice.name}")), poses)
        return poses

    def close(self) -> None:
        if self.render_pipeline is not None:
            self.render_pipeline._close()

    # ------------------------------------------------------------ backend hooks
    def seed_rng(self, seeds: int | np.ndarray, mask: Any = None) -> None:
        """Seed native randomness before build or an explicitly seeded reset/reload.

        With ``seeding="global"`` this receives one Python int and no mask;
        partial reseeds never touch the global simulator RNG. With ``"per_env"``
        it receives packed uint64 seeds in mask order in one call. Backends may
        stage seeds here if their native simulator does not yet exist.
        """

    @abstractmethod
    def build(self, scene: SceneSpec, sample: SceneSample, physics_assets: Assets,
              visual_assets: Assets, roles: FrozenSet[Role]) -> None:
        """Add every entity of ``scene`` (with the build-time values in ``sample``). Both asset sets are
        always given; they are lazy, so load only what the roles you play need. Don't compile yet."""

    def prepare(self, mask: Any = None) -> None:
        """Reload stage 2: build what can exist before compiling (e.g. Isaac: spawn and clone)."""

    @abstractmethod
    def compile(self) -> None:
        """Compile / start the simulation; afterwards ``state_space`` and ``index`` are final."""

    def reset_envs(self, mask: Any = None) -> None:
        """Clear transient solver state (warm starts, contact caches) of the selected envs."""

    def apply_reset_sample(self, sample: SceneSample, mask: Any = None) -> None:
        """Apply reset-time non-state overrides (mass, scale, actuator gains, deformable pose, etc.).

        Canonical rigid poses/joints/targets are restored separately by write_state.
        """

    def park_slot_choice(self, slot: str, choice: int, pose: Any, mask: Any) -> None:
        """Move, freeze and hide an inactive choice for the selected rows in park mode.

        A write of slot ``choice`` activates/unhides the named variant; builds in park
        mode must create all variants. The canonical state exposes only the active one.
        """
        raise NotImplementedError("This backend has not implemented park-mode slots")

    def reload_envs(self, sample: SceneSample, mask: Any) -> None:
        """Rebuild only the selected envs. Only called with the ``masked_reload`` capability."""
        raise NotImplementedError

    @abstractmethod
    def step(self) -> float:
        """Advance every environment by ``world_timestep``; returns the elapsed time."""

    # ------------------------------------------------------------ state and actuation
    @property
    @abstractmethod
    def state_space(self) -> DictSpace:
        """Describes ``state()`` (entity -> field -> array), with names, units, frames in metadata."""

    @abstractmethod
    def state(self, mask: Any = None) -> StateDict:
        """L0 + L1 state, batched, cached until the next step or write. With ``mask``, only the
        selected envs' rows, in env order."""

    @abstractmethod
    def write_state(self, fields: StateDict, mask: Any = None) -> None:
        """Write a subtree for selected envs (packed rows). A slot choice activates that variant
        before applying the rest of the slot state. Derived body poses may be recomputed."""

    @abstractmethod
    def set_joint_targets(self, entity: str, kind: JointTargetKind, values: Any,
                          joint_ids: Optional[Sequence[int]] = None, mask: Any = None) -> None:
        """Set actuator targets; ``joint_ids`` are canonical joint indices (``None``: all movable joints)."""

    @property
    @abstractmethod
    def index(self) -> IndexMaps:
        """Canonical <-> native joint / body index maps per entity."""

    @property
    @abstractmethod
    def native(self) -> Any:
        """The backend's own handle (mjModel / mjData, gs.Scene, Isaac stage, ...), for native nodes."""
