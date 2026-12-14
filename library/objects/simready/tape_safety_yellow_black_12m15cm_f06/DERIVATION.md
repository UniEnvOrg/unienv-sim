# tape_safety_yellow_black_12m15cm_f06 — analytic contact box, 0.1.3

Replace the single convex collision mesh in `objects/simready/tape_safety_yellow_black_12m15cm_f06@0.1.2` with an
analytic box. Thin convex meshes can lose contact with a planar support
in OvPhysX. Do not thicken the object or change its mass properties,
body frame, visual geometry, contact material or collision filtering.

Run `unienv_sim.assets.box_collider.fit_colliders` on the parent IR, then
`apply` to the unpacked recipe. Compute oriented bounds on the convex
hull (trimesh 5.2.2); retain the AABB if smaller. Recompute full extents
from support projections. Sorted lengths: 1.000977 × 149.986961 × 12000.000183 mm.
Each box corner lies within 0.000184 mm in-plane of the hull inside the
corresponding 0.1 mm broad-face layer (limit: the larger of 1 mm and 2%
of the shorter planar extent). Preserve rounded edges in the visual only.
