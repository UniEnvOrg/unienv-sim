# box_corrugated_white_b25 — contact geometry, 0.2.0

Only the collision geometry changes relative to `box_corrugated_white_b25@0.1.2`. Preserve
its mass, center of mass, inertia, frame, visual mesh and physics material.
Do not estimate mass properties from the replacement contact surface.

Form the convex hull of the original USD visual vertices in body coordinates
(383 extreme points). Use an inscribed subset: start at the directional
extremes, add farthest points, and test the retained vertex sets after GPU
cooking. The reduced hull has 24 vertices and differs from the exact
convex solid by 0.640197 mm (Hausdorff). Keep one contact hull
for the closed carton. This bridges recessed seams by design.

The unmodified envelope rocked and slid. Apply `balance_support_foot` with
`mode="sole"`, `sole_band_m=0.001` and central base thickness
`0.00011928090590917356` m. Intersect the resulting hull with the
vertical prism over the convex XY footprint of the visual. Use the retained
GPU-cooked vertices as the authored points. The coplanar base at the visual
minimum retains 99.511% of the clipped sole area. The symmetric Hausdorff
distance between the final and exact convex solids clipped 2 mm above the
base is 0.781158 mm. Within the base and transition band the XY
extent stays within the visual bounds plus 0.5 mm.

A cold OvPhysX GPU cook retained all 24 final vertices without fallback.
