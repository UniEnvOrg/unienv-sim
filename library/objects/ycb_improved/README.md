# YCB Improved

`objects/ycb_improved/<id>` contains UniEnv's repaired variants of objects in
[`objects/ycb`](../ycb/README.md). These are separate packages; the original
YCB assets are unchanged. All variants listed here are `0.1.0`.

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
- **`fork`, `knife`, `spoon`:** cleaned steel base colour, fully metallic steel,
  and separate roughness for the steel and original red plastic handles.
  The original triangles, positions, normals and UVs are retained and grouped
  by material. Rough tines, the warped blade tip and bowl ripples remain.
- **`adjustable_wrench`:** the jaws and shaft use a clean, lightly textured
  steel base colour and a satin metallic finish. The original fixed jaw pose
  and rough scan geometry are unchanged.

These repairs keep the original scale, body frame and published mass. Only the
bottle, lid, padlock and tub get new COM and inertia estimates, based on the
repaired volumes and approximate relative densities, scaled to the original
mass. These are not measured mass properties. Metal-only repairs keep the
original mass properties and collision. The lid and the two clear plastic
repairs use portable alpha blending, so how they look varies by renderer.
Visual references: [YCB Object Set][photos], especially the kitchen, tool and
task-object photos. The task photo shows a different wood-block container;
this variant's shell fits the surviving scan, not that container.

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

[photos]: https://www.ycbbenchmarks.com/object-set/
[pin]: https://github.com/elpis-lab/YCB_Dataset/tree/9e8c6488a2ff673d9aa48a91492fb89423c1b106
[scans]: https://registry.opendata.aws/ycb-benchmarks/
[cc]: https://creativecommons.org/licenses/by/4.0/
[notice]: https://github.com/elpis-lab/YCB_Dataset/blob/9e8c6488a2ff673d9aa48a91492fb89423c1b106/LICENSE
