# box_corrugated_brown_b12 — contact geometry, 0.2.0

Only the collision geometry changes relative to `box_corrugated_brown_b12@0.1.1`. Preserve
its mass, center of mass, inertia, frame, visual mesh and physics material.
Do not estimate mass properties from the replacement contact surface.

Form the convex hull of the original USD visual vertices in body coordinates
(389 extreme points). Use an inscribed subset: start at the directional
extremes, add farthest points, and test the retained vertex sets after GPU
cooking. The reduced hull has 28 vertices and differs from the exact
convex solid by 0.724100 mm (Hausdorff). Keep one contact hull
for the closed carton. This bridges recessed seams by design.

A cold OvPhysX GPU cook retained all 28 final vertices without fallback.
