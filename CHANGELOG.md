# Changelog

All notable changes to this repository will be documented in this file. All packages in the repository (`unienv-sim`, `unienv-sim-mujoco`, `unienv-sim-genesis`, ...) are released together, with one version and one tag.

## Unreleased

Nothing has been released yet; every package is at `0.0.1`. What is on `main`:

- **Core runtime** (`unienv-sim`): `SceneSpec` with distributions, `resample_on` and object slots (park, reload), sampled per environment by counter-based streams; the `SimWorld` and `Renderer` interfaces with capability checks before any simulator import; `make_world`, `make_env`, and the render pipeline routing each camera output to a renderer variant; the nested L0 / L1 state dictionary, `check_compatible` and forward kinematics; generic nodes (`JointStateNode`, `LinkPoseNode`, `RootPoseNode`, `ActuatorTargetNode`, `CameraNode`, `TaskNode` with `info["success"]`); component contracts; plugin discovery, resolution and `python -m unienv_sim backends`; the in-memory `reference` and `reference-camera` backends.
- **Assets**: the asset IR; URDF, MJCF, USD and glTF importers with structured diagnostics; MJCF, URDF + GLB, USD, glTF and lossless IR JSON exporters with loss reports; structured overrides; per-backend supplied files with consistency checks; lazy per-role handles and an export cache; `export_scene`; opt-in inertia repair; the asset corpus runner.
- **Controllers**: the standard `EEFPoseController` (absolute / delta, base / world frame, axis-angle / quaternion, gripper tail), PyRoki and NumPy damped-least-squares solvers, the native-override hook, and controller L1 state.
- **Visualization**: opt-in debug drawing, the depth-tested overlay (NumPy, or Warp on CUDA), the viser browser viewer, and remote frames over UniEnv's remote execution.
- **Conformance kit**: a pytest plugin checking the World, render, component, capability, controller and debug-drawing contracts, with report-only drift between backends and a JSON report.
- **MuJoCo backend** (`unienv-sim-mujoco`): CPU physics with native batched stepping and copy-on-write per-environment body properties; classic GL and Filament renderers on a selectable GPU, normals, Filament image-based lighting, and a native debug pass; `Contact` and `BodyProperties`.
- **MuJoCo Warp backend** (`unienv-sim-mjwarp`): batched CUDA physics with CUDA-graph stepping and reset, per-environment body properties, native `LinkPose` / `JointState` overrides, and a batched ray tracer with Gaussian splats; `Contact` and `BodyProperties`.
- **Genesis backend** (`unienv-sim-genesis`): batched rigid physics on CUDA or CPU with simple fixed tendons; raster, Madrona batch and Nyx renderers; `Contact` and per-environment `BodyProperties`; a native batched IK override as the default `EEFPoseController`.
- **Documentation site**: MkDocs in the UniEnv family theme, with concept and guide pages built on runnable examples (`scripts/run_doc_examples.py --check`), a support matrix generated from the backend specs and committed conformance reports (`scripts/refresh_conformance_reports.sh`), and the generated API reference. CI builds it strictly on every push and pull request; `docs.yml` deploys `dev` from `main` and `docs-release.yml` deploys each release under its tag, with mike, to the public `UniEnvOrg/unienv-sim-docs` repository.
