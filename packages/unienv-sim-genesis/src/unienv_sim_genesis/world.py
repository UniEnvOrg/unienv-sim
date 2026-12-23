"""Genesis scene lifecycle and UniEnv state routing."""

from __future__ import annotations

from contextlib import nullcontext
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

import genesis as gs
import numpy as np
import torch
from unienv_interface.backends.pytorch import PyTorchComputeBackend
from unienv_interface.space import DictSpace
from unienv_sim.assets.asset import Assets
from unienv_sim.assets.ir import Plane
from unienv_sim.assets.scaling import scale_ir
from unienv_sim.scene.dist import Dist, Fixed
from unienv_sim.scene.sample import SceneSample, mask_ids
from unienv_sim.scene.spec import RobotSpec, SceneSpec
from unienv_sim.state import fields as f
from unienv_sim.state.kinematics import mounted_camera_pose
from unienv_sim.state.layout import slot_asset_key, slot_entity, split_slot_assets
from unienv_sim.world import Renderer, SimWorld
from unienv_sim.world._runtime_writes import dynamic_body_properties, runtime_body_properties_option, scale_refusal
from unienv_sim.world.index import IndexMaps
from unienv_sim.world.renderer import RenderOutputs, RenderRequests
from unienv_sim.world.sim_world import Role
from unienv_sim.world.timing import physics_substep

from . import _native_options
from ._asset_parity import gravity_compensation, mesh_collision_options, physics_speed
from ._assets import physics_file
from ._logging import initialize, physics_backend, validate_physics_device
from ._native.description import add_rigid
from ._native.plane import add_plane
from ._park import _PARK_ENVELOPE, _PARK_HEIGHT, ParkPlan
from ._render import Cameras
from ._render_only import RenderScene
from ._report import WorldReports
from ._rigid import RigidBinding
from ._rng import preserve_rng, snapshot_rng
from ._segmentation import source_visuals
from ._soft import SoftScene
from ._state import StatePacking
from ._upstream import is_initialized
from .components import BodyProperties, apply_sampled_overrides, apply_sampled_properties
from .sensors import StepCaptures, effort, joint_force, motion, tactile, wrench
from .spec import BACKEND, PHYSICS

Mask = torch.Tensor | np.ndarray | list[bool] | None


def _validate_structural_properties(scene):
    objects = [(obj.name, obj) for obj in scene.objects]
    objects.extend((slot_asset_key(slot.name, obj.name), obj) for slot in scene.slots for obj in slot.choices)
    for key, obj in objects:
        _restitution(key, obj)
        value = obj.scale.value if isinstance(obj.scale, Fixed) else obj.scale
        if isinstance(value, Dist):
            raise scale_refusal("genesis", key)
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


