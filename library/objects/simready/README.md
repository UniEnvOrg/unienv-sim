# SimReady USD / GLB pilots (A9)

Three model pairs, all `0.1.0`. The USD and GLB are separate packages, not
interchangeable backend variants: their collision shapes and mass properties
are independently authored and checked. These are external-only packages;
archives contain only generated `package.json` and `manifest.json`. No upstream
assets, shaders, or textures are vendored or republished.

The USD sources are NVIDIA SimReady's [public dataset][usd] at
`dd1221ce6cb796f5a62dc6534bf9e902c995bfb2`. The portable [codepawl GLB
conversions][glb] are at `d529a9403ea062d57b3c0c5d7c01473b0db0beef`. Each
package pins upstream files individually and links the original CC BY 4.0
notice. GLB packages also pin the converter's credit. The USD's referenced
OmniPBR modules carry their own BSD-3-Clause notices. The portable importer
reads authored USD shader inputs (not MDL code); GLB keeps its embedded PBR
bindings. All six were read back with their upstream base-colour,
metallic-roughness and normal maps intact.

## Physics and frames

GLB physics import supports a single dynamic body. It maps the authored mass,
centre of mass and principal inertia to the project's Z-up frame. Packed
SimReady hulls take precedence over the fallback KHR mesh collider; an absent
inertia tensor is integrated from the hulls at the authored mass. Collision
materials use the portable friction/restitution representation. Multi-body or
articulated files, kinematic bodies, standalone shape libraries and unequal
static/dynamic friction are refused rather than loaded with visual-only
physics. Unknown extensions (including legacy `OMI_collider`) are refused
unless they are on the known non-physics list. Ordinary glTF without physics
data and with only supported extensions still uses the visual-mesh fallback.

| File stem | GLB hulls | G13 USD | G13 GLB | Authoring note |
|---|---:|---|---|---|
| `box_cardboard_a01` | 1 | Passed | Passed | Both retain the source base datum and +Z up. |
| `dishware_bowl_a01` | 1 | Passed | Inconclusive | +Z up and no front. The GLB hull touches at one point in the authored pose; no support polygon was inferred. |
| `dishware_mug_a01` | 3 | Deviation | Deviation | Both retain the authored datum, about 2.3 mm below the mug foot; the handle extends to +X. |

`front` on a rigid object is a declaration for human review, not an inferred
orientation. No asset was reoriented or re-centred to pass the gate.

## Reproduce locally

From the repository root, with `unienv-sim-assets` and the necessary backends
available. Use fresh staging output and an empty local `dir://` target. Reads
from the two upstream Hugging Face datasets are public and revision-pinned.

```sh
unienv-sim-assets stage --out "$WORK/staged" --target "dir://$WORK/empty" \
  objects/simready/{box_cardboard_a01,dishware_bowl_a01,dishware_mug_a01}_{usd,glb}
unienv-sim-assets verify "$WORK/staged" --backends none --target "dir://$WORK/empty"
unienv-sim assets parity "$WORK"/staged/objects/simready/*/0.1.0/tree/manifest.json \
  --backends mujoco --device cpu --workers 1 --out "$WORK/mujoco.json"
```

G1–G6 and G8–G12 pass on all six exact packages. G13 is advisory at `0.x`.
Loaded parity should be run on the six package manifests, not on every USD
inside the staged trees (payloads and upstream runner scenes are not the
package's selected source).

## Loaded parity results

The stock runner measured each of the seven backends against the exact staged
package manifests. MuJoCo ran on CPU; GPU backends ran serially on CUDA device
0, with Isaac Lab in a separate host. The USD importer now represents an
isolated free body by the entity pose and twist without inventing an internal
floating joint or `world` link. It preserves the original stage datum, and all
three USD packages build on every tested backend.

| Package suffix | MuJoCo | MJX | MJWarp | Genesis | Isaac Lab | Isaac Lab–Newton | OVPhysX |
|---|---|---|---|---|---|---|---|
| `box_cardboard_a01_glb` | Pass | Pass | Pass | Pass | Coverage | Pass | Coverage |
| `box_cardboard_a01_usd` | Pass | Pass | Pass | Pass | Coverage | Pass | Build only |
| `dishware_bowl_a01_glb` | Pass | Pass | Pass | Pass | Coverage | Pass | Coverage |
| `dishware_bowl_a01_usd` | Pass | Pass | Pass | Hull mismatch | Coverage | Hull mismatch | Build only |
| `dishware_mug_a01_glb` | Pass | Pass | Pass | Pass | Coverage | Pass | Coverage |
| `dishware_mug_a01_usd` | Pass | Pass | Pass | Hull mismatch | Coverage | Hull mismatch | Build only |

- **Coverage:** the PhysX tensor interface does not expose cooked collision
  hulls or per-pair filter state. OVPhysX also lacks loaded link poses. G7
  admits these rows as incomplete, not as passes, when another loaded check
  succeeds. **Build only:** OVPhysX loaded the USD asset but had no successful
  observation beyond the native build; the incomplete row does not clear G7.
- **Hull mismatch:** the USD bowl and mug explicitly author
  `convexDecomposition` even without `MeshCollisionAPI`. The importer now
  retains that selection. The source collider vertices and the imported
  vertices coincide in stage coordinates. Genesis cooks 16 and 19 hulls for
  the bowl and mug respectively; Isaac Lab–Newton cooks 87 and 150. Against
  the parity check's single convex reference per collider, the measured
  signed-distance deviations were 57.6/74.4 mm in Genesis and 95.1/83.7 mm in
  Newton (1 mm tolerance). These are G7 failures, not a comparison against the
  original concave mesh or a test of which decomposition is more accurate.

The GLB packages clear G7 with the admitted coverage gaps. The USD cardboard
box is blocked by OVPhysX readback; the USD bowl and mug also have measured
hull mismatches. None are published.

[usd]: https://huggingface.co/datasets/nvidia/simready-assets
[glb]: https://huggingface.co/datasets/codepawl/simready-glb
