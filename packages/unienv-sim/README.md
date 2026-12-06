# unienv-sim

One scene description, one state / observation / action contract and one control and visualization
stack across simulators (MuJoCo, MuJoCo Warp, MJX, Genesis, Isaac Sim / Lab, Blender), built on
[UniEnv](https://github.com/UniEnvOrg/UniEnv)'s World / WorldNode system. Every backend, first-party
or not, is a plugin package.

Status: core runtime with a CPU-only, in-memory reference plugin. The reference
backend integrates joint targets, has no contacts, and renders link origins as
points. Use `physics="reference"` and optionally `render="reference-camera"`
to exercise fused or split roles with authored IR (`MemoryAsset` in
`unienv_sim._reference.backend`). Run `python -m unienv_sim backends` to inspect
installed plugin declarations without importing their simulator implementations.

See [`docs/design/index.md`](../../docs/design/index.md) for the design and
planned simulator adapters.
