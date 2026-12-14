# decor_book_taiwanese_c13 — contact geometry, 0.3.0

Revision of `decor_book_taiwanese_c13@0.2.0`: collider regenerated with CoACD preprocessing off (same recipe otherwise) to remove ~2 mm preprocessing inflation; reviewed soles re-applied.

Use the original USD mesh in its body frame and the recorded CoACD 1.0.14
parameters. The preprocessing resolution is retained but inactive. Keep the
1 resulting convex piece and the original physics material.
Preserve the visual, frame, mass, COM, principal axes and inertia. Do not
recompute mass properties from these revised contact surfaces.

Reapply `balance_support_foot(mode="sole")` with the
centre-ray base thickness (25.344531 mm). Merge the sole into
`hull_00` instead of adding a separate contact prism.

## Previous derivation (historical)

### decor_book_taiwanese_c13 — flat cover contact proxy, 0.2.0

Collider-only revision of `decor_book_taiwanese_c13@0.1.0`. The lowest point of
the CoACD proxy was 2.085 mm below the visual back cover.

* Fit `balance_support_foot(mode="sole")` in the original body frame.
  The lowest 0.25 mm of the visual fills 99.274% of its convex hull and
  99.053% of its minimum rotated rectangle. A 3 mm morphological
  closing is used for connectivity and centre checks only.
* Merge the four rectangle corners at the visual minimum (Z = 0.2332 mm)
  with the original upper vertices. Replace 22 sub-datum vertices;
  retain one convex hull and no separate thin prism. The support rectangle
  measures 250.739 × 159.314 mm. The projected COM margin is 79.546 mm,
  exceeding the required 7.966 mm.
* Retain the frame, visual, material, mass, COM and inertia without
  recomputing inertials from the revised contact surface.
