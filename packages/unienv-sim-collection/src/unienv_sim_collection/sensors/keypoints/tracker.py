"""Link binding followed by device-resident rigid tracking."""
from math import isfinite

import numpy as np
from unienv_interface.space import BinarySpace
from unienv_interface.space.space_utils.metadata_utils import metadata
from unienv_sim.errors import unsupported
from unienv_sim.nodes.generic import GenericNode
from unienv_sim.scene.parity import ParityRule, ParityRules
from unienv_sim.state import fields as f
from unienv_sim.state.arrays import to_numpy
from unienv_sim.state.kinematics import compose_pose
from unienv_sim.state.layout import slot_asset_key
from unienv_sim.state.links import LinkCatalog

from ...state import _bound_bodies
from .bindings import KeypointBindings, link_ids
from .proposers import ProposalContext, UniformPixelProposer, call_proposer
from .visibility import (
    inverse_transform,
    map_labels,
    project_keypoints,
    transform,
    unproject,
    update_keypoints,
)

_OUTPUTS = ("depth", "seg_link")
_RULES = ParityRules("keypoint", (
    ParityRule("keypoint.camera_outputs", "keypoint.depth_and_link", "refused", "require the requested camera outputs"),
    ParityRule("keypoint.runtime_camera", "keypoint.camera_pose", "refused", "require a device-readable camera pose"),
))


