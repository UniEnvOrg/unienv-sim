# Tianji Marvin CCS 696 finishes and shoulder split

These remain the gated, non-commercial Tianji CCS 696 packages. No upstream
mesh has been modified or added to Git. The bare `marvin_ccs_696_dual` inherits its
appearance from its pinned parts; `marvin_ccs_696_stand` is still a separate mount.

| Mesh | Part | Linear RGB (opaque MJCF `rgba`) | Metallic | Roughness |
|---|---|---|---:|---:|
| `BASE_696` | `marvin_ccs_696_base` | 0.72, 0.72, 0.74 | 1 | 0.32 |
| `Base_L`, `Base_R` | respective arm | 0.80, 0.80, 0.82 | 1 | 0.22 |
| `Link1`–`Link7`, each side (`arm_white`) | respective arm | 0.86, 0.86, 0.85 | 0 | 0.20 |

These constant finishes are from the UCMA paper's figure-session source
`paper/figures_src/scene_render.py` (`PBR` and `pbr_materials()`). Setting the
MJCF material's colour also gives a grey base and shoulders and white moving
links on renderers without PBR. The intake tool does not change collision or
dynamics attributes when applying the finishes. Readback verified these
values in the canonical IR and USD PreviewSurface materials for all 17 meshes.

## Shoulder ownership and physics

The original Tianji dual MJCF put all three stationary housings on `base`.
The legacy split attached `Base_R` to the fixed right arm mount, but left
`Base_L` on the shared central block. The split is now symmetric: `Base_L`
belongs to the fixed left arm mount, not the pivoting `Link1_L`. The stager
rewrites its pose relative to that mount, preserving its original world pose.
The stand-alone base's Genesis variant now has one convex collider rather than
two. Only this ownership change moves mass/geometry between stand-alone parts;
no mesh, joint or drive is edited. The assembled fixed island's total mass,
centre of mass and inertia are unchanged.

The supplier excludes the stationary housing against each `Link1`. The split
keeps each adjacent exclusion inside its arm part and records the other
stationary housing pairs in the dual recipe. On the arm-only vendor reference
(hand subtrees removed), all 17 collider mesh hashes, scales and contact
parameters matched; world poses at zero and at home matched within
`3e-12 m`. All **113 eligible mesh pairs** matched. MuJoCo found no active
contacts in either stand-alone arm at home, across 721 Joint1 samples and 257
seeded whole-arm configurations. In the dual, the active mesh-pair set matched
the vendor in **1,700 configurations** (home, 721 per shoulder, 257 random),
including extreme postures with cross-arm contacts. No adjacent shoulder pair
was active; the maximum depth difference for common contacts was **0.45 µm**.

G13 reports the existing, reasoned base and shoulder datum deviations. The
left arm, right arm and dual still face +X at home, and the CPU generated a
frame sheet for each part and the assembly. The stand's exact content and
lock remain unchanged. Its OVRTX discrepancy is renderer-side (dropped PBR
channels and visible welded collision proxies), not a defect in the stand's
materials. With the A8 renderer fixes (`219d65f6`), the exact unchanged
stand rendered in OVRTX with its canvas, nameplate, wheels and hardware. The
loaded USD retained the canvas and nameplate texture bindings. No renderer
changes are part of the asset update.

To rebuild the NC intake from the approved local legacy closure:

```sh
python -m unienv_sim_collection.stage_marvin_ccs_696 "$WORK/marvin-ccs-696-local"
python scripts/prepare_a6_intake.py "$WORK/nc-intake" --repo nc --marvin-ccs-696-library "$WORK/marvin-ccs-696-local"
unienv-sim-assets stage --repo nc --target "dir://$WORK/empty-nc" \
  --peer-target "dir://$WORK/empty-public" --out "$WORK/nc-staged" --intake "$WORK/nc-intake" \
  robots/parts/arms/{marvin_ccs_696_left,marvin_ccs_696_right} robots/parts/mounts/{marvin_ccs_696_base,marvin_ccs_696_stand} \
  robots/assembled/marvin_ccs_696_dual
unienv-sim-assets verify "$WORK/nc-staged" --repo nc --target "dir://$WORK/empty-nc" \
  --peer-target "dir://$WORK/empty-public" --backends none --frame-sheets
```

This is local preflight, not G7 publication clearance.
