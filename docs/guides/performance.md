# Improving Simulation Performance

Measure the work your policy actually needs. A physics **tick** (`world.step()`) is not a **control step** (`env.step(action)`), which can run several ticks and collect observations. Warm up first and wait for GPU results at the end of each timed block.

**What's already fast?** CPU MuJoCo keeps multiple environments in a persistent `Batch`. MJX vectorizes physics across environments, and MJWarp can replay a captured GPU graph. OVRTX images already stay on the GPU. Before changing solver settings, compare physics alone with your full control loop.

The examples below are warm wall times in **milliseconds for the whole batch**, not per environment. They use 64 environments unless noted, on Xeon Gold 6154 CPUs and an RTX PRO 6000 Blackwell Max-Q. These are comparisons on specific scenes at revision `8a8c60e01`, not promises or savings to add together.

## Keep MuJoCo batched

On multi-environment CPU MuJoCo worlds, even **reading** `world.native` switches to live per-row `MjData` until a full reload. On a two-joint arm, keeping Batch active reduced a target write, tick and joint observation from **3.19 to 0.26 ms**. Choose the least access you need:

- `model, data = world.native_snapshot(0)` gives a detached snapshot of row zero. Editing it won't change the world.
- `model = world.native_model(0)` gives only that row's model, detached while batched.
- `batch = world.native_batch` gives the live Batch, not individual `MjData` objects. Don't mutate it during stepping or rendering.

Use `world.native` if you really need live per-row edits. Single-environment worlds already use `MjData`.

### Tune the worker count

Pass `options={"adapter": {"threads": 16}}` to `make_world` to set CPU MuJoCo's worker count. On the same arm, a physics tick took **0.277 ms with one worker, 0.087 with eight (the default here), and 0.069 with sixteen**. Try several counts under your actual load. More workers can slow other jobs, especially with several simulator processes.

## Group physics substeps

If a command stays fixed for 20 ms, you can run ten 2 ms solver steps inside one backend call. **You don't need to set this manually on MuJoCo, MJX or MJWarp when nothing needs to run between ticks**: `env.step()` folds eligible ticks automatically. Genesis needs an explicit setting. The table compares ten separate ticks with manual grouping, not an extra gain on top of automatic folding.

| Backend and scene | `options` for `make_world` | ms per control step |
| --- | --- | ---: |
| MJX, arm with joint targets and observations | `{"adapter": {"substeps": 10}}` | 17.16 → 10.11 |
| MJWarp, arm, falling box, floor and Contact | `{"adapter": {"timestep": 0.002, "substeps": 10}}` | 2.56 → 2.36 |
| Genesis, same box scene | `{"adapter": {"timestep": 0.02, "substeps": 10}}` | 7.80 → 6.00 |

Genesis divides `timestep` by `substeps`; the MuJoCo family multiplies them to get the world tick. Manual grouping removes intermediate world ticks. Keep them if you need finer timing for target ramps, latency, callbacks, observations or parking. See [native options](native-options.md).

## Compile an MJX rollout

For a JAX training loop, start with `world.func_world` and `world.world_state` after building. Pass state explicitly through `jax.lax.scan` or `jax.lax.fori_loop` inside `jax.jit`; use functional nodes for actions and observations. See the [MJX example](../backends/mjx.md#stateful-and-functional-paths).

On the two-joint arm, `packages/unienv-sim-mjx/tools/benchmark.py` measured **5.90 → 0.91 ms per tick** over 48 ticks, returning only the final joint observation. Compilation is extra. You can't run ordinary Python hooks, cameras or stateful controllers inside that compiled loop.

## Choose how forces and motion are measured

### CPU MuJoCo contact forces

For net force on an ordinary rigid body, declare a native sensor **before** `make_env` or scene freeze:

```python
from unienv_sim_mujoco.components import Contact

touch = Contact(world, "touch", "box", native_force=True)
```

This avoids walking individual contacts in Python. With the arm, falling box and floor, time per control step including the observation fell from **6.12 to 1.07 ms**. Forces matched exactly over 128 ticks in this test. With RK4, the sensor samples the initial stage, which can differ from the last internal contact solve.

The sensor runs even when unread and changes the compiled model and native checkpoint layout. Rebuild checkpoints with the same sensor declarations. Slots, flex scenes, explicit contact pairs on the same body and late declarations use the default path. Net force does not tell you which bodies touched.

### IMU and force/torque sensors

Let `IMUNode` and `ForceTorqueNode` select the native implementation when available, or require it with `impl="unienv-sim-mjwarp"` or `impl="unienv-sim-mujoco"` on the matching backend. `impl="generic"` forces the derived version. Check `world.build_report()["sensors"]`.

With `scripts/benchmark_sensors.py` on a single load at 10 ms control intervals, derived → native took **2.54 → 0.77 ms** for an MJWarp IMU and **2.42 → 0.32 ms** for a CPU MuJoCo force/torque sensor. Native IMU readings sample an instant rather than differencing velocities across the interval. Check sampling time, supported mounts, frames and units against the [sensor contracts](../concepts/sensors.md).

### Read solved contact pairs

Use `world.contact_pairs()` for the last solved substep and its forces. On Isaac Lab Newton with the arm, box and floor, this took **1.19 ms** versus **14.62 ms** for `world.contact_pairs(refresh="collision")` after a tick. The extra collision pass took **158 ms** immediately after reset.

Use `refresh="collision"` when you need current geometry after a reset or state edit, before stepping. The default cannot show those new contacts. A refreshed snapshot is unsolved, has NaN forces and does not advance time.

## Render only what you use

- **Outputs:** set `CameraSpec(..., outputs={"rgb": "mujoco.gl"})` if you don't need depth or visual segmentation. With one fixed 112×80 EGL camera viewing boxes, dropping those two outputs cut rendering from **46.95 to 25.68 ms**.
- **Rate:** set `CameraSpec(..., period=0.08)` at 20 ms control intervals for a `CameraNode` capture every fourth control step. Intervening observations reuse older images. With one environment and a fixed 160×120 RGB + depth camera on Isaac Lab Newton, OVRTX 0.5.1 and 0.7 added about 11 and 13 ms per capture respectively. Skipping three of four captures would save **about 8–9 ms per control step** on average if other costs stay fixed (estimate, not a timed rollout).
- **Overlap:** [OVRTX](../backends/isaac-lab.md) is synchronous by default. To overlap rendering with physics, set `SceneSpec(..., render=RenderSpec(backends={"isaaclab-newton": {"ovrtx": {"async_rendering": True}}}))`. After priming, images lag by one **capture** (one step only if you capture every step). The first capture after reset is fresh. Keep synchronous rendering for labels aligned to the current state. We did not benchmark asynchronous rendering.

## Capture only the checkpoint you need

For branching on a compatible backend and scene, use `packet = world.native_state()` and `world.write_native_state(packet)` on worlds supporting [native checkpoints](../concepts/state.md#native-checkpoints). This skips building portable state. `world.state(include_native=True)` builds both.

On Isaac Lab Newton with the arm, box, floor and Contact, `scripts/benchmark_native_state.py` measured **2.82 → 1.46 ms** for a tick plus portable versus native capture, excluding file I/O. Native isn't always faster and the packet isn't portable. Use `world.state()` for cross-backend replay or when you need the actual task fields.