class KeypointTrackerNode(GenericNode):
    """Track world-space points on named rigid entities or object slots.

    ``seed='camera'`` samples on reset. ``'anchors'`` restores the latest
    explicit set_anchors values in reset rows (initially unbound); ``'none'``
    clears those rows. Loading a snapshot or proposing never edits that template.

    ``proposer(depth, seg_link, eligible, uniform, *, max_points, backend)``
    receives packed images for selected rows and independent C3 uniform draws.
    Optionally accept ``context=`` (ProposalContext). Return integer row-major
    pixel indices shaped (rows, max_points); -1 means unused. The default
    samples eligible pixels uniformly without replacement.

    Observations always contain points_world, link_ids and valid. Unless
    visibility is 'none' (implicit without a camera), also return points_2d
    and visibility. Occlusion never invalidates a binding.
    """

    after_reload_priorities = frozenset({-100})
    after_reset_priorities = frozenset({-100})
    post_environment_step_priorities = frozenset({-50})

    def __init__(self, world, name, camera, *, proposer=None, max_points, entities, depth_tolerance=.02,
                 seed="camera", visibility="seg_depth"):
        super().__init__(world, name)
        self._camera_name = camera
        self._entities = (entities,) if isinstance(entities, str) else tuple(dict.fromkeys(entities))
        self._proposer = UniformPixelProposer() if proposer is None else proposer
        if type(max_points) is not int or max_points < 1 or not self._entities or not callable(self._proposer):
            raise ValueError("Keypoint tracking needs a positive point budget, rigid entities and a callable proposer")
        if not isfinite(depth_tolerance) or depth_tolerance < 0:
            raise ValueError("Depth tolerance must be finite and nonnegative")
        if seed not in ("camera", "anchors", "none") or (seed == "camera" and camera is None):
            raise ValueError("Expected seed='camera' (requires a camera), 'anchors' or 'none'")
        if visibility not in ("seg_depth", "depth", "none"):
            raise ValueError("Expected visibility='seg_depth', 'depth' or 'none'")
        self._seed = seed
        self._visibility = visibility if camera is not None else "none"
        self._outputs = {"none": (), "depth": ("depth",), "seg_depth": _OUTPUTS}[self._visibility]
        self._count, self._tolerance = max_points, depth_tolerance

    def _refuse(self, rule, message):
        raise unsupported(_RULES, rule, f"camera/{self._camera_name}", message, role="render", subject=self._camera_name)

    def _bind_camera(self):
        camera, world, xp = self._camera, self.world, self.backend
        if camera.mount is None:
            return lambda state, poses, offset: offset
        entity, name = camera.mount
        self._add_reader(entity)
        slot = world.slot_specs.get(entity)
        assets = (tuple(world.asset_ir(slot_asset_key(entity, choice.name)) for choice in slot.choices)
                  if slot is not None and entity not in world.split_slots else (world.asset_ir(entity),))
        frames = []
        for asset in assets:
            frame = next((x for x in asset.frames if x.name == name), None)
            link = name if frame is None else frame.link
            index = next(i for i, x in enumerate(asset.links) if x.name == link)
            frames.append((index, None if frame is None else self._array((*frame.origin.position, *frame.origin.quat), xp.float32)))

        def pose(state, poses, offset):
            def on_asset(binding):
                col, local = binding
                parent = poses[entity][:, col]
                return parent if local is None else compose_pose(parent, local, xp)

            mount = on_asset(frames[0])
            for i, binding in enumerate(frames[1:], 1):
                mount = xp.where((state[entity][f.SLOT_CHOICE] == i)[:, None], on_asset(binding), mount)
            return compose_pose(mount, offset, xp)

        return pose

    def _add_reader(self, name):
        if name not in self._readers:
            space = self.world.state_space[name][f.ROOT_POSE]
            self._readers[name] = _bound_bodies(self.world, name, None, space.dtype)

    def _bind_view(self):
        world, xp = self.world, self.backend
        self._pipeline = world.render_pipeline
        self._camera = next((c for c in world.scene.cameras if c.name == self._camera_name), None)
        if self._camera is None:
            raise ValueError(f"Unknown camera {self._camera_name!r}")
        required = _OUTPUTS if self._seed == "camera" else self._outputs
        if any(key not in self._camera.outputs for key in required):
            self._refuse("keypoint.camera_outputs", f"Keypoint tracking requires outputs {required}")
        if self._camera.runtime_control:
            self._refuse("keypoint.runtime_camera", "Tracked camera offsets cannot be runtime-controlled")
        self._camera_pose = self._bind_camera()
        self._offset = xp.zeros((world.batch_size, 7), dtype=xp.float32, device=self.device)
        self._lookup = None
        if all(key in self._camera.outputs for key in _OUTPUTS):
            labels = self._pipeline.segmentation_labels(self._camera_name, "link")
            self._lookup = self._array(self.catalog.seg_lookup(labels), xp.int32)
            rows = np.arange(world.batch_size)
            for key in _OUTPUTS:
                info = self._pipeline.output_metadata(self._camera_name, key, include_runtime=False)
                rows = np.intersect1d(rows, info["render_env_ids"])
            if not len(rows) and required == _OUTPUTS:
                self._refuse("keypoint.camera_outputs", "No environment rows have both depth and seg_link")
            self._renderable = np.zeros(world.batch_size, dtype=bool)
            self._renderable[rows] = True

    def _bind(self):
        world, xp = self.world, self.backend
        self.catalog = LinkCatalog.from_world(world, self._entities)
        self._readers = {}
        for group in self.catalog.groups:
            self._add_reader(group.state_key)
        if self._camera_name is not None:
            self._bind_view()
        p, n, dev = self._count, world.batch_size, self.device
        self._draws = np.zeros(n, dtype=np.int64)
        self._phases = np.full(n, "build", dtype=object)
        self._empty = KeypointBindings(xp.zeros((n, p), dtype=xp.int32, device=dev),
                                       xp.zeros((n, p, 3), dtype=xp.float32, device=dev), self.catalog.keys)
        self._current = self._empty
        if not hasattr(self, "_anchors"):
            self._anchors = self._empty
        spaces = {
            "points_world": self._box((p, 3), xp.float32, meta=metadata("keypoints", units="m", frame="world")),
            "link_ids": self._box((p,), xp.int32, low=0, high=len(self.catalog.keys) - 1, meta=metadata("link_ids")),
            "valid": BinarySpace(xp, (n, p), device=dev, metadata=metadata("valid")),
        }
        if self._outputs:
            spaces.update({
                "points_2d": self._box((p, 2), xp.float32, meta=metadata("keypoints", units="pixel", source=self._camera_name)),
                "visibility": BinarySpace(xp, (n, p), device=dev, metadata=metadata("visibility")),
            })
        self.observation_space = self._dict(spaces)

    def _geometry(self, state, offset=None):
        xp = self.backend
        poses = {name: xp.astype(read(state[name]), xp.float32, copy=False) for name, read in self._readers.items()}
        camera = None if offset is None else self._camera_pose(state, poses, offset)
        return camera, *self.catalog.pose_table(self.world, state, bodies=poses)

    @property
    def bindings(self):
        """Return an independent snapshot on the tracking device."""
        xp, b = self.backend, self._current
        return KeypointBindings(xp.astype(b.link, xp.int32, copy=True), xp.astype(b.local, xp.float32, copy=True), b.keys)

    def _selection(self, mask, points):
        selected = self.world.env_ids(mask)
        if points is None:
            return selected, None
        points = to_numpy(points)
        if points.dtype != np.bool_ or points.shape != self._current.link.shape:
            raise ValueError(f"Expected a boolean points mask of shape {self._current.link.shape}")
        return selected[points[selected].any(axis=1)], points

    def _replace(self, dest, rows, points, link, local):
        xp = self.backend
        if points is not None:
            link = xp.where(points, link, dest.link[rows])
            local = xp.where(points[..., None], local, dest.local[rows])
        return KeypointBindings(xp.at(dest.link)[rows].set(link, copy=True),
                                xp.at(dest.local)[rows].set(local, copy=True), dest.keys)

    def _assign(self, links, local, mask, points, *, keys=None, remember=False):
        selected, points = self._selection(mask, points)
        if not len(selected):
            return
        xp = self.backend
        shape = self._current.link.shape
        names = np.broadcast_to(to_numpy(links), shape)[selected]
        xyz = np.broadcast_to(to_numpy(local), (*shape, 3))[selected].astype(np.float32)
        keep = None if points is None else points[selected]
        if keep is not None:
            names = np.where(keep, names, 0 if names.dtype.kind in "iu" else "")
            xyz[~keep] = 0
        if names.dtype.kind in "iu":
            table = self.catalog.keys if keys is None else keys
            if np.any((names < 0) | (names >= len(table))):
                raise ValueError("Invalid catalogue link ID")
            ids = names if table == self.catalog.keys else link_ids(np.asarray(table)[names], self.catalog.keys)
        else:
            ids = link_ids(names, self.catalog.keys)
        xyz[ids == 0] = 0
        if not np.isfinite(xyz).all():
            raise ValueError("Anchor coordinates must be finite")
        args = (self._array(selected, xp.default_index_dtype), None if keep is None else self._array(keep, xp.bool),
                self._array(ids, xp.int32), self._array(xyz, xp.float32))
        self._current = self._replace(self._current, *args)
        if remember:
            self._anchors = self._replace(self._anchors, *args)

    def set_anchors(self, links, local, mask=None, points=None):
        """Set canonical names or IDs and local XYZ broadcastable to (n,P) and (n,P,3)."""
        self._assign(links, local, mask, points, remember=True)

    def load_bindings(self, b, mask=None, points=None):
        """Restore a snapshot by name without changing the explicit anchor template."""
        self._assign(b.link, b.local, mask, points, keys=b.keys)

    def _scores(self, shape, selected, use, phase):
        sampler, scope = self.world.sampler, f"{self.name}.pixels"
        if phase is not None:
            return sampler.uniform(scope, shape, use, phase=phase)
        # Uniform draws repeat within an episode. Give each explicit proposal
        # its own scope per row, not per call (masks may interleave arbitrarily).
        counts, phases = self._draws[selected], self._phases[selected]
        scores = np.empty((len(selected), *shape), dtype=np.float32)
        for stream, count in dict.fromkeys(zip(phases, counts, strict=True)):
            group = (phases == stream) & (counts == count)
            mask = np.zeros_like(use)
            mask[selected[group]] = True
            scores[group] = sampler.uniform(f"{scope}.proposal.{count}", shape, mask, phase=stream)
        return scores

    def propose(self, mask=None, points=None, proposer=None):
        """Render once for selected rows, replacing only the selected point slots."""
        self._propose(mask, points, proposer, phase=None)

    def _propose(self, mask, points, proposer, phase):
        world, xp = self.world, self.backend
        if self._camera_name is None or self._lookup is None:
            raise ValueError("Camera proposals require depth and seg_link")
        selected, points = self._selection(mask, points)
        selected = selected[self._renderable[selected]]
        if not len(selected):
            return
        use = np.zeros(world.batch_size, dtype=bool)
        use[selected] = True
        rows = self._array(selected, xp.default_index_dtype)
        packed = xp.arange(len(selected), dtype=xp.default_index_dtype, device=self.device)[:, None]
        self._pipeline.schedule(self._camera_name, _OUTPUTS, use)
        frame = self._pipeline.observation(self._camera_name, _OUTPUTS)
        depth, seg = (frame[k][rows] for k in _OUTPUTS)
        offset = self._array(self._pipeline.camera_pose(self._camera_name, use), xp.float32)
        camera, poses, active = self._geometry(world.state(mask=use), offset)
        columns = map_labels(seg, self._lookup, xp)
        near, far = self._camera.near, self._camera.far
        eligible = xp.isfinite(depth) & (depth >= near) & (depth <= far) & active[packed[:, :, None], columns]
        scores = self._array(self._scores(depth.shape[1:], selected, use, phase), xp.float32)
        keep = None if points is None else self._array(points[selected], xp.bool)
        context = ProposalContext(self.catalog, self._lookup, self._camera.intrinsics, selected, keep)
        picks = call_proposer(self._proposer if proposer is None else proposer, depth, seg, eligible, scores,
                              max_points=self._count, backend=xp, context=context)
        if picks.shape != (len(selected), self._count):
            raise ValueError("Proposer must return (selected rows, max_points) pixel indices")
        h, w = depth.shape[1:]
        within = (picks >= 0) & (picks < h * w)
        safe = xp.where(within, picks, 0)
        x, y = safe % w, safe // w
        valid = within & eligible[packed, y, x]
        link = xp.where(valid, columns[packed, y, x], 0)
        z = xp.where(valid, depth[packed, y, x], 0.)
        xyz = unproject(xp.astype(x, xp.float32), xp.astype(y, xp.float32), z, self._camera.intrinsics, xp)
        local = inverse_transform(poses[packed, link], transform(camera[:, None], xyz, xp), xp)
        self._offset = xp.at(self._offset)[rows].set(offset, copy=True)
        self._current = self._replace(self._current, rows, keep, link, xp.where(valid[..., None], local, 0.))
        if phase is None:
            self._draws[selected] += 1

    def _reset(self, phase, mask):
        selected = self.world.env_ids(mask)
        self._draws[selected] = 0
        self._phases[selected] = phase
        if self._seed == "camera":
            self._propose(mask, None, None, phase)
            return
        rows = self._array(selected, self.backend.default_index_dtype)
        source = self._anchors if self._seed == "anchors" else self._empty
        self._current = self._replace(self._current, rows, None, source.link[rows], source.local[rows])
        if self._outputs:
            offset = self._array(self._pipeline.camera_pose(self._camera_name, mask), self.backend.float32)
            self._offset = self.backend.at(self._offset)[rows].set(offset, copy=True)
            self._pipeline.schedule(self._camera_name, self._outputs, mask)

    def after_reload(self, *, priority=0, mask=None):
        full = mask is None or not hasattr(self, "catalog")
        if full:
            self._bind()
        self._reset("build" if full else "reload", None if full else mask)

    def after_reset(self, *, priority=0, mask=None):
        self._reset("reset", mask)

    def post_environment_step(self, dt, *, priority=0):
        if self._outputs:
            self._pipeline.schedule(self._camera_name, self._outputs)

    def get_observation(self):
        camera, poses, active = self._geometry(self.world.state(), self._offset if self._outputs else None)
        points, valid = update_keypoints(self._current, poses, active)
        result = {"points_world": points, "valid": valid, "link_ids": self._current.link}
        if self._outputs:
            frame = self._pipeline.observation(self._camera_name, self._outputs)
            result["points_2d"], result["visibility"] = project_keypoints(
                points, camera, self._camera.intrinsics, valid=valid, depth=frame["depth"], link_ids=self._current.link,
                seg_link=frame.get("seg_link"), seg_lookup=self._lookup, near=self._camera.near, far=self._camera.far,
                tolerance=self._tolerance, mode=self._visibility)
        return result
