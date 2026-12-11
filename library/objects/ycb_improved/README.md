# YCB Improved

`objects/ycb_improved/<id>` contains UniEnv's repaired variants of objects in
[`objects/ycb`](../ycb/README.md). These are separate packages; the original
YCB assets are unchanged. Variants are `0.1.0` unless noted otherwise.

## Scan and finish repairs

- **`windex_bottle`:** the original trigger sat about 20 mm above the scan of
  the bottle. The trigger is 15 mm lower, with a short tapered translucent
  neck between the bottle shoulder and the trigger collar. The bottle and
  trigger keep their scan textures. The assembled bottle is about 15 mm shorter
  because the artificial gap is gone; the parts themselves are not rescaled.
- **`skillet_lid`:** a shallow 3.2 mm glass-like dome fills the scanned rim.
  Two short metal mounts join the two feet of the original bridge handle to the
  dome, as in the YCB photo. Segmented collision leaves room under the handle
  and follows the dome rather than filling the space below it. The glass uses
  alpha blending, not refraction; the vent and small screw details are omitted.
- **`padlock`:** a round 8 mm steel U-shackle replaces the thin tab. Its
  collision follows the curve without blocking the opening. The case remains
  textured, and the shackle is fixed, not articulated.
- **`a_colored_wood_blocks`:** thin clear walls and a floor follow the
  rounded-square body and taper into the round lid. The lid and blocks are
  still one rigid scan, and some distorted geometry is visible inside the shell.
- **`fork` (`0.2.0`):** rebuilt the neck and four clean tapered tines to the
  scan's outline, with individual collision pieces keeping the tine gaps open.
- **`knife` (`0.2.0`):** replaced the distorted blade with a smooth tapered
  blade with a bevel and rounded tip fitted to the scan.
- **`spoon` (`0.3.0`):** a thin dished bowl and smoothly joined neck replace
  the rippled scan. Measured sections put the convex back on the +Z side
  and the bowl opening on the −Z side. Collision follows the dished surface.
- **`adjustable_wrench` (`0.3.0`):** rebuilt the rough shaft and jaws as a
  beveled steel body. The static adjustment worm fills the slot with about
  six broad visible crests; its 2.2 mm pitch is estimated from the scanned
  slot and the YCB Tool photograph because the mesh only resolves a few
  ridges. The jaw and lanyard openings are clear, the jaw stays fixed, and
  the jaw-tip bevels are still slightly wavy.

The three utensils keep their textured red handle scans and have smooth fitted
ferrules. These four repairs
and the `0.1.1` padlock use a darker neutral steel base colour with moderated
roughness. Classic MuJoCo still shows a flatter finish when the rig has no
specular lights. The padlock's shackle, collision and inertials are unchanged
from `0.1.0`.

These repairs keep the original scale, body frame and published mass. COM and
inertia estimates for the geometry repairs use the repaired volumes and
approximate relative densities, scaled to the original mass. They are not
measured mass properties. The lid and the two clear plastic repairs use
portable alpha blending, so how they look varies by renderer.
Visual references: [YCB Object Set][photos], especially the kitchen, tool and
task-object photos. The task photo shows a different wood-block container;
this variant's shell fits the surviving scan, not that container.

## Pantry and plastic fruit

These 14 variants keep the frame and scale. Their masses already match the
[official YCB object list][mass]; each gets a new COM and inertia estimate
scaled to that mass from the measured geometry, assuming uniform density.
Printed package textures stay at the original resolution. Fruit texture maps
are reduced to 512² following close-up comparison in both renderers.

| Object | What changed besides mass-property estimates |
| --- | --- |
| `apple` | Smaller texture; refit the undersized collider. |
| `banana` | Smaller texture; five new hulls follow the curved outline. |
| `bleach_cleanser` | Four new hulls follow the taper and cap without changing the scan or label. |
| `cracker_box` | No visual or collision changes needed. |
| `gelatin_box` | UV-aware reduction to 8,200 triangles retains the print and carton edges; removes collapsed scan fragments. |
| `lemon` | Smaller texture; refit the undersized collider. |
| `mustard_bottle` | Removed disconnected degenerate triangles; five pieces cover the taper and nozzle more closely. |
| `orange` | Smaller texture; refit the undersized collider. |
| `peach` | Smaller texture; refit the collider without altering the surface. |
| `pear` | Removed tiny degenerate fragments, reduced the texture size and refit the undersized collider. |
| `plum` | Reduced baked reflection streaks and texture size; refit the undersized collider. |
| `potted_meat_can` | Separate muted-gold metal ends and printed sides; refit the collider. |
| `pudding_box` | No visual or collision changes needed. |
| `strawberry` | Smaller texture, with seed and leaf detail retained; refit the collider. |

## Collision-only repairs

The initial 13 packages update collision without changing the visual mesh or
texture.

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

Credit: Yale–CMU–Berkeley YCB Object and Model Set (Calli et al., ICAR 2015)
and [Google scans][scans], licensed [CC BY 4.0][cc]. Geometry/material repaired
by UniEnv. The packages ship the derived MJCF and any changed or added meshes
and textures. Unchanged meshes, MTLs, textures and collision pieces stay
external at [Elpis Lab's pinned revision][pin] with their original SHA-256
locks. Elpis Lab (Copyright 2025) supplies the upstream definitions and its
[MIT notice][notice], separate from the scan licence. OBJ vertices are in
scan coordinates; the wrapper applies the original package translation.

[mass]: https://www.ycbbenchmarks.com/wp-content/uploads/2015/09/object-list-Sheet1.pdf
[photos]: https://www.ycbbenchmarks.com/object-set/
[pin]: https://github.com/elpis-lab/YCB_Dataset/tree/9e8c6488a2ff673d9aa48a91492fb89423c1b106
[scans]: https://registry.opendata.aws/ycb-benchmarks/
[cc]: https://creativecommons.org/licenses/by/4.0/
[notice]: https://github.com/elpis-lab/YCB_Dataset/blob/9e8c6488a2ff673d9aa48a91492fb89423c1b106/LICENSE
