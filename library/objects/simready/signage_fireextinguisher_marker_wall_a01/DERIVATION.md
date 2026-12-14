# signage_fireextinguisher_marker_wall_a01 — analytic contact box, 0.1.1

Replace the single convex collision mesh in `objects/simready/signage_fireextinguisher_marker_wall_a01@0.1.0` with an
analytic box. Thin convex meshes can lose contact with a planar support
in OvPhysX. Do not thicken the object or change its mass properties,
body frame, visual geometry, contact material or collision filtering.

Run `unienv_sim.assets.box_collider.fit_colliders` on the parent IR, then
`apply` to the unpacked recipe. Compute oriented bounds on the convex
hull (trimesh 5.2.2); retain the AABB if smaller. Recompute full extents
from support projections. Sorted lengths: 1.076776 × 136.000022 × 204.000011 mm.
Each box corner lies within 0.987101 mm in-plane of the hull inside the
corresponding 0.1 mm broad-face layer (limit: the larger of 1 mm and 2%
of the shorter planar extent). Preserve rounded edges in the visual only.
