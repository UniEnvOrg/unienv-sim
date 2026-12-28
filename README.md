# unienv-sim

One scene description, one state / observation / action contract and one control and visualization
stack across simulators (MuJoCo, MuJoCo Warp, MJX, Genesis, Isaac Lab, Blender), built on
[UniEnv](https://github.com/UniEnvOrg/UniEnv)'s World / WorldNode system. Every backend, first-party
or not, is a plugin package.

Status: pre-release (0.0.1). The packages are not on PyPI; install them from a checkout. Start with
[Getting started](docs/getting-started.md) and [the backends](docs/backends/index.md), or read the
[published docs](https://unienvorg.github.io/unienv-sim/). The original design is in
[`docs/design/index.md`](docs/design/index.md).
