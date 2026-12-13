"""A Viser browser viewer driven by the SceneSpec, visual assets and canonical state."""

from __future__ import annotations

from collections import deque
from collections.abc import Mapping
from dataclasses import dataclass
from queue import Empty, SimpleQueue
from threading import RLock
from time import monotonic
from urllib.parse import quote

import numpy as np

from ..assets.deformables import rest_geometry, surface_mesh
from ..state import fields as f
from ..state.layout import slot_asset_key, slot_entity
from ._geometry import surfaces
from .layout import env_layout
from ._viewer_assets import gaussian_splats, link_glbs, viewer_glb
from ..state.arrays import to_numpy


def _path(value):
    return quote(value, safe="")


@dataclass
class _Links:
    entity: str
    slot: str | None
    choice: int | None
    indices: tuple[int, ...]
    handles: list
    instances: list
    previous: np.ndarray | None = None
    active: np.ndarray | None = None


class Viewer:
    """Attach to a world, then call ``update`` from the simulation thread.

    ``tick(action)`` is a convenience for loops owned by the viewer: it services
    the GUI reset/pause/single-step controls, advances the provided env, and
    publishes that state. The GUI callbacks never touch the simulator thread.
    A standalone viewer (no env) is read-only, including when fed state remotely.
    Large grids can opt into one Viser instanced GLB per visual link with
    ``instanced=True``. By default, individual handles preserve picking and
    per-env scene paths. Single layout always uses individual handles.
    """

    def __init__(self, world, env=None, *, mask=None, layout="grid", max_envs=32, spacing=2.0, instanced=False,
                 host="127.0.0.1", port=8080, server=None, cameras=None, camera_hz=15.0,
                 plots=None, plot_reward=True, history=240):
        single = isinstance(layout, str) and layout == "single"
        if instanced and not (isinstance(layout, str) and layout == "grid"):
            raise ValueError("Viser instancing is only available for grid layout")
        if not 1 <= max_envs <= 64 or spacing <= 0 or history < 2 or camera_hz <= 0:
            raise ValueError("Viewer needs 1–64 envs, positive spacing and camera_hz, and history >= 2")
        selection = np.zeros(world.batch_size, dtype=bool)
        selection[world.env_ids(mask)] = True
        offsets = env_layout(selection, "grid" if single else layout, spacing, max_envs)
        ids = tuple(offsets)
        if not ids:
            raise ValueError("Viewer mask must select at least one environment")
        self.world, self.env = world, env
        self.env_ids = tuple(map(int, ids))
        self._row = dict(zip(self.env_ids, range(len(ids))))
        self._layout, self._closed, self._owns_server = ("single" if single else "grid"), False, server is None
        self._control = SimpleQueue()
        self._folders = []
        self._root = "/unienv"
        self._links, self._debug, self._surfaces, self._splats = [], {}, {}, {}
        self._rod_surfaces = {}
        self._last_panel = -float("inf")
        self._camera_dt = 1 / camera_hz
        self._epoch = 0
        camera_specs = {camera.name: camera for camera in world.scene.cameras}
        names = tuple(camera_specs if cameras is None else cameras)
        self._camera_keys = {name: tuple(key for key in ("rgb_debug", "rgb") if key in camera_specs[name].outputs)
                             for name in names}
        self._camera_keys = {name: keys for name, keys in self._camera_keys.items() if keys}
        self._plot_paths = {label: (path,) if isinstance(path, str) else tuple(path)
                            for label, path in (plots or {}).items()}
        self._plot_reward = plot_reward
        self._histories = {}
        # Import the optional dependency only when launching the viewer.
        try:
            import viser
            from viser import uplot
        except ImportError as exc:
            raise RuntimeError("The browser viewer requires unienv-sim[viz]") from exc
        self.server = server if server is not None else viser.ViserServer(host=host, port=port, label="UniEnv Sim")
        supports_instancing = callable(getattr(self.server.scene, "add_batched_glb", None))
        if instanced and not supports_instancing:
            if self._owns_server:
                self.server.stop()
            raise ValueError("This Viser server does not support instanced GLBs")
        self._instanced = instanced
        self._unsubscribe = world.viz.subscribe()
        try:
            self._setup_scene(spacing, offsets, square=isinstance(layout, str) and layout == "grid")
            self._setup_gui(history, uplot)
            if world.is_built:
                self.update()
        except BaseException:
            self.close()
            raise

    def _setup_scene(self, spacing, offsets, *, square):
        scene = self.server.scene
        scene.set_up_direction("+z")
        scene.add_frame(self._root, show_axes=False)
        grid = self._layout == "grid"
        self._envs = {env_id: scene.add_frame(f"{self._root}/env_{env_id}", show_axes=False,
                      position=offsets[env_id] if grid else (0, 0, 0), visible=grid or i == 0)
                      for i, env_id in enumerate(self.env_ids)}
        self._grid_positions = np.asarray([root.position for root in self._envs.values()], dtype=np.float32)
        positions = np.asarray(list(offsets.values()))[:, :2] if grid else np.zeros((1, 2))
        low, high = positions.min(axis=0), positions.max(axis=0)
        if square:
            high = low + max(high - low)
        cx, cy = (low + high) / 2
        width, height = high - low
        extent = max(width, height)
        scene.add_grid(f"{self._root}/grid", width=width + spacing, height=height + spacing,
                       position=(cx, cy, -0.002), cell_size=0.25, section_size=1)
        self.server.initial_camera.position = (cx + 1.8 + extent / 2, cy - 2.0 - extent * .75, 1.55 + extent * .6)
        self.server.initial_camera.look_at = (cx, cy, .45)
        slots = {slot_asset_key(slot.name, obj.name): (slot.name, index, slot_entity(slot.name, obj.name))
                 for slot in self.world.scene.slots for index, obj in enumerate(slot.choices)}
        deformables = {item.name: item for item in self.world.scene.deformables}
        cache = {}
        for key, asset in self.world.visual_assets.items():
            if key in deformables:
                spec = deformables[key]
                rest = None if spec.representation == "particles" else rest_geometry(asset.ir, spec.representation)
                faces = rest.faces if rest is not None else None
                if spec.representation == "rod":
                    radius = spec.material.radius or .005
                    self._rod_surfaces[key] = rest, radius
                    _, faces = surface_mesh(rest, rest.vertices, radius)
                self._surfaces[key] = spec.representation, faces, {}
                continue
            slot, choice, entity = slots.get(key, (None, None, key))
            if slot is not None and slot not in self.world.split_slots:
                entity = slot
            if not any(link.visuals for link in asset.ir.links):
                continue
            path = viewer_glb(asset)
            if path not in cache:
                cache[path] = link_glbs(asset, path)
            glbs = cache[path]
            handles, instances = [], []
            if self._instanced:
                for i, payload in glbs.items():
                    instances.append(scene.add_batched_glb(f"{self._root}/instances/{_path(key)}/{_path(asset.ir.links[i].name)}",
                                     payload, np.tile([1., 0, 0, 0], (len(self.env_ids), 1)), self._grid_positions,
                                     cast_shadow=False, visible=False))
            else:
                for root in self._envs.values():
                    handles.append([scene.add_glb(f"{root.name}/{_path(key)}/{_path(asset.ir.links[i].name)}",
                                                 payload, visible=False) for i, payload in glbs.items()])
            self._links.append(_Links(entity, slot, choice, tuple(glbs), handles, instances))
        for spec in self.world.scene.splats:
            splats = gaussian_splats(spec.file)
            self._splats[spec.name] = [scene.add_gaussian_splats(f"{root.name}/{_path(spec.name)}", *splats,
                                                               visible=False) for root in self._envs.values()]

    def _setup_gui(self, history, uplot):
        gui = self.server.gui
        with gui.add_folder("Simulation") as folder:
            self._folders.append(folder)
            self._env_select = gui.add_dropdown("Environment", [str(i) for i in self.env_ids])
            self._pause = gui.add_checkbox("Paused", initial_value=False, disabled=self.env is None)
            reset = gui.add_button("Reset", disabled=self.env is None)
            step = gui.add_button("Step", disabled=self.env is None)
            reset.on_click(lambda _: self._control.put("reset"))
            step.on_click(lambda _: self._control.put("step"))
        self._panel_env = self.env_ids[0]
        self._images = {}
        if self._camera_keys:
            with gui.add_folder("Cameras") as folder:
                self._folders.append(folder)
                for name, outputs in self._camera_keys.items():
                    for key in outputs:
                        self._images[name, key] = gui.add_image(np.zeros((1, 1, 3), np.uint8),
                                                               label=f"{name} / {key}", visible=False, format="png")
        if self._plot_paths or self._plot_reward:
            with gui.add_folder("Traces") as folder:
                self._folders.append(folder)
                for label in (*self._plot_paths, *(("Reward",) if self._plot_reward else ())):
                    plot = gui.add_uplot((np.arange(2), np.zeros(2)),
                                         (uplot.Series(label="Frame"), uplot.Series(label=label, stroke="#5071DD")),
                                         title=label, height=120)
                    self._histories[label] = deque(maxlen=history), plot

    @classmethod
    def from_scene(cls, scene, *, num_envs=1, env=None, **kwargs):
        """Build an uncompiled viewer for remote or recorded state with local assets."""
        from .remote import _VisualScene

        return cls(_VisualScene(scene, num_envs), env=env, **kwargs)

    @classmethod
    def from_episode(cls, episode, *, renderer=None, **kwargs):
        """View a completed episode with a frame scrubber and no physics world.

        The caller owns the open Episode (and an optional EpisodeRenderer).
        Recorded video frames are used by default; supplying a renderer gives
        the panels newly rendered frames instead.
        """
        from ..recording.episode import Episode, EpisodeRef
        from ..recording.render import restore_effective_asset_irs
        from .remote import _VisualScene

        if isinstance(episode, EpisodeRef):
            owned = Episode(episode)
            try:
                viewer = cls.from_episode(owned, renderer=renderer, **kwargs)
            except BaseException:
                owned.close()
                raise
            viewer._owned_episode = owned
            return viewer
        world = _VisualScene(episode.scene(), 1)
        world.physics_assets = world.visual_assets

        def batch(value):
            if isinstance(value, Mapping):
                return {k: batch(v) for k, v in value.items()}
            return np.asarray([value])

        world._scene_values = batch(episode.metadata["sampled_scene"])
        restore_effective_asset_irs(world)
        viewer = cls(world, **kwargs)
        try:
            viewer._episode = episode
            viewer._episode_renderer = renderer
            viewer._scrub_lock = RLock()
            with viewer.server.gui.add_folder("Episode") as folder:
                viewer._folders.append(folder)
                viewer._scrubber = viewer.server.gui.add_slider("Frame (-1 = initial)", min=-1, max=len(episode)-1,
                                                                step=1, initial_value=-1)
                viewer._scrubber.on_update(lambda event: viewer.seek_episode(int(event.target.value)))
            viewer.seek_episode(-1)
        except BaseException:
            viewer.close()
            raise
        return viewer

    def seek_episode(self, index):
        """Display a recorded frame; ``-1`` selects the initial state."""
        from ..recording.episode import NP
        from ..recording.replay import _array_tree

        if not hasattr(self, "_episode"):
            raise RuntimeError("Viewer was not created from an episode")
        if not -1 <= index < len(self._episode):
            raise IndexError(index)
        with self._scrub_lock:
            if self._closed:
                return
            frame = self._episode.frame(index) if index >= 0 else {}
            packet = frame["state"] if frame else self._episode.initial
            if self._episode_renderer is not None:
                images = self._episode_renderer.seek(index if index >= 0 else None)
                images = {name: {key: to_numpy(value) for key, value in outputs.items()}
                          for name, outputs in images.items()}
            else:
                images = {name: {"rgb": image[None]} for name, image in frame.get("video", {}).items()}
            observation = _array_tree(frame.get("observation"), NP, None, batch=True)
            reward = None if not frame else np.asarray([frame["reward"]])
            state = _array_tree(packet["physics"], NP, None, batch=True)
            splats = self.world.sampled_splat_poses()
            self.update(state, observation=observation, reward=reward, images=images, splat_poses=splats)
            if self._scrubber.value != index:
                self._scrubber.value = index

    @property
    def url(self):
        return f"http://{self.server.get_host()}:{self.server.get_port()}"

    @property
    def paused(self):
        return self._pause.value

    def _mask(self, ids):
        if len(ids) == self.world.batch_size:
            return None
        mask = np.zeros(self.world.batch_size, dtype=bool)
        mask[list(ids)] = True
        return self.world.backend.asarray(mask, device=self.world.device)

    def poll_controls(self):
        """Return (reset_requested, single_step_requested) for an externally driven loop."""
        self._sync_selection()
        reset = step = False
        while True:
            try:
                item = self._control.get_nowait()
            except Empty:
                return reset, step
            if item == "reset":
                reset = True
            elif item == "step":
                step = True
                self._pause.value = True
    def _sync_selection(self):
        selected = int(self._env_select.value)
        if self._panel_env != selected:
            self._panel_env = selected
            self._last_panel = -float("inf")
            self._reset_history()
            if self._layout == "single":
                for env_id, handle in self._envs.items():
                    handle.visible = env_id == selected

    def _reset_history(self):
        for history, plot in self._histories.values():
            history.clear()
            plot.data = (np.arange(2), np.full(2, np.nan))

    def tick(self, action=None):
        """Service controls and update the viewer; return the env reset/step result, or None."""
        if self.env is None:
            raise ValueError("Viewer.tick requires an env")
        reset, step = self.poll_controls()
        result = None
        observation = reward = None
        if reset:
            result = self.env.reset()
            _, observation, info = result
            self._reset_history()
            self._last_panel = -float("inf")
        elif step or not self.paused:
            result = self.env.step(action)
            observation, reward, _, _, info = result
        if result is not None and "viewer" in info:
            self.update_remote(info["viewer"], observation=observation, reward=reward)
        elif self.world.is_built:
            self.update(observation=observation, reward=reward)
        elif result is not None:
            raise ValueError("A remote env must include a captured viewer frame in info['viewer']")
        return result

    def _update_links(self, state):
        poses = {}
        for links in self._links:
            if links.entity not in state:
                continue
            fields = state[links.entity]
            if links.entity not in poses:
                poses[links.entity] = to_numpy(self.world.body_poses(links.entity, state))
            body = poses[links.entity][:, links.indices]
            if links.slot is None:
                active = np.ones(len(self.env_ids), bool)
            elif links.entity == links.slot:
                active = to_numpy(fields[f.SLOT_CHOICE]) == links.choice
            else:
                active = to_numpy(fields[f.ACTIVE])
            if links.instances:
                self._update_instances(links, body, active)
            else:
                self._update_handles(links, body, active)
            links.previous, links.active = body, active.copy()

    def _update_instances(self, links, body, active):
        poses_changed = links.previous is None or not np.array_equal(links.previous, body)
        active_changed = links.active is None or not np.array_equal(links.active, active)
        if poses_changed:
            positions = (body[..., :3] + self._grid_positions[:, None, :]).astype(np.float32)
            rotations = body[..., 3:].astype(np.float32)
        for i, handle in enumerate(links.instances):
            if poses_changed:
                handle.batched_positions = np.ascontiguousarray(positions[:, i])
                handle.batched_wxyzs = np.ascontiguousarray(rotations[:, i])
            if active_changed:
                handle.batched_scales = active.astype(np.float32)
                handle.visible = bool(active.any())

    def _update_handles(self, links, body, active):
        prior = np.zeros_like(active) if links.active is None else links.active
        for env in np.flatnonzero(active != prior):
            for handle in links.handles[env]:
                handle.visible = bool(active[env])
        if links.previous is None:
            move = rotate = active[:, None] & np.ones(body.shape[:2], dtype=bool)
        else:
            change = body != links.previous
            show = (active & ~prior)[:, None]
            move = (change[..., :3].any(-1) | show) & active[:, None]
            rotate = (change[..., 3:].any(-1) | show) & active[:, None]
        for row, col in np.argwhere(move):
            links.handles[row][col].position = body[row, col, :3]
        for row, col in np.argwhere(rotate):
            links.handles[row][col].wxyz = body[row, col, 3:]

    def _update_surfaces(self, state):
        scene = self.server.scene
        for name, (kind, faces, live) in self._surfaces.items():
            values = state.get(name, {})
            key = f.PARTICLE_POS if kind == "particles" else f.VERTEX_POS
            if key not in values:
                continue
            positions = to_numpy(values[key])
            active = to_numpy(values[f.PARTICLE_ACTIVE]) if kind == "particles" and f.PARTICLE_ACTIVE in values else None
            if kind != "rod" and faces is not None and faces.size and int(faces.max()) >= positions.shape[1]:
                raise ValueError(f"Deformable {name!r}: vertex_pos does not match the rest topology")
            for i, (env_id, root) in enumerate(self._envs.items()):
                points = positions[i] if active is None else positions[i, active[i]]
                if kind == "rod":
                    rest, radius = self._rod_surfaces[name]
                    points, _ = surface_mesh(rest, points, radius)
                points = np.array(points, dtype=np.float32, copy=True)
                mesh = faces is not None and len(faces)
                if env_id in live:
                    previous, handle = live[env_id]
                    if np.array_equal(points, previous):
                        continue
                    if mesh:
                        handle.vertices = points
                    else:
                        handle.points = points
                else:
                    path = f"{root.name}/{_path(name)}"
                    if mesh:
                        handle = scene.add_mesh_simple(path, points, faces, side="double")
                    else:
                        handle = scene.add_point_cloud(path, points, (140, 176, 230), point_size=.008,
                                                       point_shape="circle", precision="float32")
                live[env_id] = points, handle

    def _update_splats(self, splat_poses):
        for name, handles in self._splats.items():
            if name in splat_poses:
                for handle, pose in zip(handles, splat_poses[name]):
                    handle.position, handle.wxyz, handle.visible = pose[:3], pose[3:], True

    def _update_debug(self, primitives):
        old = self._debug
        current = {}
        scene = self.server.scene
        for p in primitives:
            if not p.color[3]:
                continue
            for env_id in p.env_rows.keys() & self._envs.keys():
                root = self._envs[env_id]
                data = p.for_env(env_id)
                if data is None:
                    continue
                key = p, env_id
                if key in old:
                    current[key] = old.pop(key)
                    continue
                self._epoch += 1
                path = f"{root.name}/debug/{_path(p.name or p.kind)}_{self._epoch}"
                color = tuple(round(255 * c) for c in p.color[:3])
                if p.kind == "frame":
                    pose, scale = data["pose"], data["scale"]
                    current[key] = [scene.add_frame(path, axes_length=scale, axes_radius=.03 * scale,
                                                    position=pose[:3], wxyz=pose[3:])]
                elif p.kind == "points":
                    current[key] = [scene.add_point_cloud(path, data["positions"], color, point_size=data["size"],
                                                          point_shape="circle", precision="float32")]
                elif p.kind == "text":
                    current[key] = [scene.add_label(path, data["text"], position=data["position"], depth_test=True,
                                                   anchor="center-center")]
                else:
                    geometry = {k: value[None] if isinstance(value, np.ndarray) else value for k, value in data.items()}
                    current[key] = [scene.add_mesh_simple(f"{path}/{i}", tris.reshape(-1, 3),
                                    np.arange(tris.size // 3, dtype=np.uint32).reshape(-1, 3), color=color,
                                    opacity=rgba[3], side="double", cast_shadow=False)
                                    for i, (tris, rgba) in enumerate(surfaces(p.kind, geometry, p.color)) if tris.size]
        for handles in old.values():
            for handle in handles:
                handle.remove()
        self._debug = current

    def _trace_row(self, value):
        value = to_numpy(value)
        return value[self._panel_env] if value.ndim and len(value) == self.world.batch_size else value

    def _update_plots(self, observation, reward):
        values = {}
        if observation is not None:
            for label, path in self._plot_paths.items():
                value = observation
                try:
                    for i, key in enumerate(path):
                        if not isinstance(value, Mapping):
                            value = self._trace_row(value)
                            for index in path[i:]:
                                value = value[index]
                            break
                        value = value[key]
                    else:
                        value = self._trace_row(value)
                except (KeyError, IndexError, TypeError):
                    continue
                values[label] = value
        if reward is not None and self._plot_reward:
            values["Reward"] = self._trace_row(reward)
        for label, value in values.items():
            value = np.asarray(value)
            if value.size != 1:
                continue  # Choose a scalar observation (or a vector component).
            history, plot = self._histories[label]
            history.append(float(value.item()))
            if len(history) >= 2:
                plot.data = (np.arange(len(history)), np.asarray(history))

    def _update_images(self, images, row):
        for (name, key), handle in self._images.items():
            image = images.get(name, {}).get(key)
            if isinstance(image, dict):
                image = image.get(row)
            elif image is not None:
                image = image[row] if len(image) > row else None
            if image is not None:
                handle.image = to_numpy(image)
                handle.visible = True
            else:
                handle.visible = False

    def update(self, state=None, *, observation=None, reward=None, images=None, primitives=None, splat_poses=None):
        """Publish one frame. Supplied state/images are packed in ``env_ids`` order.

        With no supplied images, render panel cameras for the selected env at
        ``camera_hz``. Pass an empty mapping to skip local camera rendering.
        The environment loop retains ownership of simulation stepping.
        """
        if self._closed:
            raise RuntimeError("Viewer is closed")
        self._sync_selection()
        if state is None:
            if not self.world.is_built:
                return
            state = self.world.state(mask=self._mask(self.env_ids))
        if primitives is None:
            primitives = self.world.viz.primitives()
        if splat_poses is None and self._splats and self.world.is_built:
            splat_poses = self.world.sampled_splat_poses(list(self.env_ids))
        with self.server.atomic():
            self._update_links(state)
            self._update_surfaces(state)
            self._update_splats(splat_poses or {})
            self._update_debug(primitives)
            self._update_plots(observation, reward)
            if images is not None:
                self._update_images(images, self._row[self._panel_env])
        if (images is None and self._images and self.world.is_built and self.world.render_pipeline is not None
                and monotonic() - self._last_panel >= self._camera_dt):
            self._last_panel = monotonic()
            frames, _ = self.world.render_pipeline.render_with_rows(self._camera_keys, self._mask((self._panel_env,)))
            self._update_images(frames, 0)
        self.server.flush()

    def update_remote(self, frame, *, observation=None, reward=None):
        """Display a frame from ``capture_frame`` carried in a UniEnv subscription event."""
        from .remote import unpack_frame

        self.update(**unpack_frame(frame, self.env_ids), observation=observation, reward=reward)

    def close(self):
        if self._closed:
            return
        self._closed = True
        self._unsubscribe()
        if getattr(self, "_owned_episode", None) is not None:
            self._owned_episode.close()
        if self._owns_server:
            self.server.stop()
        else:
            self.server.scene.remove_by_name(self._root)
            for folder in self._folders:
                folder.remove()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
