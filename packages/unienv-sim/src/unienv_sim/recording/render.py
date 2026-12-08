"""Drive the normal render pipeline with episode state, without a physics simulator."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace

import numpy as np

from ..world.capabilities import PhysicsCapabilities
from ..world.sim_world import SimWorld
from .episode import NP, singleton_space
from ..state.arrays import to_numpy
from .replay import _array_tree


class _PlaybackWorld(SimWorld):
    # Only used to initialize core bookkeeping; no physics role is ever built.
    capabilities = PhysicsCapabilities(slot_modes=frozenset({"native", "park", "reload"}), tendon_kinds=None, loop_closure_kinds=None)

    def state(self, mask=None):
        ids = self.env_ids(mask)
        return {key: {k: v[ids] for k, v in fields.items() if not isinstance(v, Mapping)}
                for key, fields in self._packet.items()}

    @property
    def state_space(self):
        return self._playback_space

    def _no_physics(self, *args, **kwargs):
        raise RuntimeError("Episode rendering has no physics simulator")

    build = compile = step = write_state = set_actuator_targets = _no_physics
    native = index = property(_no_physics)


def _restore_values(template, stored):
    """Rehydrate sampled per-row values with the sampler's key and dtype conventions."""
    if isinstance(template, Mapping):
        return {key: _restore_values(value, stored.get(str(key)) if isinstance(stored, Mapping) else None)
                for key, value in template.items()}
    if stored is None:
        return template
    return np.asarray([stored], dtype=template.dtype)


def restore_effective_asset_irs(world):
    """Reproduce uniform recorded instance scale for the playback renderer or viewer."""
    from ..assets.scaling import scale_ir

    for key, handle in world.physics_assets.items():
        name, _, choice = key.partition("/")
        values = world._scene_values.get(name, {})
        if choice:
            values = values.get("choices", {}).get(choice, {})
        scale = values.get("scale")
        if scale is not None:
            factors = np.asarray(scale[0]).reshape(-1)
            if len(factors) and np.all(factors == factors[0]):
                world._built_asset_irs[key] = scale_ir(handle.ir, float(factors[0]), preserve_density=True)


class EpisodeRenderer:
    """Render a completed episode on a stand-alone renderer (local or hosted).

    ``renderer`` may specify ``backend.variant``. By default only RGB is routed
    on the original RGB cameras; ``outputs`` can explicitly route other passes
    as ``camera -> {output: renderer or None}``. The original scene's native
    elements are not re-instantiated in the render-only role.
    """

    def __init__(self, episode, renderer, *, outputs=None, render_host=None, render_options=None, device=None, native_replay=None):
        from unienv_interface.space.space_utils.batch_utils import batch_space

        from ..assets._resources import fingerprint
        from ..plugins import BackendSpec, PhysicsRole, backends
        from ..world._compose import _compose_playback
        from ..world.make import _resolve_host_placement

        self.episode, self.native_replay = episode, native_replay
        if native_replay is not None and native_replay.episode is not episode:
            raise ValueError("native_replay must be bound to the supplied episode")
        if episode.metadata.get("canonical") is False and native_replay is None:
            raise ValueError("Native-only playback requires a compiled NativeReplay")
        scene = episode.scene()
        if outputs is None:
            outputs = {camera.name: {"rgb": renderer} for camera in scene.cameras if "rgb" in camera.outputs}
        current = {cam.name: cam for cam in scene.cameras}
        if not outputs or set(outputs) - current.keys():
            raise ValueError("Episode render outputs must name at least one recorded camera")
        # Keep unrouted cameras in the scene: packets still carry their poses.
        cameras = tuple(replace(camera, outputs={k: (v if v is not None else renderer) for k, v in
                                                 outputs.get(camera.name, {}).items()}) for camera in scene.cameras)
        scene = replace(scene, cameras=cameras, native_elements=())
        backend = renderer.partition(".")[0]
        spec = BackendSpec("episode-playback", {}, physics=PhysicsRole(
            "unienv_sim.recording.render:_PlaybackWorld", _PlaybackWorld.capabilities, ()))
        world = _compose_playback(scene, spec=spec, discovered=backends(), device=device,
                                  seed=episode.metadata["seed"]["world"], render_options=render_options,
                                  placement=_resolve_host_placement(spec, backend, None, render_host),
                                  slot_modes=episode.metadata["slot_modes"])
        self.world, self.cameras = world, tuple(outputs)
        try:
            if native_replay is None:
                for name, data in episode.metadata["assets"]["physics"].items():
                    if fingerprint(world.physics_assets[name].ir) != data["content_hash"]:
                        raise ValueError(f"Recorded canonical asset {name!r} no longer matches its recorded content hash")
            world._playback_space = batch_space(episode.state_space, 1) if native_replay is None else batch_space(
                singleton_space(native_replay.world.state_space), 1)
            world._packet = self._physics_packet(episode.initial)
            sampled = world.sampler.sample("build").values
            world._scene_values = _restore_values(sampled, episode.metadata["sampled_scene"])
            restore_effective_asset_irs(world)
            world.render_pipeline._build(world.sampled_scene())
            world._compiled = True  # render resources only
        except BaseException:
            world.close()
            raise

    def _physics_packet(self, packet):
        if self.native_replay is None:
            return _array_tree(packet["physics"], NP, None, batch=True)
        self.native_replay._restore_packet(packet)
        return {entity: {key: to_numpy(v) for key, v in fields.items() if not isinstance(v, Mapping)}
                for entity, fields in self.native_replay.state().items()}

    def seek(self, index):
        """Render frame ``index`` (``None``: the pre-action state)."""
        packet = self.episode.initial if index is None else self.episode.frame(index)["state"]
        pipe = self.world.render_pipeline
        if "render" in packet:
            pipe.write_render_state(_array_tree(packet["render"], NP, None, batch=True))
        self.world._packet = self._physics_packet(packet)
        return pipe.render(self.cameras)

    def close(self):
        self.world.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
