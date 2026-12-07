# UniEnv Sim: Genesis

The `genesis` entry point provides rigid physics and cameras through one batched
Genesis scene. Discovery does not import Genesis. Install the `sim` extra on
Python 3.12+ in the process running the simulator; `batch` and `nyx` install the
respective optional renderer dependencies. The adapter targets Genesis 1.4.6.

```python
from unienv_sim import make_env, make_world
from unienv_sim.nodes import ActuatorTargetNode, CameraNode, JointStateNode

world = make_world(scene, physics="genesis", device="cuda", num_envs=8, seed=7)
env = make_env(world, [ActuatorTargetNode(world, "action", "arm"),
                       JointStateNode(world, "joints", "arm"),
                       CameraNode(world, "image", "front")])
context, observation, info = env.reset()
```

The default pipeline fuses physics and render. A scene with no Genesis camera
requests does not export visuals. When used as a separate renderer, Genesis
updates each visual link from canonical link poses; it does not resimulate the
other backend. The backend returns Torch tensors on its device. Use
`CUDA_VISIBLE_DEVICES` to select the physical GPU before starting the process;
Genesis pins its CPU/CUDA device on first initialization.

| Renderer | Outputs | Material support | Device |
| --- | --- | --- | --- |
| `genesis.raster` (default) | RGB, metric optical-axis depth, camera-space normals, entity/link/visual/class segmentation | GLB base color, metallic/roughness, normals, occlusion and emission | CPU physics or CUDA physics; offscreen OpenGL |
| `genesis.batch` | RGB, metric optical-axis depth, camera-space normals, entity/link/visual/class segmentation | Base color and albedo | CUDA; Madrona raster mode |
| `genesis.nyx` | RGB, including Gaussian splats | Albedo and scalar roughness/metallic; HDRI lighting | CUDA; Nyx plugin |

## Documentation

- [Genesis backend guide](../../docs/backends/genesis.md): options, state,
  camera routing, lighting, known limitations and benchmarks.
- [Deformables and particles](DEFORMABLES.md): supported material models,
  topology, coupling and rendering.
- [Upstream workaround register](../../docs/backends/upstream/genesis.yaml).

## Tests

From the repository root in a Genesis environment:

```bash
PYOPENGL_PLATFORM=egl CUDA_VISIBLE_DEVICES=0 pytest packages/unienv-sim-genesis/tests
PYOPENGL_PLATFORM=egl CUDA_VISIBLE_DEVICES=0 pytest --pyargs unienv_sim.conformance \
  --backend genesis --drift-anchor mujoco --report genesis-conformance.json
```

The first Genesis kernel build can take minutes. The `built` fixture shares a
compiled world among tests in `test_genesis.py` that use it; the other tests
build their own scenes as needed. Set `UNIENV_GENESIS_TEST_DEVICE=cpu` to run
on CPU. `gpu`, `madrona`, `nyx`, `hosting` and `slow` are available as pytest
markers.

For headless EGL runs, set `PYOPENGL_PLATFORM=egl` before Python starts.
If Genesis imports PyOpenGL with GLX first, a later raster test cannot
switch that process to EGL.
