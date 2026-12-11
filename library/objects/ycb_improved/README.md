# YCB Improved

`objects/ycb_improved/<id>` contains UniEnv's repaired variants of objects in
[`objects/ycb`](../ycb/README.md). These are separate packages; the original
YCB assets are unchanged. The initial `0.1.0` improved set updates collision
geometry on 13 objects without changing the visual mesh or texture.

- **`a_cups` through `j_cups`:** 15 wall sectors and 15 separate rolled-rim
  sectors follow the scan and keep the cavity open. The fitted wall is about
  1.7–2.1 mm thick. The two drain holes are closed in collision and the foot
  is approximated as solid. Only the floor has a stiffer MuJoCo contact
  response, to avoid pushing through the thin base on impact.
- **`large_clamp` and `medium_clamp`:** short convex sections follow the jaws
  and handles without bridging the jaw opening. The tips touch in both scans,
  so the useful opening is accessible perpendicular to the broad face. Each
  clamp remains one rigid body with a fixed jaw pose.
- **`nine_hole_peg_test`:** nine blind wells have faceted walls and narrower
  bottoms fitted to the approximately 6 mm bores and 12 mm depth. The board
  and its scanned side details are one rigid body. Separate pegs and a movable
  drawer are not modelled.

Each package has at most 32 collision pieces; each mesh has at most 48
vertices. All retain the original package's mass, body frame, COM position
and visual placement. The cups and clamps replace the original isotropic
`0.001 kg·m²` placeholder, which is too large for their mass and dimensions.
Their tensors are uniform-density estimates from the scan volume, scaled to
the published mass. The peg board keeps its original inertia.

Run `python scripts/check_ycb_collisions.py <stage-dir>` on the stock staged
packages to repeat the MuJoCo ball, nesting, plate and peg checks.

## Source and licence

UniEnv derived the collision pieces from the pinned CC BY 4.0 visual scans.
Credit: Yale–CMU–Berkeley YCB Object and Model Set (Calli et al., ICAR 2015)
and [Google scans][scans], licensed [CC BY 4.0][cc]. The upstream visual
OBJ, MTL and texture stay external at [Elpis Lab's pinned revision][pin],
with their original SHA-256 locks. The Elpis Lab (Copyright 2025) definition
and its [MIT notice][notice] are separate from the scan licence. The
packages ship the derived MJCF and collision OBJ pieces, not the upstream
visual bytes. The OBJ vertices are in scan coordinates; the wrapper applies
the same translation used by the visual mesh.

[pin]: https://github.com/elpis-lab/YCB_Dataset/tree/9e8c6488a2ff673d9aa48a91492fb89423c1b106
[scans]: https://registry.opendata.aws/ycb-benchmarks/
[cc]: https://creativecommons.org/licenses/by/4.0/
[notice]: https://github.com/elpis-lab/YCB_Dataset/blob/9e8c6488a2ff673d9aa48a91492fb89423c1b106/LICENSE
