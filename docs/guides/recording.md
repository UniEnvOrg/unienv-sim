# Recording and replay

Use `RecordingNode` with `make_env`. State, not video, is the source of truth.
Install `unienv-sim[recording]` and use UniEnvPy **nightly** (main `0cada555f` or later for
`BatchedReplayBuffer` and bulk native reads).
Recording-only dependencies load when you record or export, not when you import the simulator.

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

A recorder writes one HDF5-backed dataset under `directory/run-<utc>-<uuid8>/` for all lanes.
A reload that changes the step schema closes this dataset and starts a new one. A call to
`env.step()` appends one batch. Readers see contiguous segments in episode completion order,
not the physical time-major layout. `record.episodes` lists `EpisodeRef(dataset, id)` values,
**not paths**. An ID is local to a dataset and is not the environment index.

CPU MuJoCo and standalone MJWarp store `coupling_active` for **every** entity
with IR joint couplings, including existing mimic grippers. This adds a bool
vector of length `len(ir.couplings)` to each lane's canonical initial and
per-step state. Older recordings still play individually. A recorder starts
a new dataset rather than resuming one from a previous run. Keep old and new
schemas separate when batching episodes in `EpisodeRenderer` or exporting a
common full-state feature layout: these operations require matching keys.

The recorder samples its lane mask at episode boundaries. Changing `record.mask` does not cut
an active episode or start recording a lane halfway through an episode. Masked resets close
only affected rows. In automatic mode an episode ends on reset, reload, termination,
truncation or close. A terminated or truncated lane waits for reset before recording again. No empty episode is published. Step `i` stores the **action applied** and the **resulting** state, reward, termination/truncation, `success` and `info`; the initial state is in the once-per-episode record. `observations=True` stores non-image observations; a string or sequence selects top-level keys. `level="L0"` means kinematics/geometry, while L1 additionally captures portable actuation and controller state. `level="L2"` adds a same-backend native checkpoint.

The episode manifest records the versioned frozen `SceneSpec` and element ownership, selected asset sources and (for portable recordings only) asset content hashes, material/lighting/native-element/build provenance, backend and simulator versions, source env index, seed stream and phase counters, sampled scene values and outcome. References point to source files and cached artifacts; this is **not** a self-contained asset bundle. Keep the sources and licenses with the dataset if you need to move it. The recorder snapshots numeric camera and lighting values by default when cameras are present, so edits and sampled per-row poses survive replay. `include_render=False` opts out. Unsupported `info` objects must be made JSON-compatible; non-finite floats are tagged. Per-step `info` is limited to 16,384 JSON characters.

New portable recordings check canonical physics assets with replay hash v3. It picks a consistent quaternion sign for each asset pose (the first `w, x, y, z` component of magnitude greater than `1e-9` is positive) before rounding floating-point values to `1e-9`. Referenced resource bytes still have to match exactly. Older recordings retain their original checks: v2 rounds without changing quaternion signs, and unversioned recordings compare exact hashes. Re-record on v3 to tolerate sign differences between importers. Asset and export cache keys are unchanged.

Portable physics asset hashes cover the canonical IR and its resource bytes **before** backend-specific source selection. For example, a robot recorded with Genesis collision hulls can be rendered in MuJoCo without treating the hulls as part of its canonical geometry. Selected sources remain in the manifest. Older episodes that hashed a backend-specific representation still need its source files to reproduce and verify that hash.

### Command latency

