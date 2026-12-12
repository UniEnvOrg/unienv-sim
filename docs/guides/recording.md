# Recording and replay

Use `RecordingNode` with `make_env`. The node stores **state as the source of truth** in UniEnvPy's segmented `ReplayBuffer`. Install the `unienv-sim[recording]` extra and use a UniEnvPy release or checkout with ReplayBuffer episode records and the LeRobot writer. Recording-only dependencies are loaded when you record or export, not when you import the simulator.

The recorder writes bounded HDF5 blocks to hidden staging directories alongside
the requested output. A completed episode is published with an atomic rename.
Unfinished episodes are not replayable; a later recorder removes abandoned
staging but does not touch other active recorders or completed episodes.

```python
from unienv_sim.nodes import RecordingNode

record = RecordingNode(world, directory="runs/reach", observations=True, level="L1",
                       task="Reach the joint target")
env = make_env(world, [controller, task, record])
# Normal reset()/step() calls. A mask can select which environments to record.
env.reset(seed=4)
env.step(action)
env.close()  # finalize open episodes; terminal/truncated rows finalize independently
print(record.episodes)
```

## Episode contract

Each completed row has its own on-disk buffer. Masked resets close only the selected rows; they do not split another row's episode. An episode can end at a reset, reload, termination, truncation or close. No empty episode is published. Step `i` stores the **action applied** and the **resulting** state, reward, termination/truncation, `success` and `info`; the initial state is in the once-per-episode record. `observations=True` stores non-image observations; a string or sequence selects top-level keys. `level="L0"` means kinematics/geometry, while L1 additionally captures portable actuation and controller state. `level="L2"` adds a same-backend native checkpoint.

The episode manifest records the versioned frozen `SceneSpec` and element ownership, selected asset sources and (for portable recordings only) asset content hashes, material/lighting/native-element/build provenance, backend and simulator versions, source env index, seed stream and phase counters, sampled scene values and outcome. References point to source files and cached artifacts; this is **not** a self-contained asset bundle. Keep the sources and licenses with the dataset if you need to move it. The recorder snapshots numeric camera and lighting values by default when cameras are present, so edits and sampled per-row poses survive replay. `include_render=False` opts out. Unsupported `info` objects must be made JSON-compatible; non-finite floats are tagged. Per-step `info` is limited to 16,384 JSON characters.

Portable physics asset hashes cover the canonical IR and its resource bytes **before** backend-specific source selection. For example, a robot recorded with Genesis collision hulls can be rendered in MuJoCo without treating the hulls as part of its canonical geometry. Selected sources remain in the manifest. Older episodes that hashed a backend-specific representation still need its source files to reproduce and verify that hash.

## State replay and rendering without physics

```python
from unienv_sim.recording import Episode, EpisodeRenderer, StateReplay

with Episode(record.episodes[0]) as ep:
    # target_world is built and can use a different physics backend.
    replay = StateReplay(target_world, ep, env_index=0)
    replay.seek(None)  # initial state
    replay.seek(0)     # after the first recorded action; does not step

    with EpisodeRenderer(ep, "blender.cycles", render_host=blender_host) as renderer:
        rgb = renderer.seek(0)["front"]["rgb"][0]
```

State replay compares per-env spaces with `check_compatible()` before writes, including coordinates, units, masks and metadata for slot and deformable state. Canonical asset content hashes are also checked by default (`verify_assets=False` opts out), and optional derived fields are not written into another solver. Render snapshots are separately validated before applying state. Use `restore_render=False` if the target world intentionally has other or no cameras. A valid state replay is exact in canonical coordinates, not in pixels or native solver internals. Some valid state transitions still require a compatible slot/reload mode.

`EpisodeRenderer` composes only the selected renderer roles. It takes batched L0 poses, uses canonical FK when necessary, restores camera/light values and builds the same render pipeline as split rendering. The source physics simulator is never constructed or stepped; renderers may still use their own internal dependencies. `outputs={"front": {"rgb": None, "depth": None}}` requests passes beyond RGB. Capabilities and fallback policies still apply, and native physics or fused-only compositor contributions are not replayed. Use a `HostConfig` for Blender's Python environment as for any split renderer.

If the renderer requires an opt-in to rebuild lighting resources, replay checks the recorded lighting when it opens. A static field equal to the built scene needs no update. A differing or randomized field requires enabled runtime control on that renderer; otherwise opening fails before the first seek.

To bake editable animation instead of rendering frames, see [Edit a recording in Blender](blender-recording-export.md).

`Viewer.from_episode(ep, port=8080)` opens a frame slider, with `-1` for the initial state. It can display saved RGB or accept `renderer=playback` for fresh camera images. The caller owns both the `Episode` and the optional `EpisodeRenderer`; keep them open until the viewer closes.

## Native-only recording and two-pass rendering

