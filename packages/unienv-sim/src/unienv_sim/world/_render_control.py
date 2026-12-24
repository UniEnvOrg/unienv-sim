"""Renderer-independent runtime state, expressed in the authored rig's physical units."""
from collections.abc import Mapping
from functools import partial
from warnings import warn

import numpy as np

from ..errors import UnsupportedError, unsupported
from ..scene.alternatives import as_alternatives
from ..scene.dist import Dist, Fixed
from ..scene.sample import (
    DOME_FIELDS,
    LIGHT_FIELDS,
    SceneSample,
    camera_optics_from_row,
    camera_optics_row,
    normalize_pose_rows,
    pose_components,
)
from ..scene.spec import CameraOptics
from ..state.arrays import to_numpy
from . import _stains
from ._routes import require_optics
from ._runtime_writes import RuntimeWriteWarning
from .build_report import WORLD_RULES
from .lighting import _varying_fields, adapt_light, light_kind, resolve_backdrop_source

_SHAPES = {"pose": (7,), "optics": (4,), "color": (3,), "size": (2,)}


def _leaf(tree, path):
    for key in path:
        tree = tree[key]
    return tree


def _ignore_recorded_field(_label):
    # The playback build already established that every value equals native state.
    pass


def _rows(value, field, label, ids, total, *, snapshot=False):
    shape = _SHAPES.get(field, ())
    value = value.value if isinstance(value, Fixed) else value
    if field == "temperature_k" and value is None:
        value = 0.
    a = np.asarray(to_numpy(pose_components(value)), dtype=np.float64)
    broadcast = a.shape == shape
    if broadcast:
        a = np.broadcast_to(a, (len(ids), *shape)).copy()
    elif snapshot and a.shape == (total, *shape):
        a = a[ids]
    elif a.shape != (len(ids), *shape):
        raise ValueError(f"{label} {field}: expected {shape} or {(len(ids), *shape)}, got {a.shape}")
    if not np.isfinite(a).all():
        raise ValueError(f"{label} {field}: values must be finite")
    if field == "pose":
        a = normalize_pose_rows(a, (label, field))
    elif field not in ("rotation", "optics") and np.any(a < 0):
        raise ValueError(f"{label} {field}: values must be nonnegative")
    if field == "cone_angle" and np.any((a <= 0) | (a > 90)):
        raise ValueError(f"{label} cone_angle: expected a half-angle in (0, 90] degrees")
    if field == "cone_softness" and np.any(a > 1):
        raise ValueError(f"{label} cone_softness: expected values in [0, 1]")
    return a, broadcast or (snapshot and (len(a) == 0 or not np.any(a != a[0])))


