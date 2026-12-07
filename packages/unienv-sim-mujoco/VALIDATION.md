# MuJoCo parity validation

The [machine-readable report](../../docs/backends/reports/mujoco.json) records the
conformance cases, graphics paths and result for each capability. Use the package
suite for batch-engine, model, asset and renderer regressions.

**Latest run:** 111 passed, 17 skipped; package tests: 24 passed, including
local and hosted native option checks. EGL selected
RTX 3080 with `CUDA_VISIBLE_DEVICES=1`. Vulkan passed on the NVIDIA device and
on Mesa lavapipe.

```sh
MUJOCO_GL=egl python -m pytest --pyargs unienv_sim.conformance \
  --backend mujoco --report /tmp/mujoco.json
MUJOCO_GL=egl python -m pytest packages/unienv-sim-mujoco/tests
```

- Physics: persistent batched `MjData` with row-private parameters as needed;
  same-topology masked reload; exact same-live-model checkpoints tested against
  a filtered actuator, multiple branch steps and a masked restore after edits
  to mass and inertia. Sleeping, plugin memory and untracked native model edits
  are not checkpointed.
- Portable controls: separate position, velocity and generalized-effort
  targets, including saturated drives and more than one drive on a joint.
  Fixed tendons and point/weld loop closures have independent kit probes.
- Render: compiled EGL and Vulkan projection, near/far clipping, masked material
  RGBA edits, shadowed/unshadowed cards, HDR reduction and per-row light capacity.
  Filament texture tests vary one layer at a time: base color, normal, packed
  metallic/roughness, occlusion and emission. Geometric normals are reconstructed
  from depth, not taken from appearance shaders. OSMesa is not verified.
- Rod, cloth and volume state/attachment tests cover point flexes. Only cloth
  self-collision is claimed. The split proxy path does not make physics state
  native to the renderer.

See [README.md](README.md) for historical throughput and asset corpus results.
