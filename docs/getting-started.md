# Getting started

This page installs UniEnv Sim and builds the same kind of environment twice: on the in-memory reference backend, which needs no simulator, and on MuJoCo.

## Install

UniEnv Sim is a set of packages in one repository: the core, `unienv-sim`, and one package per backend. They are not on PyPI yet; install them from a checkout:

```bash
git clone git@github.com:UniEnvOrg/unienv-sim.git
cd unienv-sim
pip install -e packages/unienv-sim                  # core + reference backend
pip install -e "packages/unienv-sim-mujoco[sim]"    # MuJoCo
pip install -e "packages/unienv-sim-genesis[sim]"   # optional: Genesis
pip install -e "packages/unienv-sim-mjwarp[sim]"    # optional: MuJoCo Warp
pip install -e "packages/unienv-sim-mjx[sim]"       # optional: MJX
```

The core needs Python 3.10 or newer (Genesis and MJX: 3.12 or newer). MuJoCo Warp needs a CUDA GPU; Genesis and MJX can also run on CPU.
[Isaac Lab](backends/isaac-lab.md) needs its own Python 3.12 environment, and [Blender](backends/blender.md)
needs Python 3.13; their package READMEs give the install commands.
The core installs [UniEnv](https://unienvorg.github.io/UniEnv/) 1.1.0 or newer
and [XBArray](https://unienvorg.github.io/XBArray/) 1.2.0 or newer from PyPI. Use matching UniEnv Sim revisions on the client and simulator
host.

To import MJCF, mesh or USD files, or to use the browser viewer, add the matching extras. [Installation](installation.md) lists them and shows how to check which backends are installed.

## The pattern

Every environment is built in the same four steps:

1. Describe the scene with a `SceneSpec`: robots, objects, cameras, physics settings. It is plain data.
2. `make_world(scene, physics=..., num_envs=...)` checks the scene against the backend's declared capabilities and returns its `SimWorld`. Nothing is built yet.
3. `make_env(world, nodes)` builds the world and composes nodes (observations, actions, the task) into a UniEnv `WorldEnv`.
4. `env.reset()` starts an episode and returns the first observation; `env.step(action)` advances it by one control period.

Everything is batched: `num_envs` is at least 1, and every observation, action and state field is shaped `(num_envs, ...)`.

## A first scene on the reference backend

The reference backend ships with the core. It integrates joint targets kinematically (a position target is reached in one step), has no contacts, and renders boxes and link origins with a small ray caster. It exists to exercise the contracts without a simulator, so it works anywhere.

This example authors a two-link arm directly as [asset IR](concepts/assets.md), with a camera and a task that reports success:

```python
--8<-- "examples/first_scene_reference.py"
```

Output:

```text
['arm_state', 'front_cam']
(4, 2)
(4, 48, 64, 3) float32
[0.3 0.8]
[ True  True  True  True]
{0: 'background', 1: 'arm/base', 2: 'arm/upper', 3: 'arm/lower'}
```

A few things to notice:

- `make_env` nests each node's observation under the node's name. With a single observation node, the observation is that node's value directly; with a single action node, `env.step` takes that node's action directly (UniEnv's `CombinedWorldNode` convention). Use `direct_return=False` to keep the node name in both cases.
- `info["success"]` comes from the one `TaskNode` and is promoted to the top level of `info`. It is separate from termination; `success_terminates=True` (the default) also ends the episode.
- Camera outputs are in the OpenCV convention: RGB `uint8` HWC, depth in metres along the optical axis (`inf` where nothing was hit), and segmentation ids whose names are in the observation space metadata.

## The same pattern on MuJoCo

This example loads a Franka FR3 from [MuJoCo Menagerie](https://github.com/google-deepmind/mujoco_menagerie), adds a floor and a cube whose position is drawn per environment, and lets the cube fall. Clone Menagerie and point `MENAGERIE_DIR` at it. The small floor and cube assets are in the repository's `examples/assets/`.

For headless rendering, set `MUJOCO_GL=egl` before MuJoCo is imported:

```bash
export MUJOCO_GL=egl MENAGERIE_DIR=~/src/mujoco_menagerie
python examples/first_scene_mujoco.py
```

```python
--8<-- "examples/first_scene_mujoco.py"
```

Output:

```text
fr3 ['fr3_joint1', 'fr3_joint2', 'fr3_joint3', 'fr3_joint4', 'fr3_joint5', 'fr3_joint6', 'fr3_joint7']
(2, 7) ('fr3_joint1', 'fr3_joint2', 'fr3_joint3', 'fr3_joint4', 'fr3_joint5', 'fr3_joint6', 'fr3_joint7')
cube start: [[0.43884376 0.15522882 0.3       ]
 [0.5379416  0.17443793 0.3       ]]
cube end:   [[0.439 0.155 0.025]
 [0.538 0.174 0.025]]
success:    [ True  True]
(2, 240, 320, 3) uint8 depth range (m): 1.234804630279541 .. 3.7151639461517334
```

![The first MuJoCo frame of env 0](img/first-scene-mujoco.png)

Both examples follow the same four steps with different scenes. The MuJoCo scene also runs on [Genesis](backends/genesis.md#the-getting-started-scene-on-genesis) and [MuJoCo Warp](backends/mujoco-warp.md#the-getting-started-scene-on-mujoco-warp) by changing the backend name and passing `device="cuda"`; those backends return PyTorch tensors, which is why the task above uses the world's array backend (`self.backend`) instead of NumPy. The nodes, the task, the action and observation spaces and the state layout follow the same contract on every backend.

!!! note "Spaces are ready after construction"
    `make_world` checks the scene and selects the backend. `make_env` builds the scene and initializes node spaces without reading observations; `env.observation_space` and `env.action_space` are then available for any nodes that provide them. Pass the initial seed to `make_world` and call `env.reset()` to read the starting observation without rebuilding. Passing a seed to the first `env.reset(seed=...)` still reseeds build-time draws and therefore rebuilds.

## Where to go next

- [Scene description](concepts/scene-description.md): distributions, `resample_on`, object slots and the JSON form of a scene.
- [State](concepts/state.md): the nested state dictionary and moving state between backends.
- [End-effector control](guides/eef-control.md): Cartesian actions instead of joint targets.
- [Debug drawing and the viewer](guides/debug-drawing-and-viewer.md): look at what the simulation is doing.

## Running the examples { #running-the-examples-and-building-these-docs }

Every Python example on this site is a file in the repository's `examples/` directory, included verbatim. `scripts/run_doc_examples.py` runs all of them, and `--check` compares their output with what the pages quote (it needs the MuJoCo backend, `MUJOCO_GL=egl` and `MENAGERIE_DIR`). To build this site, see [Contributing to the docs](contributing/docs.md#building-locally).