class RuntimeRenderControl:
    """Shared implementation for the render pipeline's public runtime controls."""

    def _configure_runtime_control(self):
        # Variants can share a backend name but build independent native scenes.
        self._runtime_dirty = {}
        self._runtime_used = False
        self._optics_routes = {name: route for name, outputs in self._routes.items()
                               if (route := outputs.get("rgb"))
                               and self.capabilities[route[0]].for_variant(route[1]).camera_optics}
        self._authored_options = {str(i): o.value for i, o in enumerate(as_alternatives(self.world.scene.lighting).options)}
        self._plans_by_option = {}
        for backend, plans in self._lighting.items():
            for variant, plan in plans.items():
                self._plans_by_option.setdefault(str(plan.selection.index), []).append((backend, variant, plan))

        # These routes retain mutable native resources only for author-declared emitters.
        refusals = {}
        self._runtime_bounds = {}
        warnings = {}
        for index, plans in self._plans_by_option.items():
            rig = self._authored_options[index]
            for backend, variant, plan in plans:
                if (backend, variant) == ("genesis", "batch"):
                    for light in rig.lights:
                        if not light.runtime_control and self._has_direct(light.name, plan):
                            refusals.update({(index, "lights", light.name, f): "genesis.batch" for f in LIGHT_FIELDS})
                    if rig.dome is not None and not rig.dome.runtime_control and self._draws_dome(plan):
                        fields = DOME_FIELDS if rig.dome.texture is not None else ("color", "intensity")
                        refusals.update({(index, "dome", f): "genesis.batch" for f in fields})
                if ((backend, variant) == ("genesis", "nyx") and rig.dome is not None
                        and not rig.dome.runtime_control and self._draws_dome(plan)):
                    fields = DOME_FIELDS if rig.dome.texture is not None else ("color", "intensity")
                    refusals.update({(index, "dome", f): "genesis.nyx" for f in fields})
                route = f"{backend}.{variant}"
                if rig.dome is None or not self._draws_dome(plan):
                    continue
                sky = plan.backdrop_background is None and self._draws_dome_background(plan)
                textured = rig.dome.texture is not None
                fields = ()
                if route == "mujoco.filament":
                    # Filament's native sky shares the IBL intensity, so even an
                    # independent background needs a newly compensated cubemap.
                    has_background = sky or rig.background is not None or plan.backdrop_background is not None
                    fields = ("color",) + (("rotation",) if textured else ()) + (("intensity",) if has_background else ())
                    cost = "builds a new image light or uploads a cubemap (textured yaw costs ~0.21 s at one row)"
                elif route == "mujoco.gl" and sky:
                    fields = ("color", "intensity") + (("rotation",) if textured else ())
                    cost = "projects and uploads a cubemap (textured yaw costs ~0.12 s at one row)"
                elif route in {"mjwarp.raytrace", "mjwarp.optix"} and sky:
                    fields = ("color", "intensity") + (("rotation",) if textured else ())
                    cost = "projects a cubemap and rebuilds the ray context (~0.17 s for textured yaw on raytrace)"
                if not fields:
                    continue
                note = warnings.setdefault(route, (cost, set(), set()))
                if rig.dome.runtime_control:
                    note[1].update(fields)
                else:
                    refusals.update({(index, "dome", field): route for field in fields})
                    note[2].update(_varying_fields(rig.dome, (*fields, "texture")))
        for route, (cost, manual, authored) in warnings.items():
            if manual or authored:
                why = []
                if authored:
                    why.append(f"authored dome {', '.join(sorted(authored))} resampling on masked reload")
                if manual:
                    why.append(f"manual dome {', '.join(sorted(manual))} editing")
                warn(f"{route}: {', and '.join(why)} activates a write that {cost}. "
                     "See the backend’s Sharp bits.", RuntimeWriteWarning, stacklevel=3)
        self._lighting_refusals = {path: partial(self._refuse_lighting_edit, route)
                                   for path, route in refusals.items()}
        self._lighting_snapshot_routes = self._lighting_refusals
        self._lighting_targets = {}
        self._lighting_shared = {}
        self._light_indices = {}
        self._dome_options = []
        for index, plans in self._plans_by_option.items():
            rig = self._authored_options[index]
            if any(self._draws_dome(plan) for _, _, plan in plans):
                self._dome_options.append(index)
            for light in rig.lights:
                self._light_indices.setdefault(light.name, []).append(index)
            for backend, variant, plan in plans:
                caps = plan.capabilities
                renderer = self.renderer_for_route((backend, variant))
                for light in rig.lights:
                    if not self._has_direct(light.name, plan):
                        continue
                    refused = () if plan.option_rules is None else tuple(
                        item for item in plan.option_rules(plan.selection.value, edited_light=light)
                        if item.category == "refused")
                    shared = refused or ("lights" if "lights" not in caps.per_env else None)
                    for field in LIGHT_FIELDS:
                        if not hasattr(light, field):
                            continue
                        self._bind_lighting_target((index, "lights", light.name, field), renderer, plan, shared)
                    for kind, field, lo, hi in caps.light_angle_limits:
                        if kind == light_kind(light):
                            address = (index, "lights", light.name, field)
                            a, b = self._runtime_bounds.get(address, (-float("inf"), float("inf")))
                            self._runtime_bounds[address] = max(a, lo), min(b, hi)
                if self._draws_dome(plan):
                    for field in DOME_FIELDS:
                        if field == "rotation" and rig.dome.texture is None:
                            continue  # A constant sky has no yaw or native update.
                        required = ["dome"]
                        if self._draws_dome_background(plan):
                            required.append("background")
                        if rig.dome.texture is not None and "texture" not in caps.dome and "distant" in caps.lights:
                            required.append("lights")
                        reason = next((kind for kind in required if kind not in caps.per_env), None)
                        self._bind_lighting_target((index, "dome", field), renderer, plan, reason)
                    if rig.dome.texture is not None:
                        self._bind_lighting_target((index, "dome", "texture"), renderer, plan, None)
                if rig.background is not None and plan.backdrop_background is None:
                    for field in ("texture", "rotation", "intensity") if rig.background.texture is not None else ("intensity",):
                        self._bind_lighting_target((index, "background", field), renderer, plan, None)
        drawn_lights = {key[2] for key in self._lighting_targets if key[1] == "lights"}
        self._light_indices = {name: indices for name, indices in self._light_indices.items() if name in drawn_lights}

    def _bind_lighting_target(self, address, renderer, plan, shared):
        self._lighting_targets.setdefault(address, set()).add(renderer)
        if shared:
            self._lighting_shared.setdefault(address, (plan.selection.consumer, shared))

    @staticmethod
    def _refuse_lighting_edit(route, label):
        raise unsupported(WORLD_RULES, "world.runtime_write.lighting", f"lighting/{label}",
                          f"{route}: changing {label} rebuilds renderer resources. Declare runtime_control=True "
                          "on the emitter before building or use a different renderer. See the backend’s Sharp bits.",
                          consumer=route, role="render")

    def _bind_replay_lighting(self, matches):
        """Bind static recording columns to no-op restores at playback build."""
        routes = dict(self._lighting_refusals)
        live = self.world._scene_values["_lighting"]["options"]
        for address, refuse in self._lighting_refusals.items():
            index, part, *suffix = address
            rig = self._authored_options[index]
            spec = rig.dome if part == "dome" else next(light for light in rig.lights if light.name == suffix[0])
            field = suffix[-1]
            if not hasattr(spec, field):
                continue
            same = matches(address, _leaf(live, address))
            if same is None:  # This recording carries no such column.
                continue
            label = "dome" if part == "dome" else f"light {suffix[0]!r}"
            # Refuse authored variation on a paid restore route that was not
            # enabled. Masked *sampling* remains a separate build-bound path.
            if not same or _varying_fields(spec, (field,)):
                refuse(f"{label} {field}")
            routes[address] = _ignore_recorded_field
        self._lighting_snapshot_routes = routes

    def _require_runtime_sample(self):
        if not self.world._compiled:
            raise RuntimeError("Build the world before reading or writing runtime render state")

    def set_camera_pose(self, name, pose, mask=None):
        """Set a (7,) pose or (n, 7) packed poses. Mounted cameras take a local offset."""
        self._require_runtime_sample()
        if name not in self._cameras:
            raise KeyError(f"Unknown camera {name!r}")
        self._write_runtime({(name, "pose"): pose}, self.world.env_ids(mask))

    def camera_pose(self, name, mask=None):
        """Copy the current world pose or mount-local offset, in selected environment order."""
        self._require_runtime_sample()
        if name not in self._cameras:
            raise KeyError(f"Unknown camera {name!r}")
        return self.world._scene_values[name]["pose"][self.world.env_ids(mask)].copy()

    def camera_optics(self, name):
        """Current overrides, with None for scene exposure or a sharp image."""
        self._require_runtime_sample()
        if name not in self._cameras:
            raise KeyError(f"Unknown camera {name!r}")
        if name not in self._optics_routes:
            return CameraOptics()
        return camera_optics_from_row(self.world._scene_values[name]["optics"][0])

    def set_camera_optics(self, name, *, exposure_ev100=..., f_stop=..., focus_distance=...):
        """Edit all rows. Omitted fields stay unchanged; None clears an override."""
        current = self.camera_optics(name)
        optics = CameraOptics(current.exposure_ev100 if exposure_ev100 is ... else exposure_ev100,
                              current.f_stop if f_stop is ... else f_stop,
                              current.focus_distance if focus_distance is ... else focus_distance)
        self._write_runtime({(name, "optics"): camera_optics_row(optics)}, self.world.env_ids(None))

    def _has_direct(self, name, plan):
        # A light currently below the row's capacity cut can still be edited;
        # changing its brightness or pose can make it a winner next frame.
        source = next((light for light in plan.selection.value.lights if light.name == name), None)
        return source is not None and adapt_light(source, plan.capabilities, lambda _item: None) is not None

    def _lighting_sample(self):
        rows = np.arange(self.world.batch_size)
        # Native adapters read this tree, never retain or mutate its leaves.
        return SceneSample("build", rows, {"_lighting": self.world._scene_values["_lighting"]})

    def _light_options(self, name):
        try:
            return self._light_indices[name]
        except KeyError as exc:
            raise ValueError(f"No renderer draws light {name!r}") from exc

    def light(self, name):
        """Copy current source values. If options disagree, return a map keyed by option index."""
        self._require_runtime_sample()
        options = self.world._scene_values["_lighting"]["options"]
        values = {index: {k: v.copy() for k, v in options[index]["lights"][name].items()}
                  for index in self._light_options(name)}
        first = next(iter(values.values()))
        if all(v.keys() == first.keys() and all(np.array_equal(v[k], first[k]) for k in v) for v in values.values()):
            return first
        return values

    def set_light(self, name, *, mask=None, **values):
        """Edit a named source light (lux for distant, lumens for local emitters)."""
        self._require_runtime_sample()
        indices = self._light_options(name)
        self._write_runtime({("_lighting", "options", index, "lights", name, field): value
                             for index in indices for field, value in values.items()}, self.world.env_ids(mask))

    def set_dome(self, *, mask=None, **values):
        """Edit intensity in nits/texel, rotation about +Z in radians, and linear RGB tint."""
        self._require_runtime_sample()
        indices = self._dome_options
        if not indices:
            raise ValueError("No renderer draws a dome")
        self._write_runtime({("_lighting", "options", index, "dome", field): value
                             for index in indices for field, value in values.items()}, self.world.env_ids(mask))

    def render_state(self, mask=None):
        """Snapshot of stain masks, camera poses, optics and lighting; each leaf is (N, ...)."""
        self._require_runtime_sample()
        ids = self.world.env_ids(mask)
        source = self.world._scene_values["_lighting"]["options"]
        optics = {name: self.world._scene_values[name]["optics"][ids].copy() for name in self._optics_routes}
        return {**_stains.snapshot(self.world, ids), **({"optics": optics} if optics else {}),
                "cameras": {name: self.world._scene_values[name]["pose"][ids].copy() for name in self._cameras},
                "options": {index: {"lights": {name: {k: v[ids].copy() for k, v in fields.items() if k in LIGHT_FIELDS
                                                        and (index, "lights", name, k) not in self._lighting_refusals}
                                               for name, fields in option["lights"].items()},
                                    "dome": {k: v[ids].copy() for k, v in option["dome"].items() if k in DOME_FIELDS
                                             and (index, "dome", k) not in self._lighting_refusals}}
                            for index, option in source.items()}}

    def validate_render_state(self, snapshot, mask=None):
        """Preflight a recorded render snapshot without changing any runtime values."""
        self._restore_render_state(snapshot, mask, validate_only=True)

    def write_render_state(self, snapshot, mask=None):
        """Restore a snapshot, accepting full or packed rows; never change scene structure."""
        self._restore_render_state(snapshot, mask)

    def _restore_render_state(self, snapshot, mask, *, validate_only=False):
        self._require_runtime_sample()
        ids = self.world.env_ids(mask)
        stains = snapshot.keys() - {"cameras", "options", "optics"}
        masks = _stains.prepare_masks(self.world, {k: snapshot[k] for k in stains}, ids)
        paths = {(name, "pose"): pose for name, pose in snapshot.get("cameras", {}).items()}
        paths.update({(name, "optics"): row for name, row in snapshot.get("optics", {}).items()
                      if name not in self._routes or "rgb" in self._routes[name]})

        def flatten(tree, path):
            for key, value in tree.items():
                current = (*path, key)
                if isinstance(value, Mapping):
                    flatten(value, current)
                else:
                    paths[current] = value

        flatten(snapshot.get("options", {}), ("_lighting", "options"))
        self._write_runtime(paths, ids, snapshot=True, validate_only=validate_only)
        if not validate_only:
            _stains.restore_masks(self.world, masks, ids)

    @property
    def has_runtime_render_state(self):
        """Whether state recording should include render state, even before the first edit."""
        return (bool(self.world.scene.stains) or self._runtime_used
                or any(c.runtime_control or c.optics is not None for c in self._cameras.values())
                or any((rig.dome is not None and rig.dome.runtime_control) or any(light.runtime_control for light in rig.lights)
                       for rig in self._authored_options.values()))

    def _write_runtime(self, paths, ids, *, snapshot=False, validate_only=False):
        if not paths or not len(ids):
            return
        world = self.world
        tree = world._scene_values
        dist, targets = {}, {}
        routes = self._lighting_snapshot_routes if snapshot else self._lighting_refusals
        for path, value in paths.items():
            field = path[-1]
            if path[0] != "_lighting":
                if len(path) != 2 or path[0] not in self._cameras or field not in ("pose", "optics"):
                    raise ValueError(f"Unknown camera {field} {'.'.join(path)}")
                label = f"camera {path[0]!r}"
                stream = ("camera", *path)
            else:
                if path[:2] != ("_lighting", "options") or len(path) < 5 or path[2] not in self._authored_options:
                    raise ValueError(f"Invalid render state path {'.'.join(path)}")
                rig = self._authored_options[path[2]]
                if len(path) == 6 and path[3] == "lights" and field in LIGHT_FIELDS:
                    spec = next((light for light in rig.lights if light.name == path[4]), None)
                    label = f"light {path[4]!r}"
                    stream = ("light", path[4], field)
                elif len(path) == 5 and path[3] == "dome" and field in DOME_FIELDS:
                    spec, label, stream = rig.dome, "dome", ("dome", field)
                else:
                    raise ValueError(f"Not a runtime lighting field: {'.'.join(path)}")
                if spec is None or not hasattr(spec, field):
                    raise ValueError(f"{label} has no field {field!r} in lighting option index {path[2]}")
                if (route := routes.get(path[2:])) is not None:
                    route(label)  # Build-bound refusal or constant replay no-op.
                    continue
            if snapshot and field != "optics":
                try:
                    _leaf(tree, path)
                except KeyError as exc:
                    raise ValueError(f"Recorded render field {'.'.join(map(str, path))} has no target value") from exc
            targets[path] = label, stream
            if isinstance(value, Dist) and not isinstance(value, Fixed):
                dist[stream] = value

        def validate(draws):
            edits = {}
            for path, (label, stream) in targets.items():
                a, broadcast = _rows(draws.get(stream, paths[path]), path[-1], label, ids, world.batch_size,
                                     snapshot=snapshot)
                if path[-1] == "optics":
                    name = path[0]
                    if not broadcast or (len(ids) != world.batch_size and name in self._optics_routes
                                         and not np.array_equal(_leaf(tree, path)[ids], a)):
                        raise ValueError(f"{label} optics are shared across environments")
                    require_optics(name, camera_optics_from_row(a[0]), self._routes[name].get("rgb"), self.capabilities)
                    if name not in self._optics_routes:
                        continue  # Default optics on a different replay renderer.
                if (bounds := self._runtime_bounds.get(path[2:])) is not None:
                    lo, hi = bounds
                    if np.any((a < lo) | (a > hi)):
                        raise ValueError(f"{label} {path[-1]} is outside the native range [{lo:g}, {hi:g}]")
                shared = self._lighting_shared.get(path[2:])
                if shared is not None and (not broadcast or len(ids) != world.batch_size):
                    if not snapshot or not np.array_equal(_leaf(tree, path)[ids], a):
                        self._refuse_partial_lighting(label, *shared)
                edits[path] = a
            return edits

        if validate_only:
            if dist:
                raise ValueError("A recorded snapshot must contain concrete render values")
            validate({})
            return
        edits = world.sampler.draw_render_values(dist, ids, validate) if dist else validate({})
        for path, value in edits.items():
            owner = _leaf(tree, path[:-1])
            current = np.asarray(owner[path[-1]], dtype=np.float64).copy()
            if np.array_equal(current[ids], value):
                continue
            current[ids] = value
            owner[path[-1]] = current
            if path[0] != "_lighting":
                name = path[0]
                routes = (self._optics_routes[name],) if path[-1] == "optics" else self._routes[name].values()
                for route in routes:
                    if route is not None:
                        self._runtime_dirty.setdefault(self.renderer_for_route(route), set()).add(name)
            else:
                for renderer in self._lighting_targets.get(path[2:], ()):
                    self._runtime_dirty.setdefault(renderer, set()).add("_lighting")
        self._runtime_used = True

    @staticmethod
    def _draws_dome(plan):
        rig, caps = plan.selection.value, plan.capabilities
        dome = rig.dome
        if dome is None:
            return False
        kind = "uniform" if dome.texture is None else "texture"
        return (kind in caps.dome or (kind == "texture" and ("uniform" in caps.dome or "distant" in caps.lights))
                or RuntimeRenderControl._draws_dome_background(plan))

    @staticmethod
    def _draws_dome_background(plan):
        rig, caps = plan.selection.value, plan.capabilities
        sky = resolve_backdrop_source(rig, caps) if rig.background is None else None
        return sky is not None and ("color" in caps.background or (sky.texture is not None and "texture" in caps.background))

    @staticmethod
    def _refuse_partial_lighting(label, consumer, shared):
        if isinstance(shared, tuple):
            raise UnsupportedError(f"{consumer}: {label}: {shared[0].detail}", items=shared)
        raise ValueError(f"{consumer}: {label} does not support per-environment edits (per_env.{shared})")

    def _preserve_runtime(self, sample, previous):
        # Use the retained values even for an initial distribution that has not
        # been edited yet. Copy into the packed sample passed to both roles.
        for name, c in self._cameras.items():
            if name in self._optics_routes and name in sample.values:
                if name in previous and (c.runtime_control or len(sample.env_ids) != self.world.batch_size):
                    rows = previous[name]["optics"][sample.env_ids]
                else:
                    rows = np.tile(camera_optics_row(c.optics), (len(sample.env_ids), 1))
                sample.values[name]["optics"] = rows
            if c.runtime_control and name in previous and name in sample.values:
                sample.values[name]["pose"] = previous[name]["pose"][sample.env_ids].copy()
        if "_lighting" in sample.values and "_lighting" in previous:
            if sample.phase == "reload" and len(sample.env_ids) != self.world.batch_size:
                old_options = previous["_lighting"]["options"]
                options = sample.values["_lighting"]["options"]
                # A fixed shared source may have been edited on all rows. A
                # masked reload cannot restore just part of that global value.
                for address in self._lighting_shared:
                    _leaf(options, address[:-1])[address[-1]] = _leaf(old_options, address)[sample.env_ids].copy()
            for index, rig in self._authored_options.items():
                current = sample.values["_lighting"]["options"][index]
                old = previous["_lighting"]["options"][index]
                for light in rig.lights:
                    if light.runtime_control:
                        current["lights"][light.name] = {k: v[sample.env_ids].copy() for k, v in old["lights"][light.name].items()}
                if rig.dome is not None and rig.dome.runtime_control:
                    for k in DOME_FIELDS:
                        current["dome"][k] = old["dome"][k][sample.env_ids].copy()

    def _resampled_lighting(self, sample):
        """Synchronize lighting after a masked reload, including fixed spec values."""
        if sample.phase != "reload" or "_lighting" not in sample.values:
            return
        # Composition already validated distribution support and bound the
        # consumers. Only queue writes for the fields that changed.
        live = self.world._scene_values["_lighting"]["options"]
        drawn = sample.values["_lighting"]["options"]
        for address, renderers in self._lighting_targets.items():
            if not np.array_equal(_leaf(live, address)[sample.env_ids], _leaf(drawn, address)):
                for renderer in renderers:
                    self._runtime_dirty.setdefault(renderer, set()).add("_lighting")

    def _runtime_updates(self, renderer):
        dirty = self._runtime_dirty.get(renderer, ())
        lighting = self._lighting_sample() if "_lighting" in dirty else None
        cameras = {name: {k: v.copy() for k, v in self.world._scene_values[name].items()}
                   for name in dirty if name in self._cameras}
        # Use the existing scene-edit packet: split and hosted render_synced
        # stage it once before sync, including when images are chunked.
        for name in dirty:
            if name in self.world._stain_masks:
                cameras[name] = {"mask": to_numpy(self.world._stain_masks[name]).copy()}
        return lighting, (SceneSample("reset", np.arange(self.world.batch_size), cameras) if cameras else None)

    def _flush_runtime(self, renderer):
        lighting, cameras = self._runtime_updates(renderer)
        if lighting is not None:
            renderer.update_render_lighting(lighting)
        if cameras is not None:
            renderer.update_scene(cameras)
        self._runtime_dirty.pop(renderer, None)
