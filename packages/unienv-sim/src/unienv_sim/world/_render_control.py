"""Renderer-independent runtime state, expressed in the authored rig's physical units."""
from collections.abc import Mapping
from warnings import warn

import numpy as np

from ..errors import UnsupportedError, unsupported
from ..scene.alternatives import as_alternatives
from ..scene.dist import Dist, Fixed
from ..scene.sample import (
    DOME_FIELDS,
    LIGHT_FIELDS,
    SceneSample,
    normalize_pose_rows,
    pose_components,
)
from ..state.arrays import to_numpy
from ._runtime_writes import RuntimeWriteWarning
from .build_report import WORLD_RULES
from .lighting import adapt_light, resolve_backdrop_source

_SHAPES = {"pose": (7,), "color": (3,), "size": (2,)}


def _leaf(tree, path):
    for key in path:
        tree = tree[key]
    return tree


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
    elif field != "rotation" and np.any(a < 0):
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
        self._authored_options = {str(i): o.value for i, o in enumerate(as_alternatives(self.world.scene.lighting).options)}
        self._plans_by_option = {}
        for backend, plans in self._lighting.items():
            for variant, plan in plans.items():
                self._plans_by_option.setdefault(str(plan.selection.index), []).append((backend, variant, plan))

        # These routes retain mutable native resources only for author-declared emitters.
        self._rebuild_lighting = {}
        warned = set()
        for index, plans in self._plans_by_option.items():
            rig = self._authored_options[index]
            for backend, variant, plan in plans:
                if (backend, variant) == ("genesis", "batch"):
                    for light in rig.lights:
                        if not light.runtime_control and self._has_direct(light.name, plan):
                            self._rebuild_lighting[index, "lights", light.name] = "genesis.batch"
                    if rig.dome is not None and not rig.dome.runtime_control and self._draws_dome(plan):
                        self._rebuild_lighting[index, "dome"] = "genesis.batch"
                if ((backend, variant) == ("genesis", "nyx") and rig.dome is not None
                        and not rig.dome.runtime_control and self._draws_dome(plan)):
                    self._rebuild_lighting[index, "dome"] = "genesis.nyx"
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
                elif route == "mjwarp.raytrace" and sky:
                    fields = ("color", "intensity") + (("rotation",) if textured else ())
                    cost = "projects a cubemap and rebuilds the ray context (~0.17 s for textured yaw)"
                if not fields:
                    continue
                if not rig.dome.runtime_control:
                    for field in fields:
                        self._rebuild_lighting[index, "dome", field] = route
                elif route not in warned:
                    warned.add(route)
                    warn(f"{route}: a new dome {', '.join(fields)} {cost}. See the backend’s Sharp bits.",
                         RuntimeWriteWarning, stacklevel=3)

    def _lighting_rebuild_route(self, path):
        return self._rebuild_lighting.get(path[2:]) or self._rebuild_lighting.get(path[2:-1])

    def _require_lighting_mutable(self, path, label):
        if (route := self._lighting_rebuild_route(path)) is not None:
            raise unsupported(WORLD_RULES, "world.runtime_write.lighting", f"lighting/{label}",
                              f"{route}: changing {label} rebuilds renderer resources. Declare runtime_control=True "
                              "on the emitter before building or use a different renderer. See the backend’s Sharp bits.",
                              consumer=route, role="render")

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
        options = [index for index in self._plans_by_option
                   if any(light.name == name for light in self._authored_options[index].lights)]
        if not any(self._has_direct(name, plan) for i in options for _, _, plan in self._plans_by_option[i]):
            raise ValueError(f"No renderer draws light {name!r}")
        return options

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
        sample = self._lighting_sample()
        indices = []
        for index, plans in self._plans_by_option.items():
            if self._authored_options[index].dome is None:
                continue
            for _, _, plan in plans:
                rigs = plan.batch(sample)
                visible = self._draws_dome_background(plan)
                authored_names = {light.name for light in plan.selection.value.lights}
                if any(r.dome is not None or (visible and r.background is not None)
                       or any(light.name not in authored_names for light in r.lights) for r in rigs):
                    indices.append(index)
                    break
        if not indices:
            raise ValueError("No renderer draws a dome")
        self._write_runtime({("_lighting", "options", index, "dome", field): value
                             for index in indices for field, value in values.items()}, self.world.env_ids(mask))

    def render_state(self, mask=None):
        """Snapshot of camera offsets and numeric source lighting fields; each leaf is (N, ...)."""
        self._require_runtime_sample()
        ids = self.world.env_ids(mask)
        source = self.world._scene_values["_lighting"]["options"]
        return {"cameras": {name: self.world._scene_values[name]["pose"][ids].copy() for name in self._cameras},
                "options": {index: {"lights": {name: {k: v[ids].copy() for k, v in fields.items() if k in LIGHT_FIELDS}
                                               for name, fields in option["lights"].items()},
                                    "dome": {k: v[ids].copy() for k, v in option["dome"].items() if k in DOME_FIELDS}}
                            for index, option in source.items()}}

    def validate_render_state(self, snapshot, mask=None):
        """Preflight a recorded render snapshot without changing any runtime values."""
        self._restore_render_state(snapshot, mask, validate_only=True)

    def write_render_state(self, snapshot, mask=None):
        """Restore a snapshot, accepting full or packed rows; never change scene structure."""
        self._restore_render_state(snapshot, mask)

    def _restore_render_state(self, snapshot, mask, *, validate_only=False):
        self._require_runtime_sample()
        if snapshot.keys() - {"cameras", "options"}:
            raise ValueError("Render state keys are cameras and options")
        paths = {(name, "pose"): pose for name, pose in snapshot.get("cameras", {}).items()}

        def flatten(tree, path):
            for key, value in tree.items():
                current = (*path, key)
                if isinstance(value, Mapping):
                    flatten(value, current)
                else:
                    paths[current] = value

        flatten(snapshot.get("options", {}), ("_lighting", "options"))
        self._write_runtime(paths, self.world.env_ids(mask), snapshot=True, validate_only=validate_only)

    @property
    def has_runtime_render_state(self):
        """Whether state recording should include render state, even before the first edit."""
        return (self._runtime_used or any(c.runtime_control for c in self._cameras.values())
                or any((rig.dome is not None and rig.dome.runtime_control) or any(light.runtime_control for light in rig.lights)
                       for rig in self._authored_options.values()))

    def _write_runtime(self, paths, ids, *, snapshot=False, validate_only=False):
        if not paths or not len(ids):
            return
        world = self.world
        tree = world._scene_values
        dist, targets, specs, rebuilds = {}, {}, {}, set()
        for path, value in paths.items():
            field = path[-1]
            if path[0] != "_lighting":
                if len(path) != 2 or path[0] not in self._cameras or field != "pose":
                    raise ValueError(f"Unknown camera pose {'.'.join(path)}")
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
                specs[path] = spec
                if self._lighting_rebuild_route(path) is not None:
                    rebuilds.add(path)
            if snapshot:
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
                if path in rebuilds and not np.array_equal(_leaf(tree, path)[ids], a):
                    self._require_lighting_mutable(path, label)
                if path in specs and (not broadcast or len(ids) != world.batch_size):
                    self._check_shared_lighting(path, label, specs[path], ids, a, snapshot)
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
                for route in self._routes[name].values():
                    if route is not None:
                        self._runtime_dirty.setdefault(self.renderer_for_route(route), set()).add(name)
            else:
                index = path[2]
                for backend, variant, plan in self._plans_by_option.get(index, ()):
                    if (path[3] == "dome" and self._draws_dome(plan)) or (
                        path[3] == "lights" and adapt_light(specs[path], plan.capabilities, lambda _item: None) is not None
                    ):
                        renderer = self.renderer_for_route((backend, variant))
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

    def _check_shared_lighting(self, path, label, spec, ids, rows, snapshot):
        # Full replay of the same broadcast is allowed. For partial snapshots,
        # restoring an unchanged value does not introduce any variation.
        if snapshot and np.array_equal(_leaf(self.world._scene_values, path)[ids], rows):
            return
        for _, _, plan in self._plans_by_option.get(path[2], ()):
            caps = plan.capabilities
            part = path[3]
            if part == "lights":
                if adapt_light(spec, caps, lambda _item: None) is None:
                    continue
                # These are already normalized host rows; no renderer or device queries.
                if (plan.option_rules is not None
                        and (len(ids) != self.world.batch_size or (len(rows) > 1 and np.any(rows != rows[0])))):
                    items = tuple(item for item in plan.option_rules(plan.selection.value, edited_light=spec)
                                  if item.category == "refused")
                    if items:
                        raise UnsupportedError(f"{plan.selection.consumer}: {label}: {items[0].detail}", items=items)
            if part == "dome" and not self._draws_dome(plan):
                continue
            required = [part]
            if part == "dome":
                if self._draws_dome_background(plan) and (path[-1] != "rotation" or spec.texture is not None):
                    required.append("background")
                if spec.texture is not None and "texture" not in caps.dome and "distant" in caps.lights:
                    required.append("lights")  # the extracted key is a direct light
            missing = next((kind for kind in required if kind not in caps.per_env), None)
            if missing is not None:
                raise ValueError(f"{plan.selection.consumer}: {label} does not support per-environment edits "
                                 f"(per_env.{missing})")

    def _preserve_runtime(self, sample, previous):
        # Use the retained values even for an initial distribution that has not
        # been edited yet. Copy into the packed sample passed to both roles.
        for name, c in self._cameras.items():
            if c.runtime_control and name in previous and name in sample.values:
                sample.values[name]["pose"] = previous[name]["pose"][sample.env_ids].copy()
        if "_lighting" in sample.values and "_lighting" in previous:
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
        dirty = set()
        for index, option in sample.values["_lighting"]["options"].items():
            for backend, variant, plan in self._plans_by_option.get(index, ()):
                rig = plan.selection.value
                sources = [(("lights", light.name), light, f"light {light.name!r}", LIGHT_FIELDS)
                           for light in rig.lights
                           if adapt_light(light, plan.capabilities, lambda _item: None) is not None]
                if self._draws_dome(plan):
                    sources.append((("dome",), rig.dome, "dome", DOME_FIELDS))
                for suffix, spec, label, fields in sources:
                    values = _leaf(option, suffix)
                    for field in values.keys() & set(fields):
                        path = ("_lighting", "options", index, *suffix, field)
                        if np.array_equal(_leaf(self.world._scene_values, path)[sample.env_ids], values[field]):
                            continue
                        if len(sample.env_ids) != self.world.batch_size:
                            self._check_shared_lighting(path, label, spec, sample.env_ids, values[field], snapshot=True)
                        dirty.add(self.renderer_for_route((backend, variant)))
        for renderer in dirty:
            self._runtime_dirty.setdefault(renderer, set()).add("_lighting")

    def _runtime_updates(self, renderer):
        dirty = self._runtime_dirty.get(renderer, ())
        lighting = self._lighting_sample() if "_lighting" in dirty else None
        cameras = {name: {"pose": self.world._scene_values[name]["pose"].copy()}
                   for name in dirty if name != "_lighting"}
        return lighting, (SceneSample("reset", np.arange(self.world.batch_size), cameras) if cameras else None)

    def _flush_runtime(self, renderer):
        lighting, cameras = self._runtime_updates(renderer)
        if lighting is not None:
            renderer.update_render_lighting(lighting)
        if cameras is not None:
            renderer.update_scene(cameras)
        self._runtime_dirty.pop(renderer, None)
