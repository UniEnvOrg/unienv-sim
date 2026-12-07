# Debug Drawing and the Viewer

This guide draws debug geometry into camera images on two backends and opens the browser viewer. The [Visualization](../concepts/visualization.md) page explains the pieces.

## Debug drawing in camera images

Add `"rgb_debug"` to a camera's outputs. That alone enables `world.viz`; without a consumer, every `viz` call is a no-op.

```python
--8<-- "examples/debug_drawing.py"
```

Output:

```text
mujoco mujoco.gl debug pixels per env: [177 128]
reference overlay debug pixels per env: [228 182]
enabled: False
enabled: True ['points']
enabled: False
```

Left, the clean `rgb`; right, `rgb_debug`. Top: MuJoCo's native separate pass. Bottom: the core's depth-tested overlay on the reference renderer. The green sphere is masked to env 0, so env 1 shows fewer debug pixels; the arrow passes in front of the pedestal and is drawn over it.

!!! bug "Known issue: arrow length in MuJoCo's native pass"
    On `main`, MuJoCo's native debug pass draws arrows, and the axes of `frame`, at **half** their length: in the image above, the native arrow (top) ends halfway, while the overlay (bottom) draws the full 0.4 m. Lines, points, spheres, meshes and the overlay are drawn at the right size. Until this is fixed, route `rgb_debug` to `"overlay"` when arrow lengths matter. The conformance kit checks that the debug pass never reaches `rgb`, not the drawn geometry, so it does not catch this.

![rgb and rgb_debug on MuJoCo (top) and the reference renderer (bottom)](../img/debug-drawing.png)

Points to remember:

- Drawings never reach `rgb`.
- Persistent drawings (`persistent=True`) stay until `clear(name)`; transient ones last one control frame, so issue them from a node's step hook if they should appear in that step's camera observation.
- The overlay needs `rgb`, `depth` and explicit `Intrinsics`. It runs in NumPy on CPU, or in Warp on CUDA with the `overlay` extra.

## The viewer

Install the `viz` extra. The viewer serves a page on `127.0.0.1`; on a remote machine, forward the port over SSH (`ssh -L 8080:127.0.0.1:8080 host`) rather than opening it publicly.

```python
--8<-- "examples/viewer.py"
```

The script prints the URL and steps 100 times through `viewer.tick(action)`, which handles the page's reset, pause and step buttons on the calling thread. The page shows the four arms in a grid, the camera image of the selected env, and a plot of the elbow position (`plots` maps a label to an observation path: node, key, then component).

To watch a loop you don't want the viewer to drive, create `Viewer(world)` without an env and call `viewer.update(observation=obs, reward=reward)` after each step. `viewer.poll_controls()` and `viewer.paused` let your loop honor the buttons itself.

## Watching a remote simulation

Simulation and viewer can run in different processes, or on different machines, through UniEnv's remote execution:

- In the simulator process, attach a frame to the step result with `capture_frame(world, mask=..., cameras=[...])` from `unienv_sim.viz.remote`, and publish ordinary step results with `RemoteServer.publish`.
- In the viewer process, rebuild the scene without rendering via `Viewer.from_scene(scene, num_envs=..., mask=...)`, subscribe with a `RemoteClient`, and call `viewer.update_remote(info["viewer"], observation=..., reward=...)` for each step event.

Match the viewer's env selection to the streamed mask. Camera images are streamed only when you list cameras, so a training host renders nothing extra. Keep a `world.viz.subscribe()` open on the simulator if the remote viewer is the only debug-drawing consumer.
