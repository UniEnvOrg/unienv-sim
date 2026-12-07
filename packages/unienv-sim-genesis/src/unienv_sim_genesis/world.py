"""Genesis scene lifecycle and UniEnv state routing."""
from contextlib import nullcontext
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import math

import genesis as gs
import numpy as np
import torch

from unienv_interface.backends.pytorch import PyTorchComputeBackend
from unienv_sim.assets._scale import scale_ir
from unienv_sim.assets.ir import Plane
from unienv_sim.scene.dist import Dist, Fixed
from unienv_sim.scene.sample import _mask_ids
from unienv_sim.state import fields as f
from unienv_sim.state.kinematics import mounted_camera_pose
from unienv_sim.state.layout import slot_asset_key, slot_entity, split_slot_assets
from unienv_sim.world import Renderer, SimWorld

from . import _native_options
from ._assets import physics_file
from ._native.plane import add_plane
from ._segmentation import source_visuals
from ._logging import initialize
from ._upstream import is_initialized, reset_masked
from ._render import Cameras
from ._rng import preserve_rng, snapshot_rng
from ._rigid import Rigid, TARGETS
from ._state import StatePacking
from ._park import ParkPlan, _PARK_ENVELOPE, _PARK_HEIGHT
from ._report import WorldReports
from ._render_only import RenderOnly
from .spec import BACKEND, PHYSICS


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


class GenesisWorld(StatePacking, WorldReports, RenderOnly, SimWorld, Renderer):
    """Genesis lifecycle and the fused physics/render facade.

    Binding and role helpers share the package-internal row/array conversions,
    scene, binding tables and sampled asset metadata declared here.
    """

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
        self._parking = ParkPlan()
        self._rigids = {}
        self._visuals = {}
        self._soft = {}
        self._soft_scene = None
        self._index = {}
        self._loaded = {}
        self._unloaded = {}
        self._slots_by_name = {}
        self._choices = {}
        self._owner = {}
        self._built_asset_scales = {}
        self._built_asset_irs = {}
        self._sync_state = {}
        self._sync_rows = None
        self._combined_drives = ()
        self._valid_contacts = None
        self._substeps = 1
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
        self._parking = ParkPlan()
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
            self._add_rigid_entities(sample, physics_assets, visual_assets, folder)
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
            self._finish_render_only()

    def _add_rigid_entities(self, sample, physics_assets, visual_assets, folder):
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
            self._parking.bind(self)
        if self._cameras:
            self._cameras.finalize(self._scene)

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
        self._state_changed(rows)

    def _state_changed(self, rows, *, updates=None):
        self._valid_contacts[rows] = False
        self._cache = None
        if self._cameras and (updates is None or any(data.keys() - TARGETS.values() for data in updates.values())):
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
            self._state_changed(rows)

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
        # Validate external writes before integration, then validate the new
        # poses before repinning can hide a body that escaped its envelope.
        self._parking.check(self)
        for bind in self._combined_drives:
            bind.apply_combined_forces()
        self._scene.step()
        self._parking.check(self)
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
        self._parking.repin(self)
        self._valid_contacts.fill_(True)
        self._cache = None
        return self.world_timestep

    def _mounted_camera(self, mount, local, rows):
        entity = mount[0]
        if "physics" in self.roles:
            mask = torch.zeros(self.batch_size, dtype=torch.bool, device=self.device)
            mask[rows] = True
            state = self.state(mask=mask)

            def bodies(name, snapshot):
                return self.body_poses(name, snapshot)
        else:
            state, bodies = self._synced_mount_state(entity, rows)

        return mounted_camera_pose(mount, local, state, asset_ir=self.asset_ir, body_poses=bodies,
                                   slots=self._slots_by_name, split_slots=self.split_slots,
                                   backend=self.backend, device=self.device)

    def update_scene(self, sample, mask=None):
        if self._cameras:
            self._cameras.update(sample, self._rows(mask))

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
        if self._parking.bounds is not None and len(rows):
            self._parking.check(self)
            for name in requests:
                pose = self._cameras.transform(name, rows)[..., :3, 3]
                if not bool((pose.abs().amax(-1) + self._cameras.far(name) < _PARK_ENVELOPE).all()):
                    raise ValueError(f"Genesis camera {name!r} leaves the park visibility safety envelope; use reload")
        return self._cameras.render(requests, rows)
