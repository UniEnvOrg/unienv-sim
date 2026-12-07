# Conformance

The conformance kit turns the core's verification into something any backend author runs. It ships with `unienv-sim` as a pytest plugin, and a backend is listed as **conformant** in the [support matrix](../backends/support-matrix.md) only when its latest report passes.

```bash
pip install -e "packages/unienv-sim[conformance]"
pytest -p unienv_sim_conformance --pyargs unienv_sim.conformance --backend <name> --report <name>.json
```

## What it checks

| Module | Checks |
| --- | --- |
| `test_world` | The World interface: generic nodes and object slots on fused and split pairings, batch-wide reload slots, canonical joint and body order against forward kinematics, actuator masks, state transfer and both reload stages, masked seeding and determinism, planar joints, floating roots and internal free joints |
| `test_render` | The render role: projection of known points against the intrinsics and extrinsics, metric depth, canonical segmentation masks at every declared level, native/derived agreement, and matching pixels across renderers; that a declared separate debug pass never contaminates `rgb`; the depth-tested debug overlay |
| `test_viz` | That disabled debug drawing never touches its arguments |
| `test_components` | Each claimed component against its contract (`Contact` lifecycle, space and masks; `BodyProperties` get and set) |
| `test_capabilities` | Claimed extensions (tendons and couplings, loop closures) on bundled fixtures, and that every declared extension has a probe |
| `test_controllers` | The `EEFPoseController` action contract (modes, frames, rotations, gripper tail), tracking of reference paths, and replay of the optional controller L1 state |
| `test_drift` | With two backends: the same L1 start and the same actuator commands at matching control ticks, L0 drift reported per field |

The kit's scenes use small project-authored fixtures bundled with the package (an actuated two-link arm, a box with known inertia, a tendon-coupled finger, a closed loop, a free joint and a floor), so no third-party meshes are needed.

## Skips are explicit

A test of an unclaimed capability is skipped with the reason (`"tendons not claimed"`). An advertised extension with no bundled probe is reported as an unverified skip, not a pass. So a report distinguishes "not offered" from "offered but not checked".

## Drift is reported, not gated

With two simulator backends (`--backend mujoco,genesis`), the kit runs the same scenes on both from the same L1 start, with the same actuator commands at matching control ticks, and records RMS and maximum L0 differences per field. MuJoCo is the anchor when present; `--drift-anchor NAME` picks another. Physics differs between engines, so drift is a measurement, not a pass/fail. Testing backends (the kinematic reference double, `purpose="testing"`) are never compared.

## The report

`--report out.json` writes a machine-readable report:

| Key | Contents |
| --- | --- |
| `schema_version`, `core_version` | Report format and the `unienv-sim` version |
| `environment` | Python, platform, NumPy, UniEnv and MuJoCo versions |
| `backends` | Per backend: distribution, version, whether it is enabled, its full spec, and outcome counts |
| `results` | Per test: id, outcome, duration, the message of a skip or failure, and the backend, drift or controller measurements it recorded |
| `drift` | The drift comparisons |
| `counts`, `exit_code`, `collection_errors` | Totals |

The reports this site's support matrix reads are committed in `docs/backends/reports/`. See [Running the Conformance Kit](../guides/running-conformance.md) for how to run the kit on a backend and refresh them.
