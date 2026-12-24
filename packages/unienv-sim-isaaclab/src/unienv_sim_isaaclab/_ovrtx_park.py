"""Keep offstage physics transforms out of OVRTX's partition bounds."""
import torch
import warp as wp

from ._visual_mirror import ENV0


@wp.struct
class _Choice:
    rows: wp.array[int]


@wp.kernel
def _hide(matrices: wp.array[wp.mat44d], owners: wp.array[wp.vec3i], choices: wp.array[_Choice]):
    i = wp.tid()
    owner = owners[i]
    if choices[owner[0]].rows[owner[2]] != owner[1]:
        # An invertible sub-pixel copy below the scene. Never edit SDP's
        # shared publication: physics and other renderers still consume it.
        m = wp.mat44d()
        for axis in range(3):
            m[axis, axis] = wp.float64(1.e-8)
        m[3, 2] = wp.float64(-32.)
        m[3, 3] = wp.float64(1.)
        matrices[i] = m


def _entities(world):
    if "physics" in world.roles:
        return {f"Entity{i}": name for i, name in enumerate(world._entries)}
    return {obj.cfg.prim_path.rsplit("/", 1)[1]: name for (name, _), obj in world._mirror.visuals.items()}


class ParkVisuals:
    """Republish only slot links after Lab's transform update, before ray tracing."""

    def __init__(self, world, slots, capture):
        from isaaclab.scene_data import SceneDataFormat
        from ovrtx import PrimMode, Semantic
        from pxr import Gf, UsdGeom

        self.mirror = None if "physics" in world.roles else world._mirror
        self.previous = None
        self.timestamp = None
        self.rows = {s: world._choices[s] if self.mirror is None else
                     torch.full((world.batch_size,), -1, dtype=torch.int32, device=world.device) for s in slots}
        arrays = []
        for rows in self.rows.values():
            item = _Choice()
            item.rows = wp.from_torch(rows)
            arrays.append(item)
        self.choices = wp.array(arrays, dtype=_Choice, device=world.device)
        self.provider = world.native.get_scene_data_provider()
        entities = _entities(world)
        paths, owners, scales = [], [], []
        cache, scale = UsdGeom.XformCache(), {}
        for path in self.provider.backend.transform_paths:
            row, _, suffix = path.removeprefix("/World/envs/env_").partition("/")
            source = world._slot_sources.get(entities.get(suffix.partition("/")[0]))
            if source is None or source[0] not in slots:
                continue
            paths.append(path)
            owners.append((slots.index(source[0]), source[1], int(row)))
            # Like Lab, preserve the scale of the authored link. The native
            # clone paths needn't exist on the USD stage; query env_0 once.
            if suffix not in scale:
                prim = world.native.stage.GetPrimAtPath(f"{ENV0}/{suffix}")
                scale[suffix] = tuple(Gf.Transform(cache.GetLocalToWorldTransform(prim)).GetScale())
            scales.append(scale[suffix])
        self.mapping = self.provider.create_mapping(paths)
        self.owners = wp.array(owners, dtype=wp.vec3i, device=world.device)
        self.scales = wp.array(scales, dtype=wp.vec3, device=world.device)
        self.output = SceneDataFormat.TransposedMatrix44d()
        self.binding = capture.ovrtx_renderer.bind_attribute(
            paths, "omni:xform", semantic=Semantic.XFORM_MAT4x4, prim_mode=PrimMode.EXISTING_ONLY)
        self.renderer = world.native.get_or_create_backend(capture.configs[0][1].renderer_cfg)
        self.renderer.geometry_callbacks[self] = self

    def __call__(self, renderer):
        from ovrtx import DataAccess

        timestamp = self.provider.backend.transforms_timestamp
        if timestamp == self.timestamp:
            return
        if self.mirror is not None and self.mirror.choices is not self.previous:
            for slot, choices in self.mirror.choices.items():
                self.rows[slot][self.mirror.rows] = choices
            self.previous = self.mirror.choices
        if self.provider.get_transforms(self.output, mapping=self.mapping, count=len(self.owners),
                                        allow_passthrough=False, scales=self.scales):
            device = self.owners.device
            wp.launch(_hide, len(self.owners), [self.output.matrices, self.owners, self.choices], device=device)
            # Even with async rendering, write() waits for consumption; only GPU access is ASYNC.
            self.binding.write(self.output.matrices, data_access=DataAccess.ASYNC,
                               cuda_stream=wp.get_stream(device).cuda_stream or 1)
            self.timestamp = timestamp

    def close(self):
        self.renderer.geometry_callbacks.pop(self)
        self.binding.unbind()


class EscapeCheck:
    """Debug only: a distant link can degrade projection for the whole partition."""

    def __init__(self, world):
        from isaaclab.scene_data import SceneDataFormat

        self.provider = world.native.get_scene_data_provider()
        self.poses = SceneDataFormat.Vec3_Quat()
        entities, rows, self.names = _entities(world), [], []
        for path in self.provider.backend.transform_paths:
            row, _, suffix = path.removeprefix("/World/envs/env_").partition("/")
            rows.append(int(row) if row.isdecimal() else 0)
            self.names.append(entities.get(suffix.partition("/")[0], path))
        self.origins = world._origins[rows]
        self.warned = False

    def observe(self, park):
        import warnings

        if self.warned or not self.provider.get_transforms(self.poses):
            return
        far = torch.linalg.vector_norm(wp.to_torch(self.poses.positions) - self.origins, dim=1) > 10_000
        if park is not None:
            slots, choices, rows = wp.to_torch(park.owners).unbind(1)
            active = torch.stack(list(park.rows.values()))[slots, rows] == choices
            if park.mapping is not None:
                mapping = wp.to_torch(park.mapping)
                active = (mapping < 0) | active[mapping]
            far &= active
        hits = torch.nonzero(far).flatten().tolist()
        if hits:
            self.warned = True
            warnings.warn(f"OVRTX: {self.names[hits[0]]!r} is over 10 km from its environment origin; "
                          "even nearby objects may be drawn inaccurately.", RuntimeWarning, stacklevel=3)