When [command latency](../concepts/controllers.md#command-latency) is enabled,
`episode.frame(i)["command_latency"][node_name]` contains four vectors over that
node's actuators in canonical order: the physical `target` issued at this step, total `delay_ticks`,
`switch_tick` within the destination control interval, and `effective_tick` from the
start of the episode (zero-based). Commands still in the FIFO at episode end may
have an effective tick beyond the last recorded frame. The target actually applied
at the end of each step is part of the ordinary physics state.

`episode.metadata["build_report"]["command_latency"][node_name]` identifies the
`entity` and ordered `actuators`. Actuators outside the node's scope are omitted.
Use the same node names, configuration and tick size for `action_replay`.
Older recordings keyed by entity are accepted with one latency node per entity;
replay projects the full-entity vectors onto its claimed actuators. Replay restores
the recorded delay ticks instead of relying on a fresh jitter draw: the original
lane may have been reset separately. The FIFO starts from the recorded initial
targets. Seeking a single physics frame is not a checkpoint of pending commands.

### Saving and recovery

Ending an episode assigns its ref; **the next save makes it loadable**. The defaults are
`save_steps=1000` vector steps or `save_seconds=60` elapsed seconds, whichever comes first,
checked after each step. `None` disables the corresponding trigger. Even with both disabled,
`env.close()` and dataset rotation save the completed episodes. Always close the environment.

Each save flushes storage and episode records, then atomically replaces the dataset metadata.
Only ended episodes listed there are visible. After interruption, reopen the dataset using the
last published metadata. Unpublished rows, unfinished episodes and temporary metadata files
are ignored. The crash tests kill the writer between saves and just before metadata replacement.
This is **not** power-loss protection or a transaction over mutable HDF5 files: storage corruption,
a failed write after append, or a failure after one of several independent recorders has written
cannot be rolled back. There is no cross-recorder atomicity.

```python
from unienv_sim.recording import Episode, export_episode

ref = record.episodes[0]
with Episode(ref) as ep:                 # equivalent: Episode(ref.dataset, ref.id)
    print(ep.metadata["env_index"], len(ep))
export_episode(ref, "one-episode")       # new directory, legacy one-segment format
with Episode("one-episode") as legacy:  # existing legacy directories also work
    print(legacy.frame(0)["reward"])
```

`StateReplay`, `NativeReplay`, `EpisodeRenderer`, `Viewer.from_episode`, `action_replay` and
`replay_gate` accept refs as well as open episodes. Close replay objects that own a reader,
for example with `with StateReplay(world, ref) as replay:`. When passing open episodes,
keep them open for the duration of playback.

### Extra fields and manual decisions

Declare optional single-lane NumPy `DictSpace` schemas with `Extras(step=..., episode=...)`.
Stage a full-world batch before each step, including inactive rows. Numeric leaves must have
the declared dtype and shape with one leading batch dimension. Backend arrays (e.g. Torch)
are copied to host before validation. Use explicit validity flags for sparse signals. Text is
stored as variable-length UTF-8; `TextSpace` limits still apply. For sparse state annotations,
local state 0 is the initial state and state 1 follows the first action.

```python
import json
import numpy as np
from unienv_interface.backends import NumpyComputeBackend as NP
from unienv_interface.space import BinarySpace, BoxSpace, DictSpace, TextSpace
from unienv_sim import make_env, make_world
from unienv_sim.conformance.scenes import arm_scene
from unienv_sim.nodes import ActuatorTargetNode, RecordingNode
from unienv_sim.recording import Episode, Extras

world = make_world(arm_scene(), physics="reference", num_envs=2, seed=4)
schema = Extras(
    step=DictSpace(NP, {"score": BoxSpace(NP, 0., 1., dtype=np.float32, shape=()),
                        "valid": BinarySpace(NP, shape=())}),
    episode=DictSpace(NP, {"notes": TextSpace(NP, 4096)}),
)
rec = RecordingNode(world, directory="runs/manual", extras=schema,
                    episode_decision="manual", strict=True)
with make_env(world, [ActuatorTargetNode(world, "targets", "arm"), rec]) as env:
    env.reset()
    rec.stage({"score": np.array([.9, .2], np.float32), "valid": np.array([True, True])})
    env.step(np.zeros((2, 2), dtype=env.action_space.dtype))
    rec.accept([0], {"notes": [json.dumps({"review": "pass"})]})
    rec.discard([1])
    env.reset()  # both lanes decided; closing now publishes only lane 0
with Episode(rec.episodes[0]) as ep:
    print(ep.extras["step"]["score"], ep.extras["episode"]["notes"])
```

`stage()` applies once. Staging twice raises; `clear_staged()` cancels the pending payload.
A missing stage writes zeros and empty strings, or raises before physics with `strict=True`.
A failed simulation step clears staged data and writes no row. In automatic mode the recorder
fills declared episode extras with zeros and empty strings.

In **manual mode**, disable auto-reset for recorded lanes. Termination or truncation pauses
a lane without ending the episode. `accept(lanes, records)` supplies episode extras in the
order of `lanes` (omit records if no episode fields were declared). Accepting a still-running
lane ends it at its last recorded step with reason `accepted`. `discard(lanes)` leaves dead
space but no readable episode. Decided lanes stay inactive until reset. Reset or reload of an
undecided lane raises **before** changing the world; `mask=None` affects all lanes. Closing
drops undecided episodes rather than accepting them.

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

For rigid or [cloth](../backends/isaac-lab.md#split-ovrtx-cloth) replay on
`ovphysx.ovrtx` or `isaaclab-newton.ovrtx`, `EpisodeRenderer` defaults to
`reset_history="discontinuous"`. The first `seek`, jumps, repeated frames and
returns to `None` clear OVRTX's temporal history. Sequential playback (including
`None` → `0`) keeps it for denoising. Use `"always"` for independent frames or
`"never"` to suppress seek resets at the risk of ghosting. This also works on a
renderer host. Camera and lighting changes may still reset native history.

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

No RGB streams are stored unless requested. `RecordingNode(..., video=("front",))` captures RGB from that camera for recorded rows; on dataset close the UniEnv writer produces one LeRobot video bundle for all published episodes in the dataset’s `video/` directory. Keep requested RGB resolutions even and the control rate an integer FPS for encoding. The underlying RGB samples remain in the episode buffer so you can export them with other features or view them later.

`export_lerobot(ref.dataset, output_dir)` exports the whole dataset on demand; pass a list
of refs or open episodes instead to select segments. Numeric step extras become ordinary
`extras.<path>` frame features even with an explicit feature projection. Text step extras
and all episode extras go into `meta/unienv_extras.json` in exported episode order.

`export_lerobot([ep, ...], output_dir, videos=True)` exports compatible episode spaces via `unienv_data.integrations.lerobot_writer`, with task text and `meta/unienv_episodes.json` provenance. The recording’s `build_report.assets_provenance` lists asset refs, versions, content digests, licences and attribution per consumer and entity, including each composite part. Local digests describe the files used at build time, but do not pin replay. Opening a package directory reads licence and attribution declarations from its `package.toml` or staged `package.json` without treating them as verified identity. LeRobot exports collect asset licences and attribution in `meta/info.json` and the dataset card, and set `non_commercial` when any recorded asset or part has a non-commercial restriction. For older episodes, export uses any licence evidence embedded in the recorded scene without resolving live assets. The UniEnv buffer retains the authoritative state/info when the LeRobot format lacks a feature. `features=` selects a projection, e.g. a policy's action and observation fields rather than all eligible arrays.

## Runnable example

```python
--8<-- "examples/recording.py"
```

Run `python examples/recording.py` for the reference backend. Add `--video --lerobot` for export, or `--renderer blender.cycles --render-python /path/to/blender-environment/bin/python` for render-only hosted Blender.

The episode records the [native options](native-options.md) observed at build
in both the frozen scene metadata and its separate build report.
