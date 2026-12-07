# Recording and Replay

State is the source of truth for recordings: per step, the action and the [L0 / L1 state](../concepts/state.md); images only when you ask for them, since state plus scene can regenerate them. Recordings use UniEnv's replay buffers and storage, which already carry spaces and metadata.

!!! note "No recording node yet"
    A dedicated recording node (per-episode scene, asset hashes, seeds, backend versions and outcome, with LeRobot export through `unienv_data`) is designed but not on `main`. Today you record with the pieces below: `world.record_state()`, `world.write_record_state()` and UniEnv's `ReplayBuffer`.

## Two kinds of replay

- **State replay** writes each recorded state back and renders it. It is exact on any backend, because nothing is re-simulated, so the same episode can be re-rendered with any renderer at any time.
- **Action replay** starts from the first recorded state and re-simulates the recorded actions. It diverges across backends, as physics differs; on the same MuJoCo binary and settings, a clean reset replays bitwise.

The [compatibility rule](../concepts/state.md#the-compatibility-rule) says when a state recorded on one backend can be written to another: `check_compatible(recorded_space, world.state_space)` before you start.

If the scene uses [ranked asset sources](importing-assets.md#ranked-source-files), record the selections as well as the scene. `world.asset_report()` returns the choice for each physics or renderer consumer and entity. Call `selection.to_metadata()` on each source entry for a JSON-ready record. The optional `materials` report is already JSON-ready. Camera output metadata already includes the relevant choices under `asset_sources`; a replay on another backend can legitimately choose a different source with the same canonical state layout.

## Example

Record the L1 state and a moving camera in env 0 on MuJoCo into an HDF5-backed `ReplayBuffer`, then replay it by state on the reference backend and render segmentation frames:

```python
--8<-- "examples/recording.py"
```

Output:

```text
recorded steps: 40
replayed: [-0.906  0.703] recorded: [-0.906  0.703]
frames: 40 (64, 96)
replayed camera x: 0.59
```

Notes on the example:

- The episode manifest stores the [frozen scene](../concepts/scene-composition.md), including element owners and [effective native options](native-options.md), and the build report with native element dispositions and sensor configuration. State replay on the reference backend ignores the MuJoCo IMU elements.
- The buffer's sample space is the **per-environment** schema: `next(iter(sbu.unbatch_spaces(world.record_state_space())))` from `unienv_interface.space.space_utils.batch_utils`. `buffer.extend` takes a batch of rows, here one row for env 0.
- `record_state(level="L1")` keeps joint targets and controller warm starts, so control can resume mid-episode; `level="L0"` is enough for re-rendering. Runtime camera and lighting values are stored under `render`, alongside the transferable `physics` state. If you first edit the render state during recording (without `runtime_control=True`), pass `include_render=True` to both `record_state_space` and `record_state` to keep the schema fixed.
- `buffer[t:t + 1]` is a batch of one state, written to a one-env world as is via `write_record_state`. Use the same camera and lighting definitions in the replay world; a different renderer may still choose a different lighting alternative.
- The render pipeline's `schedule` and `observation` are what `CameraNode` calls after a step; calling them directly renders a written state without stepping.

Recordings are ordinary UniEnv replay buffers, so everything in UniEnv's [replay buffer and storage guide](https://unienvorg.github.io/UniEnv/guides/replay-buffers-and-storage/) applies: other storages, episode records, samplers and dataset adapters.
