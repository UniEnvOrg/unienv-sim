"""Drive the normal render pipeline with episode state, without a physics simulator."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, replace

import numpy as np

from ..assets.importers.primitives import compose_pose
from ..assets.ir import PBRMaterial
from ..scene.spec import Lighting, MeshBackdrop, Pose, with_backdrop
from ..world.capabilities import PhysicsCapabilities
from ..world.sim_world import SimWorld
from .episode import NP, Episode, EpisodeRef, singleton_space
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


def _packet_space(tree):
    from unienv_interface.space import BinarySpace, BoxSpace, DictSpace

    if isinstance(tree, Mapping):
        return DictSpace(NP, {k: _packet_space(v) for k, v in tree.items()})
    if tree.dtype.kind == "b":
        return BinarySpace(NP, shape=tree.shape)
    low, high = ((np.iinfo(tree.dtype).min, np.iinfo(tree.dtype).max) if tree.dtype.kind in "iu" else (-np.inf, np.inf))
    return BoxSpace(NP, shape=tree.shape, dtype=tree.dtype, low=low, high=high)


def _sample_row(tree, i):
    if isinstance(tree, Mapping):
        return {k: _sample_row(value, i) for k, value in tree.items()}
    return tree[i:i+1]


def _same_fields(a, b):
    if not isinstance(a, Mapping) or not isinstance(b, Mapping):
        return not isinstance(a, Mapping) and not isinstance(b, Mapping)
    return a.keys() == b.keys() and all(_same_fields(a[k], b[k]) for k in a)


def _stack_rows(rows):
    first = rows[0]
    if isinstance(first, Mapping):
        if any(row.keys() != first.keys() for row in rows):
            raise ValueError("Playback rows have different state keys")
        return {key: _stack_rows([row[key] for row in rows]) for key in first}
    return np.concatenate(rows, axis=0)


def _check_render_column(episodes, frame_packet, address, built):
    """Compare only the requested host columns; never decode recorded video."""
    path = ("render", "options", *address)

    def value(packet):
        for key in path:
            if not isinstance(packet, Mapping) or key not in packet:
                return None
            packet = packet[key]
        return packet

    present = False
    for source, expected in zip(episodes, built, strict=True):
        initial = value(source.initial if frame_packet is None else frame_packet(source, None))
        if initial is not None:
            present = True
            if not np.array_equal(initial, expected):
                return False
        if frame_packet is None and hasattr(source, "buffer"):
            try:
                column = source.buffer.get_column(("state", *path))
            except KeyError:
                continue
            try:
                for start in range(0, len(column), 1024):
                    data = column[start:start + 1024]
                    present = True
                    if not np.all(data == expected):
                        return False
            finally:
                column.close()
            continue
        for i in range(len(source)):
            data = value(source.frame(i)["state"] if frame_packet is None else frame_packet(source, i))
            if data is not None:
                present = True
                if not np.array_equal(data, expected):
                    return False
    return True if present else None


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


@dataclass(frozen=True)
class VisualLayer:
    """A render-only mesh and complete light rig in a fixed recorded object's frame.

    ``visual_materials`` maps recorded entity names to visual geom names and
    replacement materials. Exact names take precedence over ``"*"``. Use
    absolute texture paths. Only the replay renderer sees the replacements.
    """
    backdrop: MeshBackdrop
    lighting: Lighting
    bind: Mapping[str, str]
    manifest: Mapping
    visual_materials: Mapping[str, Mapping[str, PBRMaterial]] = field(default_factory=dict)

    def _materials_digest(self):
        # Reuse IR resource hashing (including texture bytes, not cache paths).
        from ..assets._resources import portable_fingerprint
        from ..assets.ir import AssetIR, Box, Link, VisualGeom

        visuals = []
        for entity, materials in sorted(self.visual_materials.items()):
            for name, material in sorted(materials.items()):
                if not isinstance(material, PBRMaterial):
                    raise TypeError(f"{entity}/{name}: expected a PBRMaterial")
                key = f"{len(entity)}:{entity}{name}"
                visuals.append(VisualGeom(key, Box((1., 1., 1.)), material=material))
        link = Link("base", visuals=tuple(visuals))
        return "sha256:" + portable_fingerprint(AssetIR("visual_materials", "base", (link,)))

    def _render_assets(self, assets):
        from ..assets import Asset
        from ..assets._resources import replace_ir

        if not self.visual_materials:
            return assets
        result = dict(assets)
        for entity, materials in self.visual_materials.items():
            if entity not in assets:
                raise ValueError(f"Unknown visual material entity {entity!r}")
            ir = assets[entity].ir
            names = {g.name for link in ir.links for g in link.visuals}
            if not names or not materials or set(materials) - names - {"*"}:
                raise ValueError(f"{entity}: expected visual names from {sorted(names)} or '*'")
            links = []
            for link in ir.links:
                visuals = tuple(replace(g, material=materials.get(g.name, materials.get("*", g.material)))
                                for g in link.visuals)
                assert len(visuals) == len(link.visuals)
                assert all(a.geometry is b.geometry and a.origin is b.origin and a.name == b.name
                           for a, b in zip(visuals, link.visuals))
                links.append(replace(link, visuals=visuals))
            result[entity] = Asset(replace_ir(ir, links=tuple(links)))
        return result

    def at_pose(self, existing, pose):
        """Anchor the mesh and direct lights together; keep the world sky fixed."""
        summary = {key: self.manifest[key] for key in ("name", "version", "digest")}
        if self.visual_materials:
            summary["visual_materials_digest"] = self._materials_digest()
        mesh = replace(self.backdrop, pose=pose, visual_layer=summary)
        lights = [replace(light, pose=compose_pose(pose, light.pose)) for light in self.lighting.lights]
        return with_backdrop(existing, mesh), replace(self.lighting, lights=lights)

    def _apply(self, scene, episode, rows):
        name = self.bind["shell"]

        def anchor(spec):
            obj = next((o for o in spec.objects if o.name == name), None)
            if obj is None or not obj.fixed or not isinstance(obj.pose, Pose):
                raise ValueError(f"Visual layer needs a fixed shell {name!r} with an explicit pose")
            return obj.pose

        pose = anchor(scene)
        for source in (episode, *(row for row in rows if row is not episode)):
            record = source.metadata["assets"]["physics"].get(name, {})
            tag = record.get("replay_hash_version")
            if (type(tag) is not int or tag != 3 or not record.get("replay_hash")
                    or record["replay_hash"] != self.bind["fingerprint"]):
                raise ValueError(f"Visual layer shell {name!r} fingerprint does not match recorded replay hash v3")
            if source is not episode and anchor(source.scene()) != pose:
                raise ValueError("A batched visual layer requires a common recorded shell pose")
        backdrop, lighting = self.at_pose(scene.backdrop, pose)
        return replace(scene, backdrop=backdrop, lighting=lighting)


class EpisodeRenderer:
    """Render a completed episode on a stand-alone renderer (local or hosted).

    ``renderer`` may specify ``backend.variant``. By default only RGB is routed
    on the original RGB cameras; ``outputs`` can explicitly route other passes
    as ``camera -> {output: renderer or None}``. The original scene's native
    elements are not re-instantiated in the render-only role.

    ``visual_layer`` strictly binds a render-only mesh and replacement lighting
    to a recorded fixed object's v3 replay hash and pose. Recorded camera edits
    and all canonical physics checks still apply.

    ``batch`` optionally supplies aligned episode rows from the same scene.
    ``frame_packet(source, index)`` may provide canonical L0 packets from a
    different replay source; the initial packet has ``index=None``. ``local``
    bypasses configured remote hosts for tools that need renderer-native data.
    ``reset_history`` controls temporal render history on ``seek``: reset on
    the first or discontinuous frame (default), ``"always"``, or ``"never"``.
    """

    def __init__(self, episode, renderer, *, outputs=None, render_host=None, render_options=None, device=None,
                 native_replay=None, batch=None, frame_packet=None, fallback_camera=None, local=False,
                 reset_history="discontinuous", visual_layer: VisualLayer | None = None):
        from contextlib import ExitStack

        if reset_history not in ("discontinuous", "always", "never"):
            raise ValueError("reset_history must be 'discontinuous', 'always' or 'never'")
        self.visual_layer = visual_layer
        self._reset_history = reset_history
        self._next_frame = None
        with ExitStack() as readers:
            def opened(source):
                if not isinstance(source, EpisodeRef):
                    return source
                if native_replay is not None and native_replay.episode.ref == source:
                    return native_replay.episode
                return readers.enter_context(Episode(source))

            self._setup(opened(episode), renderer, outputs, render_host, render_options, device, native_replay,
                        None if batch is None else tuple(map(opened, batch)), frame_packet, fallback_camera, local)
            self._readers = readers.pop_all()

    def _setup(self, episode, renderer, outputs, render_host, render_options, device, native_replay,
               batch, frame_packet, fallback_camera, local):
        from unienv_interface.space.space_utils.batch_utils import batch_space

        from ._asset_fingerprint import physics_mismatches
        from ..plugins import BackendSpec, PhysicsRole, backends
        from ..world._compose import _compose_playback
        from ..world.make import _HostPlacement, _resolve_host_placement

        self.episode = episode
        self.episodes = tuple(batch) if batch is not None else (episode,)
        self._frame_packet = frame_packet or (lambda source, index: source.initial if index is None else source.frame(index)["state"])
        if not self.episodes:
            raise ValueError("Episode renderer needs at least one source row")
        if native_replay is not None:
            if native_replay.episode is not episode:
                raise ValueError("native_replay must be bound to the supplied episode")
            if batch is not None or frame_packet is not None:
                raise ValueError("Supply either NativeReplay or custom frame packets, not both")
            self._frame_packet = lambda source, index: self._native_frame_packet(native_replay, index)
        if frame_packet is None and native_replay is None and episode.metadata.get("canonical") is False:
            raise ValueError("Native-only playback requires a compiled NativeReplay")
        scene = episode.scene()
        if self.visual_layer is not None:
            scene = self.visual_layer._apply(scene, episode, self.episodes)
        if not scene.cameras and fallback_camera is not None:
            scene = replace(scene, cameras=(fallback_camera,))
        if outputs is None:
            outputs = {camera.name: {"rgb": renderer} for camera in scene.cameras if "rgb" in camera.outputs}
        current = {cam.name: cam for cam in scene.cameras}
        if not outputs or set(outputs) - current.keys():
            raise ValueError("Episode render outputs must name at least one recorded camera")
        # Keep unrouted cameras in the scene: packets still carry their poses.
        def routed(camera):
            requested = outputs.get(camera.name, {})
            return replace(camera, outputs={k: (v if v is not None else renderer) for k, v in requested.items()},
                           optics=camera.optics if "rgb" in requested else None)

        cameras = tuple(map(routed, scene.cameras))
        scene = replace(scene, cameras=cameras, native_elements=())
        backend = renderer.partition(".")[0]
        spec = BackendSpec("episode-playback", {}, physics=PhysicsRole(
            "unienv_sim.recording.render:_PlaybackWorld", _PlaybackWorld.capabilities, ()))

        def playback_assets(physics, assets):
            if native_replay is None:
                for source in self.episodes:
                    for name, detail in physics_mismatches(physics, source.metadata):
                        raise ValueError(f"Recorded canonical asset {name!r} no longer matches its recorded content hash: "
                                         f"{detail}")
            return self.visual_layer._render_assets(assets) if self.visual_layer is not None else assets

        world = _compose_playback(scene, spec=spec, discovered=backends(), device=device,
                                  seed=episode.metadata["seed"]["world"], render_options=render_options,
                                  placement=(_HostPlacement(None, None, backend, None, {}) if local else
                                             _resolve_host_placement(spec, backend, None, render_host)),
                                  slot_modes=episode.metadata["slot_modes"], num_envs=len(self.episodes),
                                  playback_assets=playback_assets)
        self.world, self.cameras = world, tuple(outputs)
        try:
            world._packet = self._frame_rows(None, "physics")
            space = (getattr(episode, "state_space", None) if native_replay is None else
                     singleton_space(native_replay.world.state_space))
            world._playback_space = (batch_space(space, len(self.episodes)) if space is not None else
                                     _packet_space(world._packet))
            sampled = world.sampler.sample("build")
            rows = []
            for i, source in enumerate(self.episodes):
                stored = source.metadata["sampled_scene"]
                if self.visual_layer is not None:
                    stored = {k: v for k, v in stored.items() if k != "_lighting"}
                rows.append(_restore_values(_sample_row(sampled.values, i), stored))
            # Initialize shared optics before the first frame packet is applied.
            sampled = replace(sampled, values=_stack_rows(rows))
            world.render_pipeline._preserve_runtime(sampled, {})
            world._scene_values = sampled.values
            if len(self.episodes) == 1:
                restore_effective_asset_irs(world)
            if self.visual_layer is None:
                world.render_pipeline._bind_replay_lighting(
                    lambda address, built: _check_render_column(self.episodes, frame_packet, address, built))
            from ..world._stains import reset_masks

            reset_masks(world)
            world.render_pipeline._build(world.sampled_scene())
            world._compiled = True  # render resources only
        except BaseException:
            world.close()
            raise

    def _native_frame_packet(self, replay, index):
        packet = self.episode.initial if index is None else self.episode.frame(index)["state"]
        replay._restore_packet(packet)
        physics = {entity: {key: to_numpy(v)[0] for key, v in fields.items() if not isinstance(v, Mapping)}
                   for entity, fields in replay.state().items()}
        return {**packet, "physics": physics}

    def _frame_rows(self, index, key, packets=None):
        if packets is None:
            packets = [self._frame_packet(source, index) for source in self.episodes]
        return _stack_rows([_array_tree(packet[key], NP, None, batch=True) for packet in packets])

    def prepare(self, index):
        """Install one frame's L0 and runtime render values without drawing."""
        packets = [self._frame_packet(source, index) for source in self.episodes]
        if self.visual_layer is not None:
            # Only render.options carries runtime lighting. Preserve camera and stain state.
            packets = [dict(p, render={k: v for k, v in p["render"].items() if k != "options"})
                       if "render" in p else p for p in packets]
        # A shared lighting edit must reach the renderer as one uniform batch,
        # never as a series of transient, invalid single-row edits.
        if len(packets) > 1 and "render" in packets[0] and all(
                _same_fields(packets[0]["render"], p.get("render")) for p in packets[1:]):
            self.world.render_pipeline.write_render_state(self._frame_rows(index, "render", packets))
        else:
            for i, packet in enumerate(packets):
                if "render" in packet:
                    self.world.render_pipeline.write_render_state(
                        _array_tree(packet["render"], NP, None, batch=True),
                        mask=None if len(packets) == 1 else np.arange(len(packets)) == i)
        self.world._packet = self._frame_rows(index, "physics", packets)

    def sync(self, renderer):
        """Sync a local playback renderer with the prepared L0 frame, without drawing."""
        self.world.render_pipeline._flush_runtime(renderer)
        renderer.sync(self.world.state())

    def seek(self, index):
        """Render frame ``index`` (``None``: the pre-action state)."""
        self.prepare(index)
        jump = index is None or index != self._next_frame
        if self._reset_history == "always" or (self._reset_history == "discontinuous" and jump):
            for renderer, _ in self.world.render_pipeline._split_renderers():
                renderer.reset_render_history()
        self._next_frame = None
        frames = self.world.render_pipeline.render(self.cameras)
        self._next_frame = 0 if index is None else index + 1
        return frames

    def close(self):
        try:
            self.world.close()
        finally:
            self._readers.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
