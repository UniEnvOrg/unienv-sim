# UniEnv Sim: Genesis

The `genesis` entry point provides rigid physics and cameras through one batched
Genesis scene. Discovery does not import Genesis. Install the `sim` extra on
Python 3.12+ in the process running the simulator; `batch` and `nyx` install the
respective optional renderer dependencies. The adapter supports `genesis-world>=1.5.1,<1.8`.
Use `gs-madrona==0.0.10` for batch. For Nyx, use `gs-nyx==0.1.12` with
`gs-nyx-plugin==0.1.12` on Genesis 1.5.x or `gs-nyx-plugin==0.1.13` on 1.6.x.
There is no compatible Nyx plugin for Genesis 1.7 yet; use raster or Madrona there.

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
`CUDA_VISIBLE_DEVICES` (NVIDIA) or `ROCR_VISIBLE_DEVICES` (AMD) to control
compute-device visibility before startup. Genesis pins its device on first
initialization. Its `gs.amdgpu` physics path uses ROCm PyTorch and is
experimental upstream, rigid-only in this adapter, and not hardware-verified here.

| Renderer | Outputs | Material support | Device |
| --- | --- | --- | --- |
| `genesis.raster` (default) | RGB, metric optical-axis depth, camera-space normals, entity/link/visual/class segmentation | GLB base color, metallic/roughness, normals, occlusion and emission | Offscreen OpenGL/EGL (vendor-neutral) or OSMesa software |
| `genesis.batch` | RGB, metric optical-axis depth, camera-space normals, entity/link/visual/class segmentation | Base color and albedo | NVIDIA CUDA only; Madrona raster mode |
| `genesis.nyx` | RGB, including Gaussian splats | Albedo and scalar roughness/metallic; HDRI lighting | Vulkan with NVIDIA CUDA (verified) or AMD ROCm/HIP (documented upstream, not verified here) |

Nyx has no CPU fallback. With AMD, use a ROCm-supported RDNA 2+ GPU with Vulkan
ray tracing, ROCm 6.x/7.x PyTorch, and Linux `libdrm` / `libdrm_amdgpu`.
`render_options={"genesis": {"gpu_vendor": "amd"}}` (or `"nvidia"`) selects the
vendor for all Nyx cameras in the scene. Without it, Nyx picks the GPU with the
most VRAM. See the [Nyx GPU guide](https://genesis-embodied-ai.github.io/genesis-nyx/latest/user_guide/advanced/gpu_backends.html).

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