class GenesisWorld(StatePacking, WorldReports, RenderScene, SimWorld, Renderer):
    """Genesis lifecycle and the fused physics/render facade.

    Binding and role helpers share the package-internal row/array conversions,
    scene, binding tables and sampled asset metadata declared here.
    """

    backend = PyTorchComputeBackend

    capabilities = PHYSICS
    render_capabilities = BACKEND.render.capabilities

    def __init__(self, scene=None, *, num_envs, device=None, seed=None, options=None):
        if scene is None:
            Renderer.__init__(self, num_envs=num_envs, device=device)
            self.options = {}
            self.render_pipeline = None
            self.configure_slot_layouts(frozenset(), slots=())
            self.record_built_assets({}, {})
        else:
            _validate_structural_properties(scene)
            super().__init__(scene, num_envs=num_envs, device=device, seed=seed, options=options)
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
        self._captures = StepCaptures()
        self._batch_codec = None
        self._batch_checkpoint_refusal = None
        self._checkpoint_readings = {}
        self._has_park = False
        self._parking = ParkPlan()
        self._rigids = {}
        self._visuals = {}
        self._soft = {}
        self._soft_scene = None
        self._index = {}
        self._loaded = {}
        self._unloaded = {}
        self._choices = {}
        self._owner = {}
        self._sync_state = {}
        self._sync_rows = None
        self._combined_drives = ()
        self._valid_contacts = None
        self._substeps = 1
        _native_options.validate_world_keys(self.options)
        if scene is not None:
            self.world_timestep = (float(self.options["timestep"]) if "timestep" in self.options else
                                   physics_substep(scene.control_dt, .002, rounding="ceil"))
            self._substeps = self.options.get("substeps", 1)
            if type(self._substeps) is not int or self._substeps < 1:
                raise ValueError("Genesis substeps must be a positive integer")
            self.world_subtimestep = self.world_timestep / self._substeps

    def _initialize(self):
        with torch.cuda.device(self.device) if self.device.type == "cuda" else nullcontext():
            initialize(backend=physics_backend(self.device), seed=self._rng_seed,
                       logging_level=self.options.get("logging_level", "warning"))
        if torch.device(gs.device) != self.device:
            raise RuntimeError(f"Genesis is already initialized on {gs.device}; requested {self.device}. "
                               "Use separate simulator processes for different Genesis devices.")

    @property
    def native(self) -> gs.Scene | None:
        return self._scene

    @property
    def state_space(self) -> DictSpace:
        return self.overlay_controller_space(self._space)

    @property
    def index(self) -> IndexMaps:
        return self._index

    def _row_ids(self, mask):
        if mask is None:
            return super()._row_ids(mask)
        return self._rows(mask)

    def _rows(self, mask):
        if isinstance(mask, torch.Tensor) and mask.device.type != "cpu":
            if mask.shape != (self.batch_size,) or mask.dtype != torch.bool:
                raise ValueError(f"Expected a boolean mask of shape ({self.batch_size},)")
            return mask.to(self.device).nonzero().flatten()
        if mask is None:
            if self._all_rows is None:
                self._all_rows = torch.arange(self.batch_size, device=self.device)
            return self._all_rows
        return self.backend.asarray(mask_ids(mask, self.batch_size), dtype=self.backend.int64, device=self.device)

    def _array(self, value, dtype=None):
        return self.backend.asarray(value, dtype=dtype or gs.tc_float, device=self.device)

    def _zeros(self, shape):
        return torch.zeros(shape, dtype=gs.tc_float, device=self.device)

    def seed_rng(self, seeds: int, mask: Mask = None) -> None:
        if mask is not None:
            raise ValueError("Genesis RNG is process-global and cannot be seeded with a mask")
        self._rng_seed = int(seeds) % (2**31)

    def _drop_scene(self):
        self._batch_codec = None  # release the export and its native array views before destroying the scene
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
        self._captures = StepCaptures()
        self._batch_checkpoint_refusal = None
        self._checkpoint_readings.clear()
        self._parking = ParkPlan()
        if self._files is not None:
            self._files.cleanup()
            self._files = None

    def close(self) -> None:
        super().close()
        self._drop_scene()

    def build(self, scene: SceneSpec, sample: SceneSample, physics_assets: Assets,
              visual_assets: Assets, roles: frozenset[Role]) -> None:
        """Create native entities; compile the batched solver after node preparation."""
        if "physics" in roles:
            physics_speed.validate_build(scene, physics_assets)
        self._build_rng = None
        initialize_cuda = self.device.type == "cuda"
        with preserve_rng(initialize_cuda=initialize_cuda):
            self._build(scene, sample, physics_assets, visual_assets, roles)
            if "physics" in roles:
                # Core calls build and compile separately; resume the seeded stream
                # in compile without exposing it to intervening application code.
                self._build_rng = snapshot_rng(initialize_cuda=initialize_cuda)

    def _build(self, scene, sample, physics_assets, visual_assets, roles):
        _validate_structural_properties(scene)
        if "physics" in roles:
            validate_physics_device(self.device, scene)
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
        self._has_park = "park" in self.slot_modes.values() if "physics" in roles else False
        self.scene = scene
        self.physics_assets, self.visual_assets = physics_assets, visual_assets
        self.configure_slot_layouts(split_slot_assets(scene, physics_assets))
        self._choices = {}
        self._loaded = {}
        self._unloaded = {}
        self._owner = {slot_entity(slot.name, obj.name): (slot.name, slot_asset_key(slot.name, obj.name))
                       for slot in scene.slots for obj in slot.choices}
        scales, irs = {}, {}
        # Also record choices not currently loaded by a reload slot: portable
        # state and mount lookup use canonical geometry independent of selection.
        for key, handle in physics_assets.items():
            slot, sep, choice = key.partition("/")
            values = sample.values[key] if not sep else sample.values[slot]["choices"][choice]
            factor = self._scale(key, values)
            scales[key] = factor
            irs[key] = scale_ir(handle.ir, factor, preserve_density=True)
        self.record_built_assets(irs, scales)
        self._files = TemporaryDirectory(prefix="unienv-genesis-")
        folder = Path(self._files.name)
        if "render" in roles:
            self._cameras = Cameras(self, scene, sample)
        args = self._cameras.scene_kwargs() if self._cameras else {}
        soft = None
        if scene.deformables:
            soft = SoftScene(self, sample, "physics" in roles)
            args.update(soft.options)
        physics = "physics" in roles
        args = _native_options.scene_options(self, scene, physics, gs, args, soft)
        self._scene = gs.Scene(show_viewer=False, **args)
        if physics:
            self._add_rigid_entities(sample, physics_assets, visual_assets, folder)
        else:
            self._build_visual_only(sample, folder)
        if soft:
            soft.add(self._scene, self._cameras if self._cameras and self._cameras.variants else None, folder)
            self._soft = soft.bindings
        self._soft_scene = soft
        if self._cameras:
            self._add_backdrop(folder)
            self._cameras.add(self._scene)
        if "physics" not in roles:
            self._finish_render_only(sample)

    def _add_rigid_entities(self, sample, physics_assets, visual_assets, folder):
        entities = tuple(self._iter_entities(sample))
        if self.options.get("sap_self_contact"):
            _native_options.validate_sap_ground(entities, physics_assets, eps=gs.EPS)
        for i, (key, spec, values, owner) in enumerate(entities):
            handle = physics_assets[key]
            restitution = _restitution(key, spec)
            ir = _apply_object_restitution(handle.ir, restitution)
            if restitution is not None:
                self.record_built_asset_ir(key, _apply_object_restitution(self.asset_ir(key), restitution))
            visual = visual_assets[key] if self._cameras and self._cameras.variants else None
            scale = self.built_asset_scales[key]
            pose = values.get("base_pose", values.get("pose"))[0]
            fixed = spec.fixed_base if isinstance(spec, RobotSpec) else spec.fixed
            pinned_base = ir.standalone_scene_base if fixed else None
            if pinned_base is not None:
                ir = ir.with_pinned_scene_base()
                self.record_built_asset_ir(key, self.asset_ir(key).with_pinned_scene_base())
            name = slot_entity(owner, spec.name) if owner else key
            native = add_plane(self._scene, name, ir, visual.ir if visual is not None else None,
                               pose, scale, fixed, self.batch_size > 1)
            joint_names = {}
            path = None
            if native is None:
                path = physics_file(handle, visual, folder / f"physics-{i}.urdf", pinned_base=pinned_base)
                for item in handle.loss("urdf+glb").entries:
                    if item.action == "dropped" and item.feature in {"spatial_tendon", "tendon_actuator", "tendon_passive_force", "tendon_equality"}:
                        raise ValueError(f"Genesis {name!r}: {item.item}: {item.detail}")
                morph = gs.morphs.URDF(file=str(path), pos=tuple(pose[:3]), quat=tuple(pose[3:]), fixed=fixed,
                                       align=False, scale=scale, merge_fixed_links=False, default_armature=0.,
                                       batch_fixed_verts=self.batch_size > 1,
                                       visualization=visual is not None,
                                       **mesh_collision_options(ir, self.options.get("mesh_collision", {})))
                sources = source_visuals(path) if visual is not None and "visual" in self._cameras.segmentation.ids else {}
                sampled_friction = {b.target for b in self.physics_plan.override_bindings.get(key, ())
                                    if b.scope == "geom" and b.field == "friction"}
                compensation = gravity_compensation(ir, spec.disable_gravity, name)
                native, joint_names = self._create_native(morph, name, ir, sampled_friction, compensation)
            self._loaded[key] = (native, self.asset_ir(key), joint_names)
            if visual is not None:
                for link in ir.links:
                    source = None if path is None else sources.get(link.name, ())
                    self._cameras.segmentation.bind(native, key, link, source)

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

    def _create_native(self, morph, name, ir, sampled_friction=(), compensation=0.):
        return add_rigid(self._scene, morph, name, ir, sampled_friction, compensation)

    def _build_native_scene(self):
        _native_options.validate_native_sap_ground(self._scene, gs)
        variants = self._cameras.variants if self._cameras else ()
        # Keep Nyx's selected GPU from changing the caller's current device.
        restore_device = torch.cuda.device(self.device) if "nyx" in variants and self.device.type == "cuda" else nullcontext()
        with restore_device:
            if "batch" in variants:
                from ._madrona_cache import madrona_kernel_cache

                with madrona_kernel_cache(self.device):
                    self._scene.build(n_envs=self.batch_size)
            else:
                self._scene.build(n_envs=self.batch_size)

    def compile(self) -> None:
        rng, self._build_rng = self._build_rng, None
        with preserve_rng(rng, initialize_cuda=self.device.type == "cuda"):
            self._compile()

    def _compile(self):
        self._build_native_scene()
        self._record_equality_tuning()
        if self._soft_scene:
            self._soft_scene.finish(self._scene)
        self._rigids = {key: RigidBinding(native, ir, self, joint_names=names, asset_key=key) for key, (native, ir, names) in self._loaded.items()}
        _native_options.observe(self)
        if any("drive" in bind.spring_modes.values() for bind in self._rigids.values()):
            # Build captured the native reset checkpoint before binding the fixed spring
            # targets. Refresh it now, before placement, sampling, or actuator commands.
            self._scene.reset(state=self._scene.get_state())
        self._combined_drives = tuple(bind for bind in self._rigids.values() if bind.force_drives)
        self._valid_contacts = torch.zeros(self.batch_size, dtype=torch.bool, device=self.device)
        self._space, self._index = self._schemas()
        self._property_writers = BodyProperties.bind_writers(self)
        sample, rows = self.sampled_scene(), self._rows(None)
        self._dynamic_properties = dynamic_body_properties(self.scene)
        self._reset_fixed_mass = runtime_body_properties_option(self)
        self._apply_properties(sample, rows, build=True)
        self._place_beams(sample, rows)
        if self._has_park:
            self._parking.bind(self)
        if self._cameras:
            self._cameras.finalize(self._scene)

    def slot_parking_pose(self, slot, choice, nrows):
        p = super().slot_parking_pose(slot, choice, nrows).clone()
        p[:, 2] = _PARK_HEIGHT  # above the half-space of every allowed analytic plane
        return p

    def _park(self, bind, slot, choice, rows, *, capture, pose=None):
        if len(rows):
            pose = self.slot_parking_pose(slot, choice, len(rows)) if pose is None else pose
            bind.freeze(rows, pose, capture=capture)

    def park_slot_choice(self, slot, choice, pose, mask):
        key = slot_asset_key(slot, self.slot_specs[slot].choices[choice].name)
        bind = self._rigids[key]
        rows = self._rows(mask)
        if 0 < len(rows) < self.batch_size:
            self._captures.before_state_write()
        self._park(bind, slot, choice, rows, capture=bind.saved is None, pose=pose)
        self._state_changed(rows)

    def _state_changed(self, rows, *, updates=None):
        if len(rows) == self.batch_size:
            self._valid_contacts.zero_()
        else:
            self._valid_contacts[rows] = False
        for reading in self._checkpoint_readings.values():
            reading.valid = False
        self._cache = None
        if self._cameras and (updates is None or any(data.keys() - f.ACTUATOR_TARGET_FIELDS.values() for data in updates.values())):
            self._cameras.geometry_changed()

    def reset_envs(self, mask: Mask = None) -> None:
        rows = self._rows(mask)
        if len(rows):
            if len(rows) < self.batch_size:
                self._captures.before_state_write()
            self._scene.reset(envs_idx=rows if mask is not None else None)
            for bind in self._rigids.values():
                if bind.last_parked is not None:
                    bind.last_parked[rows] = False
            self._state_changed(rows)

    def bind_deformable_attachments(self, mask=None):
        rows = self._rows(mask)
        if len(rows):
            for bind in self._soft.values():
                bind.attach(rows, self._rigids)

    def _place_beams(self, sample, rows):
        for name, bind in self._soft.items():
            if bind.beam and len(rows):
                bind.beam.place(rows, sample.values[name]["pose"])

    def _validate_reset_sample(self, sample):
        if self._soft_scene:
            self._soft_scene.validate_reset_sample(sample)

    def apply_reset_sample(self, sample, mask=None):
        rows = self._rows(mask)
        self._apply_properties(sample, rows)
        self._place_beams(sample, rows)
        if self._cameras:
            self._cameras.update(sample, rows)

    def _apply_properties(self, sample, rows, *, build=False):
        apply_sampled_properties(self, sample, rows, build=build)
        apply_sampled_overrides(self, sample, rows)

    def read_mount_motion(self, entity, link):
        return motion(self, entity, link)

    def bind_gravity_feedforward(self, entity, ids):
        return self._rigids[entity].bind_gravity_feedforward(entity, ids)

    def bind_joint_effort_reader(self, entity, names):
        return effort(self, entity, names)

    def bind_joint_force_reader(self, entity, names, quantity):
        return joint_force(self, entity, names)

    def bind_tactile_reader(self, entity, link, pose, size, shape, depth):
        return tactile(self, entity, link, pose, size, shape, depth)

    def bind_mount_wrench_reader(self, entity, link):
        return wrench(self, entity, link)

    def step(self) -> float:
        for bind in self._combined_drives:
            bind.apply_combined_forces()
        self._scene.step()
        self._captures.capture(self)
        for reading in self._checkpoint_readings.values():
            reading.valid = False
        self._parking.repin(self)
        self._valid_contacts.fill_(True)
        self._cache = None
        return self.world_timestep

    def _finish_build(self, *, full=True):
        if full and self._parking.bounds is not None:
            self._parking.check(self)
            if self._cameras:
                rows = self._rows(None)
                for name, routes in self.render_plan.routes.items():
                    if routes:
                        pos = self._cameras.transform(name, rows)[..., :3, 3]
                        if not bool((pos.abs().amax(-1) + self._cameras.far(name) < _PARK_ENVELOPE).all()):
                            raise ValueError(f"Genesis camera {name!r} leaves the park visibility safety envelope; use reload")
        if full and "physics" in self.roles and not self.hosted_physics:
            self._prepare_batch_checkpoint()
        return super()._finish_build(full=full)

    def _mounted_camera(self, mount, local, rows):
        entity = mount[0]
        if "physics" in self.roles:
            bind = self._rigids.get(entity)
            if (rows is self._rows(None) and bind is not None and bind.last_parked is None
                    and entity not in self._owner and entity not in self.slot_specs):
                # A dense rigid mount needs only its own canonical link poses.
                poses = (self._cache[entity][f.BODY_POSE] if self._cache is not None else
                         torch.cat(bind.link_pose_columns(bind._body_indices), dim=-1))
                state = {entity: {f.BODY_POSE: poses}}
            else:
                mask = torch.zeros(self.batch_size, dtype=torch.bool, device=self.device)
                mask[rows] = True
                state = self.state(mask=mask)

            def bodies(name, snapshot):
                return self.body_poses(name, snapshot)
        else:
            state, bodies = self._synced_mount_state(entity, rows)

        return mounted_camera_pose(mount, local, state, asset_ir=self.asset_ir, body_poses=bodies,
                                   slots=self.slot_specs, split_slots=self.split_slots,
                                   backend=self.backend, device=self.device)

    def update_scene(self, sample: SceneSample, mask: Mask = None) -> None:
        if self._cameras:
            self._cameras.update(sample, self._rows(mask))

    def output_metadata(self, camera, output, renderer):
        data = dict(self._cameras.metadata[renderer]) if self._cameras is not None else {}
        if output == "normals":
            data.update(invalid="nan", frame="camera")
        return data

    def update_render_lighting(self, sample: SceneSample) -> None:
        if self._cameras:
            self._cameras.update_lighting(sample)

    def draw_debug(self, primitives, mask=None):
        if self._cameras:
            self._cameras.debug_primitives = tuple(primitives)
            self._cameras.debug_rows = frozenset(self.env_ids(mask))

    def render(self, requests: RenderRequests, mask: Mask = None) -> RenderOutputs:
        rows = self._rows(mask)
        return self._cameras.render(requests, rows)
