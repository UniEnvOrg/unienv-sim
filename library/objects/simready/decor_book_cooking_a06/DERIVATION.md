# decor_book_cooking_a06 — contact geometry, 0.3.0

Revision of `decor_book_cooking_a06@0.2.0`: collider regenerated with CoACD preprocessing off (same recipe otherwise) to remove ~2 mm preprocessing inflation; reviewed soles re-applied.

Use the original USD mesh in its body frame and the recorded CoACD 1.0.14
parameters. The preprocessing resolution is retained but inactive. Keep the
1 resulting convex piece and the original physics material.
Preserve the visual, frame, mass, COM, principal axes and inertia. Do not
recompute mass properties from these revised contact surfaces.

Reapply `balance_support_foot(mode="sole")` with the
centre-ray base thickness (20.841580 mm). Merge the sole into
`hull_00` instead of adding a separate contact prism.

## Previous derivation (historical)

### decor_book_cooking_a06 — flat cover contact proxy, 0.2.0

Collider-only revision of `decor_book_cooking_a06@0.1.0`. The lowest point of
the CoACD proxy was 1.869 mm below the visual back cover.

* Fit `balance_support_foot(mode="sole")` in the original body frame.
  The lowest 0.25 mm of the visual fills 96.269% of its convex hull and
  95.993% of its minimum rotated rectangle. A 3 mm morphological
  closing is used for connectivity and centre checks only.
* Merge the four rectangle corners at the visual minimum (Z = 0.1207 mm)
  with the original upper vertices. Replace 20 sub-datum vertices;
  retain one convex hull and no separate thin prism. The support rectangle
  measures 218.575 × 180.354 mm. The projected COM margin is 90.111 mm,
  exceeding the required 9.018 mm.
* Retain the frame, visual, material, mass, COM and inertia without
  recomputing inertials from the revised contact surface.