Use `RecordingNode(world, directory=..., level="L2", canonical=False)` to store native checkpoints
without extracting portable physics every step. Camera/light snapshots, step metadata and any explicitly
requested observations or video are still recorded. The native capture is device-native; the HDF5 writer
necessarily transfers recorded data to host storage. To keep ordinary cross-backend playback available,
leave `canonical=True` (the default) to record both native and canonical state. Genesis's upstream checkpoint is indivisible: for
`RecordingNode(level="L2")`, build Genesis with `num_envs=1`. For larger Genesis batches, record L0/L1 per environment or save the entire batch
with `native_state()` outside the per-environment recorder.

```python
from unienv_sim.recording import Episode, EpisodeRenderer, NativeReplay

# Build a local physics world matching the episode's backend, options, assets,
# sensors and controller layout. It need not have the original batch size
# where the selected backend supports masked replay.
with Episode(path) as ep:
    replay = NativeReplay(physics_world, ep, env_index=0, restore_render=False)
    replay.seek(0)            # no physics step
    portable = replay.state() # derives L0/L1 for the restored row
    with EpisodeRenderer(ep, "blender.cycles", render_host=blender_host,
                         native_replay=replay) as renderer:
        image = renderer.seek(0)["front"]["rgb"][0]
```

`NativeReplay` loads native arrays as-is and checks the destination's field schema and index bounds,
not the scene, assets or solver options. The backend and engine versions in the manifest are informational;
a version difference can warn but does not prevent replay. Use the same scene and backend: a different
scene with a compatible array layout can load but gives undefined physics. Rebuild the same observation and
controller declarations so the expected leaves exist. The last solver sample is available to sensors when the
[backend supports it](../concepts/state.md#native-checkpoints). `StateReplay` and the action replay gate require
a portable packet. `EpisodeRenderer` uses `NativeReplay` to derive portable geometry and restores the
camera/light packet separately.

**MuJoCo CPU:** for an ordinary rigid `Contact` component, opt into the dense native net-force
sensor at build time if capture cost matters:

```python
from unienv_sim_mujoco.components import Contact

contact = Contact(physics_world, "contact", "box", native_force=True)
```

With the default lazy contact reducer, step + L2 capture was 2.37 ms versus 0.85 ms for step + portable
state in the 32-environment review fixture. With the dense sensor it was 0.43 ms versus 0.94 ms. L2 recording
never enables it automatically: the sensor changes what the simulator computes in every step and does not
cover flex, park slots or late-bound components. In a 32-environment CPU fixture, the dense sensor added about **6 µs per step** (+2.5%, 235 → 241 µs). This guidance is for MuJoCo CPU, not Genesis's `native_force` option.

## Action replay and the task gate

`action_replay(env, ep)` resets a compatible one-row task environment, writes the initial state, then applies each action in order. It does not overwrite intermediate physics with recorded poses. The environment factory must reproduce task/controller configuration and non-state randomized physics properties; the recorded sampled values and seed provenance are available for that purpose. Replay does not restore native contacts, warm-start buffers or hidden simulator RNG. Use an L1 demonstration for tasks with controller state.

`replay_gate(make_task_env, episodes, noop_action=hold)` runs each demonstration twice on its **source** physics backend and once with a task-appropriate no-op. The default success threshold is 0.8; any no-op success fails the gate. The two action replays must agree on success/termination, rewards and L0 traces within the requested tolerance. `make_task_env(ep)` returns a fresh environment without another recorder. Supply a true neutral action for your task: e.g. hold the current joint positions in **actuator order**, not necessarily zero absolute targets. Use `record_property("replay_gate", asdict(result))` in a pytest conformance test to publish the metrics.

## Video and LeRobot

No RGB streams are stored unless requested. `RecordingNode(..., video=("front",))` captures RGB from that camera for recorded rows; on completion the same UniEnv writer produces a LeRobot video bundle in the episode's `video/` directory. Keep requested RGB resolutions even and the control rate an integer FPS for encoding. The underlying RGB samples remain in the episode buffer so you can export them with other features or view them later.

`export_lerobot([ep, ...], output_dir, videos=True)` exports compatible episode spaces via `unienv_data.integrations.lerobot_writer`, with task text and `meta/unienv_episodes.json` provenance. The recording’s `build_report.assets_provenance` lists asset refs, versions, content digests, licences and attribution per consumer and entity, including each composite part. Local digests describe the files used at build time, but do not pin replay. Opening a package directory reads licence and attribution declarations from its `package.toml` or staged `package.json` without treating them as verified identity. LeRobot exports collect asset licences and attribution in `meta/info.json` and the dataset card, and set `non_commercial` when any recorded asset or part has a non-commercial restriction. For older episodes, export uses any licence evidence embedded in the recorded scene without resolving live assets. The UniEnv buffer retains the authoritative state/info when the LeRobot format lacks a feature. `features=` selects a projection, e.g. a policy's action and observation fields rather than all eligible arrays.

## Runnable example

```python
--8<-- "examples/recording.py"
```

Run `python examples/recording.py` for the reference backend. Add `--video --lerobot` for export, or `--renderer blender.cycles --render-python /path/to/blender-environment/bin/python` for render-only hosted Blender.

The episode records the [native options](native-options.md) observed at build
in both the frozen scene metadata and its separate build report.
