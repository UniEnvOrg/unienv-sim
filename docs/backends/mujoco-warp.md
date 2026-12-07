# MuJoCo Warp

!!! warning "In progress"
    `unienv-sim-mjwarp` is being built on its own branch and is not on `main`. Nothing on this page is available yet; `make_world(..., physics="mjwarp")` fails with the list of installed backends.

[MuJoCo Warp](https://github.com/google-deepmind/mujoco_warp) runs MuJoCo on NVIDIA GPUs with Warp. The planned package provides both roles:

- **Physics**: batched GPU physics from the same MJCF exports the MuJoCo backend uses (the `mujoco` asset family), with `Contact` and `BodyProperties`. Its first conformance target is the drift comparison against MuJoCo CPU, the first backend pair in the design.
- **Rendering**: Warp's batched ray tracer, cheap per camera, with Gaussian splats. It uses base color plus one texture, so it ignores the other PBR layers.
- **Overrides**: native `LinkPose` and `JointState` nodes reading straight from the GPU arrays.

Like every backend, it will register a `BackendSpec` and appear in the [support matrix](support-matrix.md) automatically once it is merged. See the [design document](../design/index.md#backends) for the capability research behind these plans.
