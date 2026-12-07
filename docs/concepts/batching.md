# Batching

UniEnv Sim is **always batched**. `num_envs` is at least 1, never `None`, and every state field, observation, action, reward and flag is shaped `(num_envs, ...)`. One simulated environment is `num_envs=1`. All code, from nodes to tasks to policies, is written once against batched shapes.

## Why always batched

GPU simulators run thousands of environments in one call, and CPU backends benefit from the same vectorized code paths (the MuJoCo backend steps one `MjData` per environment but reads and writes state as batched arrays). A separate unbatched code path would double what every node, task and backend has to implement and test.

## Masks

Environment selection is a boolean mask of shape `(num_envs,)`, as in UniEnv's masked `reset`:

- `env.reset(mask=...)` resets only the selected environments and returns their observations, packed in env order.
- `world.write_state(fields, mask)`, `world.set_actuator_targets(..., mask=...)` and `world.state(mask=...)` take packed rows for the selected environments.
- Debug drawings, the viewer and split renderers (`render_mask`) select environments the same way.

Scene distributions are sampled per environment from counter-based streams, so resetting some environments never changes what the others draw.

## Bridging to unbatched code

UniEnv's real-robot adaptors are unbatched (`batch_size=None`): one robot, observations without a leading axis. A simulated environment's spaces are the batched form of the same per-environment schema, so UniEnv's wrappers bridge the two:

| Wrapper (`unienv_interface.wrapper`) | Turns |
| --- | --- |
| `UnBatchifyWrapper(env)` | A `batch_size == 1` env (e.g. `num_envs=1` in simulation) into an unbatched one: no leading axis, float reward, bool flags |
| `BatchifyWrapper(env)` | An unbatched env (e.g. a real robot) into a `batch_size == 1` one |

So a policy written for the real robot runs on the simulation, and a policy trained on batched simulation runs on the robot as `N = 1`.

## Example

```python
--8<-- "examples/batching.py"
```

Output:

```text
1 (1, 2) (1, 2)
None (2,) (2,)
float bool
(2, 2)
[[0.   0.15]
 [0.33 0.22]
 [0.   0.15]
 [0.33 0.22]]
```

After the masked reset, environments 0 and 2 are back at the initial configuration (the elbow's reference position is 0.15 rad), while 1 and 3 keep their state.
