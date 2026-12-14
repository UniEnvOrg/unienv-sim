# decor_book_b02 — contact geometry, 0.2.2

Only the collision geometry changes relative to `decor_book_b02@0.2.1`. Preserve
its mass, center of mass, inertia, frame, visual mesh and physics material.
Do not estimate mass properties from the replacement contact surface.

Starting with the four preprocessing-off CoACD pieces from 0.2.1,
change only `hull_00`. Take the convex hull of its vertices and the
same vertices translated 1.801211478 mm inward along the thin axis
(direction (2.6631610928784915e-07, 0.9999999999999646, -0.0)). This Minkowski sum
raises the oriented thickness/length ratio from 0.007477 to 0.015000.
The result stays within the convex visual envelope. Exterior samples on
the top and four sides did not change. All four pieces cooked on the GPU.

## Previous derivation

### decor_book_b02 — contact geometry, 0.2.0

Revision of `decor_book_b02@0.1.0`: collider regenerated with CoACD preprocessing off (same recipe otherwise) to remove ~2 mm preprocessing inflation; reviewed soles re-applied where present (none on this asset).

Use the original USD mesh in its body frame and the recorded CoACD 1.0.14
parameters. The preprocessing resolution is retained but inactive. Keep the
4 resulting convex pieces and the original physics material.
Preserve the visual, frame, mass, COM, principal axes and inertia. Do not
recompute mass properties from these revised contact surfaces.
