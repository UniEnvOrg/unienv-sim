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

## Kitchen and tools

Frame and scale are unchanged. COM and inertia are estimates scaled to the retained mass.
For individual parts lacking a matching official YCB mass, the original mass is kept.

| Object | Changes besides estimated mass properties |
| --- | --- |
| `sugar_box` | No visual or collision changes needed after inspection. |
| `tomato_soup_can` | Separated clean satin metal ends from the original printed label; retained raised can details. Refit under-sized collision to the can outline. Also removed 4 degenerate or duplicate scan triangles. |
| `tuna_fish_can` | Separated clean satin metal ends from the original printed label; retained raised can details. Refit under-sized collision to the can outline. Also removed 8 degenerate or duplicate scan triangles. |
| `bowl` | Removed 12 tiny degenerate or duplicate faces from collapsed scan fragments. Fitted a segmented support and thin dish walls; the interior is open in collision. Reduced baked glare, retaining red enamel and fine scan speckle. |
| `mug` | Removed 12 tiny degenerate or duplicate faces from collapsed scan fragments. Fitted open collision walls and separate handle sectors, leaving the mug cavity and handhold free. Reduced baked glare, retaining red enamel and fine scan speckle. |
| `pitcher_base` | Refit the collision with short sections following the taper, lid and exposed handle. This leaves the handle opening clear; the lid stays fixed and the closed pitcher cannot be opened. |
| `plate` | Fitted a segmented support and thin dish walls; the interior is open in collision. Reduced baked glare, retaining red enamel and fine scan speckle. |
| `spatula` | No visual or collision changes needed after inspection. |
| `sponge` | Removed 8 tiny degenerate or duplicate faces from collapsed scan fragments. |
| `scissors` | Separated the steel region from the original non-metal surfaces and removed the baked reflection from the steel. Scissors are a fixed pose, not an articulated tool; collision unchanged. |
| `flat_screwdriver` | Separated the steel region from the original non-metal surfaces and removed the baked reflection from the steel. Segmented collision follows the thin shaft and bulbous grip. |
| `phillips_screwdriver` | Separated the steel region from the original non-metal surfaces and removed the baked reflection from the steel. Segmented collision follows the thin shaft and bulbous grip. |
| `hammer` | Separated the entire forged head including both claws from the original wood handle. Used a satin neutral steel finish instead of dark baked reflection; retained the scanned silhouette. |
| `large_marker` | No visual or collision changes needed after inspection. |
| `power_drill` | Separated the steel region from the original non-metal surfaces and removed the baked reflection from the steel. Also removed 4 degenerate or duplicate scan triangles. The trigger, chuck and battery are not articulated. |
| `master_chef_can` | Refit 1 collision piece to the outline. Retained original scanned lid and label to preserve the lid stamps and colour. |

## Play and shape objects

Frame and scale are unchanged. COM and inertia are estimates scaled to the retained mass.
For individual parts lacking a matching official YCB mass, the original mass is kept.

| Object | Changes besides estimated mass properties |
| --- | --- |
| `a_lego_duplo` | Reduced the small part texture to 512²; retained its colours and identifiers. |
| `b_lego_duplo` | Reduced the dense mesh where the silhouette and texture mapping met the error limit. Reduced the small part texture to 512²; retained its colours and identifiers. |
| `c_lego_duplo` | Reduced the small part texture to 512²; retained its colours and identifiers. |
| `d_lego_duplo` | No visual or collision changes needed after inspection. |
| `e_lego_duplo` | Three separated collision pieces leave the arch opening clear. Removed 4 duplicated or degenerate scan triangles. |
| `f_lego_duplo` | No visual or collision changes needed after inspection. |
| `g_lego_duplo` | Cart wheels and pull string remain fixed in the scan pose; the thin string is not a separate simulated part. |
| `a_toy_airplane` | The assembled toy is rigid; the scan has fused propeller and wheel connections, not moving parts. Retained its existing collision. |
| `b_toy_airplane` | The toy driver stays one rigid part; its scan and collision were usable as authored. |
| `c_toy_airplane` | Refit the driver bit, leaving its hexagonal blind socket open. |
| `d_toy_airplane` | No visual or collision changes needed after inspection. |
| `e_toy_airplane` | No visual or collision changes needed after inspection. |
| `b_colored_wood_blocks` | Clean 25.4 mm cube with rounded edges, original wood grain reprojected onto flat faces, and matching collision. |
| `rubiks_cube` | No mesh or colour changes needed. The cube is one rigid scan, not puzzle articulation. |
| `wood_block` | No visual or collision changes needed after inspection. |

## Sport, hardware and small objects

Frame and scale are unchanged. COM and inertia are estimates scaled to the retained mass.
For individual parts lacking a matching official YCB mass, the original mass is kept.

| Object | Changes besides estimated mass properties |
| --- | --- |
| `b_marbles` | Fitted the rolling collider to the measured radius rather than an undersized polyhedron. Retained the visible coloured swirl and baked reflections; the layered glass interior was not reconstructed. |
| `baseball` | Fitted the rolling collider to the measured radius rather than an undersized polyhedron. |
| `chain` | Links are fused in the scan; retained the single rigid object and its existing collision rather than inventing individual links. |
| `dice` | Reduced the dense mesh where the silhouette and texture mapping met the error limit. Reduced the small part texture to 512²; retained its colours and identifiers. |
| `extra_large_clamp` | Refit 26 short collision pieces around the pivot, each branch and the small jaw tips. Collision leaves room between the jaws and between the handles; the tips touch in the scan. The fixed scan is not an articulated clamp. |
| `foam_brick` | Fitted the brick collision around its three shallow recesses. |
| `golf_ball` | Fitted the rolling collider to the measured radius rather than an undersized polyhedron. |
| `mini_soccer_ball` | Fitted the rolling collider to the measured radius rather than an undersized polyhedron. Regularized the uneven mesh while retaining the original overall bounds and printed panel placement. Doubled or smeared print remains in the scan. |
| `racquetball` | Fitted the rolling collider to the measured radius rather than an undersized polyhedron. Removed a grey scan patch and reduced the plain blue texture to 512². |
| `softball` | Fitted the rolling collider to the measured radius rather than an undersized polyhedron. |
| `tennis_ball` | Fitted the rolling collider to the measured radius rather than an undersized polyhedron. |

## Deliberately omitted

- **`a_marbles`:** the fused, distorted scan cannot represent individual
  rolling marbles, and publishing it as a rigid pile would not make it useful.
  The original scan remains available unchanged. Use
  `objects/ycb_improved/b_marbles` for a single marble.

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
