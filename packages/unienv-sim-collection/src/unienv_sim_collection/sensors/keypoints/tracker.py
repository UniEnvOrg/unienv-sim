"""Reset-time link binding followed by device-resident rigid tracking."""
from math import isfinite

import numpy as np
from unienv_interface.space import BinarySpace
from unienv_interface.space.space_utils.metadata_utils import metadata

from unienv_sim.errors import unsupported
from unienv_sim.nodes.generic import GenericNode
from unienv_sim.scene.parity import ParityRule, ParityRules
from unienv_sim.state import fields as f
from unienv_sim.state.kinematics import compose_pose
from unienv_sim.state.layout import slot_asset_key, slot_entity

from ...state import _bound_bodies
from .proposers import UniformPixelProposer
from .visibility import inverse_transform, projection, transform, unproject

_OUTPUTS = ("depth", "seg_link")
_RULES = ParityRules("keypoint", (
    ParityRule("keypoint.camera_outputs", "keypoint.depth_and_link", "refused", "require a joint depth and link segmentation view"),
    ParityRule("keypoint.runtime_camera", "keypoint.camera_pose", "refused", "require a device-readable camera pose"),
))


class KeypointTrackerNode(GenericNode):
    """Track world-space points on named rigid entities or object slots.

    At reset, ``proposer(depth, seg_link, eligible, uniform, *, max_points,
    backend)`` receives packed images for the selected environments, a boolean
    mask of eligible pixels, and per-pixel C3 uniform draws. It returns integer
    row-major pixel indices of shape ``(rows, max_points)``; -1 means unused.
    The default samples eligible pixels uniformly, without replacement.

    The observation has ``points_2d`` (xy pixels), ``points_world`` (metres),
    and ``visibility``. Unseeded points and points on an inactive slot choice
    are zero and invisible. Occlusion hides points without dropping the tracks.
    Requests a fresh frame each control step. The tracker inherits the camera
    route's transport costs; its pose and projection math stay on the array
    device. Do not write the camera offset during an episode; mounting it on a
    moving rigid link or resampling its offset at reset is supported.
    """

    after_reload_priorities = {-100}
    after_reset_priorities = {-100}
    post_environment_step_priorities = {-50}

    def __init__(self, world, name, camera, *, proposer=None, max_points, entities, depth_tolerance=.02):
        super().__init__(world, name)
        self._camera_name = camera
        self._entities = (entities,) if isinstance(entities, str) else tuple(dict.fromkeys(entities))
        self._proposer = UniformPixelProposer() if proposer is None else proposer
        if type(max_points) is not int or max_points < 1 or not self._entities or not callable(self._proposer):
            raise ValueError("Keypoint tracking needs a positive point budget, rigid entities and a callable proposer")
        if not isfinite(depth_tolerance) or depth_tolerance < 0:
            raise ValueError("Depth tolerance must be finite and nonnegative")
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

    def _bind_links(self):
        world, xp = self.world, self.backend
        labels = self._pipeline.segmentation_labels(self._camera_name, "link")
        ids = {label: key for key, label in labels.items()}
        columns = np.zeros(max(labels) + 1, dtype=np.int32)
        groups = []
        rigid = {spec.name for spec in (*world.scene.robots, *world.scene.objects)}
        start = 1  # column zero is a dummy for unseeded points and untracked geometry
        for entity in self._entities:
            slot = world.slot_specs.get(entity)
            if slot is None and entity not in rigid:
                raise ValueError(f"Unknown rigid entity or slot {entity!r}")
            variants = ((None, entity, entity),) if slot is None else (
                (i, slot_asset_key(entity, choice.name), slot_entity(entity, choice.name))
                for i, choice in enumerate(slot.choices))
            for index, asset_key, label in variants:
                state_key = label if entity in world.split_slots else entity
                self._add_reader(state_key)
                links = world.asset_ir(asset_key).links
                for i, link in enumerate(links):
                    columns[ids[f"{label}/{link.name}"]] = start + i
                groups.append((state_key, entity, index, len(links)))
                start += len(links)
        self._column = self._array(columns, xp.default_index_dtype)
        self._groups = tuple(groups)

    def _bind(self):
        world, xp = self.world, self.backend
        self._pipeline = world.render_pipeline
        self._camera = next((c for c in world.scene.cameras if c.name == self._camera_name), None)
        if self._camera is None:
            raise ValueError(f"Unknown camera {self._camera_name!r}")
        if any(key not in self._camera.outputs for key in _OUTPUTS):
            self._refuse("keypoint.camera_outputs", "Keypoint tracking requires both depth and seg_link outputs")
        if self._camera.runtime_control:
            self._refuse("keypoint.runtime_camera", "Tracked camera offsets cannot be runtime-controlled")
        rows = np.arange(world.batch_size)
        for key in _OUTPUTS:
            info = self._pipeline.output_metadata(self._camera_name, key, include_runtime=False)
            rows = np.intersect1d(rows, info["render_env_ids"])
        if not len(rows):
            self._refuse("keypoint.camera_outputs", "No environment rows have both depth and seg_link")
        self._renderable = np.zeros(world.batch_size, dtype=bool)
        self._renderable[rows] = True
        self._readers = {}
        self._bind_links()
        self._camera_pose = self._bind_camera()
        p, n, dev = self._count, world.batch_size, self.device
        self._rows = self._array(np.arange(n)[:, None], xp.default_index_dtype)
        self._links = xp.zeros((n, p), dtype=xp.default_index_dtype, device=dev)
        self._local = xp.zeros((n, p, 3), dtype=xp.float32, device=dev)
        self._offset = xp.zeros((n, 7), dtype=xp.float32, device=dev)
        self._dummy = self._array(np.broadcast_to((0., 0., 0., 1., 0., 0., 0.), (n, 1, 7)).copy(), xp.float32)
        self._inactive = xp.zeros((n, 1), dtype=xp.bool, device=dev)
        self.observation_space = self._dict({
            "points_2d": self._box((p, 2), xp.float32, meta=metadata("keypoints", units="pixel", source=self._camera_name)),
            "points_world": self._box((p, 3), xp.float32, meta=metadata("keypoints", units="m", frame="world")),
            "visibility": BinarySpace(xp, (n, p), device=dev, metadata=metadata("visibility")),
        })

    def _geometry(self, state, offset, rows=None):
        xp = self.backend
        poses = {name: xp.astype(read(state[name]), xp.float32, copy=False) for name, read in self._readers.items()}
        pose, active = self._dummy, self._inactive
        if rows is not None:
            pose, active = pose[rows], active[rows]
        body_columns, enabled = [pose], [active]
        for key, entity, variant, count in self._groups:
            body_columns.append(poses[key])
            flag = ~active if variant is None else (state[entity][f.SLOT_CHOICE] == variant)[:, None]
            enabled.append(xp.broadcast_to(flag, (offset.shape[0], count)))
        return self._camera_pose(state, poses, offset), xp.concat(body_columns, axis=1), xp.concat(enabled, axis=1)

    def _columns(self, ids):
        xp = self.backend
        ok = (ids > 0) & (ids < self._column.shape[0])
        return self._column[xp.where(ok, ids, 0)]

    def _seed(self, phase, mask):
        world, xp = self.world, self.backend
        selected = world.env_ids(mask)
        selected = selected[self._renderable[selected]]
        if not len(selected):
            return
        use = np.zeros(world.batch_size, dtype=bool)
        use[selected] = True
        rows = self._array(selected, xp.default_index_dtype)
        packed = self._rows[:len(selected)]
        self._pipeline.schedule(self._camera_name, _OUTPUTS, use)
        frame = self._pipeline.observation(self._camera_name, _OUTPUTS)
        depth, seg = (frame[k][rows] for k in _OUTPUTS)
        offset = self._array(self._pipeline.camera_pose(self._camera_name, use), xp.float32)
        camera, poses, active = self._geometry(world.state(mask=use), offset, rows)
        columns = self._columns(seg)
        near, far = self._camera.near, self._camera.far
        eligible = xp.isfinite(depth) & (depth >= near) & (depth <= far) & active[packed[:, :, None], columns]
        scores = self._array(world.sampler.uniform(f"{self.name}.pixels", depth.shape[1:], use, phase=phase), xp.float32)
        picks = self._proposer(depth, seg, eligible, scores, max_points=self._count, backend=xp)
        h, w = depth.shape[1:]
        within = (picks >= 0) & (picks < h * w)
        safe = xp.where(within, picks, 0)
        x, y = safe % w, safe // w
        valid = within & eligible[packed, y, x]
        link = xp.where(valid, seg[packed, y, x], 0)
        z = xp.where(valid, depth[packed, y, x], 0.)
        xyz = unproject(xp.astype(x, xp.float32), xp.astype(y, xp.float32), z, self._camera.intrinsics, xp)
        local = inverse_transform(poses[packed, self._columns(link)], transform(camera[:, None], xyz, xp), xp)
        self._offset = xp.at(self._offset)[rows].set(offset, copy=True)
        self._links = xp.at(self._links)[rows].set(xp.astype(link, xp.default_index_dtype), copy=True)
        self._local = xp.at(self._local)[rows].set(xp.where(valid[..., None], local, 0.), copy=True)

    def after_reload(self, *, priority=0, mask=None):
        generation = self.world._native_build_generation
        full = getattr(self, "_generation", None) is not generation
        if full:
            self._bind()
            self._generation = generation
        self._seed("build" if full else "reload", None if full else mask)

    def after_reset(self, *, priority=0, mask=None):
        self._seed("reset", mask)

    def post_environment_step(self, dt, *, priority=0):
        self._pipeline.schedule(self._camera_name, _OUTPUTS)

    def _track(self, frame):
        xp = self.backend
        camera, poses, active = self._geometry(self.world.state(), self._offset)
        col = self._columns(self._links)
        valid = active[self._rows, col]
        points = transform(poses[self._rows, col], self._local, xp)
        pixels, visible = projection(points, camera, frame["depth"], frame["seg_link"], self._links, self._rows,
                                     self._camera.intrinsics, self._camera.near, self._camera.far, self._tolerance, xp)
        return {"points_2d": xp.where(valid[..., None], pixels, 0.),
                "points_world": xp.where(valid[..., None], points, 0.), "visibility": visible & valid}

    def get_observation(self):
        return self._track(self._pipeline.observation(self._camera_name, _OUTPUTS))
