# Visualization

UniEnv Sim has three visualization pieces, all in `unienv_sim.viz` and all backend-independent:

- **Debug drawing** (`world.viz`): arrows, frames, points, lines, spheres, meshes and text in world coordinates, per environment. It is opt-in.
- **The depth-aware overlay**: composites debug drawings into camera images for renderers that can't draw them natively.
- **The browser viewer** (`Viewer`, built on [viser](https://viser.studio)): every backend's scene, from its visual assets and L0 state.

## Debug drawing is opt-in

`world.viz` calls do nothing, and cost nothing, unless a consumer is enabled:

| Consumer | Enabled by |
| --- | --- |
| A camera's `rgb_debug` output | Listing `"rgb_debug"` in a `CameraSpec.outputs` |
| The viewer | Creating a `Viewer` for the world |
| A native window or any other reader | `unsubscribe = world.viz.subscribe()`, then reading `world.viz.primitives()` |

When enabled, each primitive reaches every consumer. Drawings appear only in `rgb_debug`, **never in `rgb`**, so training data and datasets stay clean.

## The drawing API

```text
world.viz.arrow(start, end, color=(1, 0, 0, 1), width=0.005, mask=None, persistent=False, name=None)
world.viz.frame(pose, scale=0.1, ...)
world.viz.points(positions, color=..., size=0.005, ...)
world.viz.lines(segments, color=..., width=0.003, ...)
world.viz.sphere(center, radius, color=..., ...)
world.viz.mesh(vertices, faces, color=..., ...)
world.viz.text(position, text, color=..., ...)
world.viz.clear(name=None)
```

- Coordinates are world metres; poses are xyz + wxyz; colors are RGBA in [0, 1].
- Geometry can be shared by all selected environments or carry a leading batch axis, either for every env or packed in mask order.
- `mask` is a boolean `(num_envs,)` array selecting the environments a drawing appears in.
- A **transient** drawing lasts one control frame: `make_env` expires the previous frame's drawings before each step and reset. To include a transient drawing in a camera observation, issue it from inside the control step (a node's pre- or post-step hook). A **persistent** drawing stays until `clear(name)` or `clear()`.
- When driving a world directly, call `world.viz.end_frame()` once every renderer and viewer has read the frame.

## Native pass or overlay

The `rgb_debug` output is produced in one of two ways:

| Path | How | Who |
| --- | --- | --- |
| Native separate pass | The renderer renders once without and once with the debug geometry in its own scene, so occlusion and lighting are right for free. Declared as `debug_draw_separate_pass`. | MuJoCo (both renderers; meshes are wireframes, and text needs classic GL) |
| Overlay | The core rasterizes the primitives with the camera's intrinsics and extrinsics and composites them where they are **nearer than the scene depth**, so an arrow behind the robot is hidden. Needs `rgb`, `depth` and explicit `Intrinsics`. NumPy on CPU; Warp on CUDA with the `overlay` extra. | Any renderer that provides depth, including the reference renderer |

`"rgb_debug": None` uses the default renderer's separate pass when it has one, and the overlay otherwise; `"rgb_debug": "overlay"` forces the overlay; a renderer name forces that renderer's native pass. Both paths draw with 2×2 coverage sampling, and only the nearest debug surface at each sample blends with the scene image.

Native passes use the [lighting rig selected for their renderer variant](lighting-and-alternatives.md). The overlay does not light the primitives; it inherits the clean RGB image and its lighting metadata, even if a different variant supplies depth. Browser scene meshes are a separate view; use the viewer's camera panels to inspect the backend's lit RGB output.

## The viewer

`Viewer(world, env=None, *, mask=None, layout="grid", max_envs=32, spacing=2.0, instanced=False, cameras=..., plots=...)` opens a viser server, by default on `127.0.0.1`. It builds one mesh per link from the visual assets (exported once as GLB) and updates link poses from `body_pose`, or from forward kinematics when a backend doesn't fill it. So it shows any backend the same way, including a remote one.

- **Envs**: a boolean `mask` selects the environments sent to the browser (32 at most by default); `layout="grid"` lays them out side by side, `layout="single"` shows one at a time, and `instanced=True` shares GLBs across a large grid.
- **Panels**: RGB camera images of the selected env, plots of observation paths and reward, and reset / pause / step buttons.
- **Driving**: with an env attached, `viewer.tick(action)` steps it, handling the buttons on the calling thread. To attach read-only to an existing loop, use `Viewer(world)` and call `viewer.update(observation=..., reward=...)`; `viewer.poll_controls()` and `viewer.paused` let a loop handle the buttons itself.
- **Remote**: `capture_frame(world, ...)` (in `unienv_sim.viz.remote`) packs a frame into a step's `info`, and `Viewer.from_scene(scene, num_envs=...)` rebuilds the scene in a render-free viewer process that calls `viewer.update_remote(frame)` from UniEnv's remote subscriptions.

The viewer shows only active slot choices and updates deformable meshes from `vertex_pos`. Runtime material or scale randomization, USD particle-field splats and an episode scrubber are not part of it yet.

See [Debug Drawing and the Viewer](../guides/debug-drawing-and-viewer.md) for runnable examples of all three pieces.
