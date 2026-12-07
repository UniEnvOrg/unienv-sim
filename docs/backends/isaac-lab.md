# Isaac Lab

!!! warning "In progress"
    `unienv-sim-isaaclab` is planned and not on `main`. Nothing on this page is available yet.

[Isaac Lab](https://isaac-sim.github.io/IsaacLab/) 3 will be a normal stateful World with both roles:

- **Physics**: PhysX on NVIDIA GPUs, from USD exports (UsdPhysics + UsdPreviewSurface), with `Contact`, `IMU`, `BodyProperties`, `VisualMaterials` and `Deformables`; native `LinkPose` and `JointState` overrides.
- **Rendering**: RTX tiled cameras with full PBR and dome-light environment maps.
- **Hosting**: Isaac Sim pins its own Python, so it is expected to run in its own environment through UniEnv's remote execution (`make_world(..., physics_host=...)`, which raises `NotImplementedError` on `main`).

See the [design document](../design/index.md#backends).
