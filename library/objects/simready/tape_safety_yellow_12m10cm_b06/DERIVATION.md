# tape_safety_yellow_12m10cm_b06 — analytic contact box, 0.2.2

Replace the single convex collision mesh in `objects/simready/tape_safety_yellow_12m10cm_b06@0.2.1` with an
analytic box. Thin convex meshes can lose contact with a planar support
in OvPhysX. Do not thicken the object or change its mass properties,
body frame, visual geometry, contact material or collision filtering.

Run `unienv_sim.assets.box_collider.fit_colliders` on the parent IR, then
`apply` to the unpacked recipe. Compute oriented bounds on the convex
hull (trimesh 5.2.2); retain the AABB if smaller. Recompute full extents
from support projections. Sorted lengths: 1.000000 × 99.999997 × 12000.000000 mm.
Each box corner lies within 0.000000 mm in-plane of the hull inside the
corresponding 0.1 mm broad-face layer (limit: the larger of 1 mm and 2%
of the shorter planar extent). Preserve rounded edges in the visual only.
