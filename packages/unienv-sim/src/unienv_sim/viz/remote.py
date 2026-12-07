"""Transport viewer frames in UniEnv's normal env-result subscriptions.

On the worker, add ``info['viewer'] = capture_frame(world, ...)`` to env results
(or publish the augmented result using ``RemoteServer.publish`` when stepping
locally). On the viewer host build ``Viewer.from_scene`` with the same scene and
assets, subscribe with ``RemoteClient.subscribe``, and feed the payload to
``Viewer.update_remote``. No simulator or camera renderer is needed on the viewer
host. UniEnv's subscription skips stale results rather than blocking the sender.
"""

from types import MappingProxyType

import numpy as np
from unienv_interface.backends import NumpyComputeBackend

from ..assets.asset import Assets
from ..scene.sample import mask_ids
from ..state import fields as f
from ..state.layout import slot_asset_key, split_slot_assets
from .api import DebugPrimitive, Viz
from ..state.arrays import to_numpy


class _VisualScene:
    backend = NumpyComputeBackend
    device = None
    _compiled = is_built = False

    def __init__(self, scene, num_envs):
        from ..world._asset_plan import _sources

        self.scene, self.batch_size = scene, num_envs
        self.visual_assets = Assets({name: asset.handle("reference", "render") for name, asset in _sources(scene).items()},
                                    "render")
        self.split_slots = split_slot_assets(scene, self.visual_assets)
        self.slot_modes = {slot.name: slot.mode for slot in scene.slots}
        self._slots_by_name = {slot.name: slot for slot in scene.slots}
        self._built_asset_irs = {}
        self.viz = Viz(num_envs)

    def env_ids(self, mask):
        return mask_ids(None if mask is None else to_numpy(mask), self.batch_size)

    def sampled_splat_poses(self, rows=None):
        """Current world-space splat poses in the requested global row order."""
        index = slice(None) if rows is None else rows
        return {spec.name: self._scene_values[spec.name]["pose"][index] for spec in self.scene.splats}

    def body_poses(self, entity, state):
        from ..world.sim_world import SimWorld

        return SimWorld.body_poses(self, entity, state)

    @property
    def slot_specs(self):
        return self._slots_by_name

    def asset_ir(self, entity):
        if entity in self._slots_by_name:
            entity = slot_asset_key(entity, self._slots_by_name[entity].choices[0].name)
        if entity in self._built_asset_irs:
            return self._built_asset_irs[entity]
        if entity in self.visual_assets:
            return self.visual_assets[entity].ir
        slot, sep, choice = entity.partition(".")
        if sep and slot in self._slots_by_name:
            return self.asset_ir(slot_asset_key(slot, choice))
        raise KeyError(entity)


def capture_frame(world, *, mask=None, cameras=(), max_envs=64):
    """Capture an L0 viewer snapshot using only wire-native dicts, lists and arrays.

    ``mask`` selects source envs (capped at ``max_envs``). Enable ``world.viz`` via
    ``subscribe()`` if this is the only consumer and debug drawing is wanted.
    Cameras are opt-in to avoid extra rendering in training loops.
    """
    ids = world.env_ids(mask)[:max_envs]
    mask = np.zeros(world.batch_size, dtype=bool)
    mask[ids] = True
    mask = world.backend.asarray(mask, device=world.device)
    raw = world.state(mask=mask)
    state = {}
    for entity, fields in raw.items():
        if entity == f.NATIVE:
            continue
        state[entity] = {key: to_numpy(value).copy() for key, value in fields.items() if key in f.L0_FIELDS}
        if (f.BODY_POSE not in fields and f.ROOT_POSE in fields and entity not in world.split_slots):
            state[entity][f.BODY_POSE] = to_numpy(world.body_poses(entity, raw)).copy()
    debug = []
    for primitive in world.viz.primitives():
        rows = [(i, primitive.env_rows[i]) for i in ids.tolist() if i in primitive.env_rows]
        if rows:
            envs, take = zip(*rows)
            data = {key: value[list(take)] if key in primitive.batched else value for key, value in primitive.data.items()}
            debug.append(dict(kind=primitive.kind, name=primitive.name, persistent=primitive.persistent,
                              color=primitive.color, envs=list(envs), data=data, batched=sorted(primitive.batched)))
    images = {}
    if cameras:
        requests = {camera.name: [key for key in camera.outputs if key in {"rgb", "rgb_debug"}]
                    for camera in world.scene.cameras if camera.name in cameras}
        frames, selected = world.render_pipeline.render_with_rows(requests, mask)
        images = {name: {key: dict(ids=selected[name, key].tolist(), data=to_numpy(value)) for key, value in outputs.items()}
                  for name, outputs in frames.items()}
    splats = world.sampled_splat_poses(ids)
    return dict(ids=ids.tolist(), state=state, debug=debug, images=images, splat_poses=splats)


def unpack_frame(frame, env_ids):
    index = {env_id: i for i, env_id in enumerate(frame["ids"])}
    if not set(env_ids) <= index.keys():
        raise ValueError("Remote frame does not contain every env selected by the viewer")
    rows = [index[i] for i in env_ids]
    state = {entity: {key: to_numpy(value)[rows] for key, value in fields.items()}
             for entity, fields in frame["state"].items()}
    splats = {key: to_numpy(value)[rows] for key, value in frame["splat_poses"].items()}
    primitives = [DebugPrimitive(p["kind"], p["name"], p["persistent"], tuple(p["color"]),
                                 MappingProxyType(dict(zip(p["envs"], range(len(p["envs"]))))),
                                 MappingProxyType({key: value if isinstance(value, (float, str)) else to_numpy(value)
                                                   for key, value in p["data"].items()}), frozenset(p["batched"]))
                  for p in frame["debug"]]
    env_rows = dict(zip(env_ids, range(len(env_ids))))
    images = {name: {key: {env_rows[env]: item["data"][i] for i, env in enumerate(item["ids"]) if env in env_rows}
                     for key, item in outputs.items()} for name, outputs in frame["images"].items()}
    return dict(state=state, splat_poses=splats, primitives=primitives, images=images)
