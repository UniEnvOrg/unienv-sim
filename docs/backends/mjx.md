# MJX

!!! warning "In progress"
    `unienv-sim-mjx` is planned and not on `main`. Nothing on this page is available yet.

[MJX](https://mujoco.readthedocs.io/en/stable/mjx.html) is MuJoCo's JAX implementation. The planned backend is the one **functional** backend:

- A `FuncWorld` whose state is an immutable JAX pytree passed through pure, jittable functions, so a pure-JAX path keeps `jit`, `lax.scan` over whole rollouts and gradients through the simulation.
- Used everywhere else through UniEnv's stateful adapter (`FuncWorldBasedWorld`), after which the generic nodes, controllers and tasks work unchanged. `BackendSpec` already has `world_type="funcworld"` for this; `make_world` raises `NotImplementedError` for it on `main`.
- Physics only: pair it with any renderer. `Contact` and `BodyProperties` as components.

MuJoCo Warp comes first; MJX follows as its own package. See the [design document](../design/index.md#backends).
