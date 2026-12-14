# box_corrugated_brown_b09 — contact geometry, 0.2.0

Only the collision geometry changes relative to `box_corrugated_brown_b09@0.1.1`. Preserve
its mass, center of mass, inertia, frame, visual mesh and physics material.
Do not estimate mass properties from the replacement contact surface.

Form the convex hull of the original USD visual vertices in body coordinates
(438 extreme points). Use an inscribed subset: start at the directional
extremes, add farthest points, and test the retained vertex sets after GPU
cooking. The reduced hull has 30 vertices and differs from the exact
convex solid by 0.695176 mm (Hausdorff). Keep one contact hull
for the closed carton. This bridges recessed seams by design.

Exception for uneven surfaces: the envelope's x+ p90 deviation
(1.538 mm) exceeds 1.5 mm. Compared with 0.1.1, absolute median
and p90 top error, each side's outward p90, top undercut area and stack gap
all improved. Upper-face p90 / maximum are 0.690 / 1.625 mm.
The two-high visual median gap fell from 6.005 to 0.990 mm.

A cold OvPhysX GPU cook retained all 30 final vertices without fallback.
