# decor_book_taiwanese_f01 — contact geometry, 0.3.0

Revision of `decor_book_taiwanese_f01@0.2.0`: collider regenerated with CoACD preprocessing off (same recipe otherwise) to remove ~2 mm preprocessing inflation; reviewed soles re-applied.

Use the original USD mesh in its body frame and the recorded CoACD 1.0.14
parameters. The preprocessing resolution is retained but inactive. Keep the
2 resulting convex pieces and the original physics material.
Preserve the visual, frame, mass, COM, principal axes and inertia. Do not
recompute mass properties from these revised contact surfaces.

Reapply `balance_support_foot(mode="sole", sole_band_m=0.001)` with the
centre-ray base thickness (24.747420 mm). Merge the sole into
`hull_00` instead of adding a separate contact prism.

## Previous derivation (historical)

### decor_book_taiwanese_f01 — flat cover contact proxy, 0.2.0

Collider-only revision of `decor_book_taiwanese_f01@0.1.0`. The lowest point of
the CoACD proxy was 1.831 mm below the visual back cover.

* Fit `balance_support_foot(mode="sole")` in the original body frame.
  The lowest 1 mm of the visual (`sole_band_m=0.001`) fills 99.724% of its convex hull and
  98.948% of its minimum rotated rectangle. The wider slice captures the shallow cover warp without
  widening the 0.25 mm proxy band or moving the datum. A 3 mm morphological
  closing is used for connectivity and centre checks only.
* Merge the four rectangle corners at the visual minimum (Z = 0.0126 mm)
  with the original upper vertices. Replace 26 sub-datum vertices;
  retain one convex hull and no separate thin prism. The support rectangle
  measures 149.969 × 219.177 mm. The projected COM margin is 73.954 mm,
  exceeding the required 7.498 mm.
* Retain the frame, visual, material, mass, COM and inertia without
  recomputing inertials from the revised contact surface.
