# Robot keyframe inventory

Baseline: the authored package versions at `15cb9675`. A name declared by a
part's native model is distinct from a recipe override of that name. An
assembly with scalar joints has an effective `home` even if its recipe never
declares one: it merges the parts' authored home coordinates and fills omitted
joints from their defaults. No other names were found in this baseline.

| Package under `robots/` | Baseline version | Local declaration | Effective keyframes |
| --- | --- | --- | --- |
| `parts/arms/fr3` | 0.1.1 | MJCF `home` | `home` |
| `parts/arms/marvin_ccs_696_left` | 0.1.0 | MJCF `home` | `home` |
| `parts/arms/marvin_ccs_696_right` | 0.1.0 | MJCF `home` | `home` |
| `parts/eefs/allegro_right` | 0.1.0 | MJCF `home` | `home` |
| `parts/eefs/aloha_gripper` | 0.1.2 | MJCF `home` | `home` |
| `parts/eefs/dex3_right` | 0.1.0 | MJCF `home` | `home` |
| `parts/eefs/franka_hand` | 0.1.1 | MJCF `home` | `home` |
| `parts/eefs/leap_v1_right` | 0.1.0 | MJCF `home` | `home` |
| `parts/eefs/robotiq_2f85` | 0.1.0 | MJCF `home` | `home` |
| `parts/eefs/wuji2_left` | 0.1.0 | MJCF `home` | `home` |
| `parts/eefs/wuji2_right` | 0.1.0 | MJCF `home` | `home` |
| `parts/mounts/allegro_fr3_adapter` | 0.1.0 | None | None |
| `parts/mounts/aloha_fr3_adapter` | 0.1.0 | None | None |
| `parts/mounts/marvin_ccs_696_base` | 0.1.0 | None | None |
| `parts/mounts/marvin_ccs_696_stand` | 0.1.0 | None | None |
| `assembled/fr3__allegro_right` | 0.1.0 | None | `home` inherited |
| `assembled/fr3__aloha_gripper` | 0.1.1 | None | `home` inherited |
| `assembled/fr3__dex3_right` | 0.1.0 | None | `home` inherited |
| `assembled/fr3__franka_hand` | 0.1.1 | `home` (open fingers) | `home` with FR3 arm inherited |
| `assembled/fr3__leap_v1_right` | 0.1.0 | None | `home` inherited |
| `assembled/fr3__robotiq_2f85` | 0.1.0 | None | `home` inherited |
| `assembled/fr3__wuji2_right` | 0.1.0 | None | `home` inherited |
| `assembled/marvin_ccs_696_dual` | 0.1.0 | `home` (both arms) | `home` |

The new FR3 × Robotiq release overrides `home` with the DROID hardware reset
and the fully open linkage. The standalone arms keep their existing authored
homes. Other FR3 pairings keep the FR3 arm's Menagerie home.
The new `parts/eefs/umi_gripper` 0.1.0 declares an open MJCF `home`;
`assembled/fr3__umi_gripper` 0.1.0 inherits both the arm and gripper homes.
The new `parts/mounts/leap_v1_fr3_adapter` and `parts/mounts/umi_gripper_fr3_adapter`
packages have no keyframes.

The historical P4 drawer, pick-place acceptance fixtures and X1 examples keep
their tested FR3 × Robotiq `0.1.0` pin. After `0.2.0` is published, migrate
those examples (including `examples/_robot.py`) and retune the reference
approach and grasp yaw for the DROID home and corrected tool clocking. Keep
the task thresholds and no-op counterfactuals unchanged; rerun the gates on
the new pin instead of carrying old receipts over.
