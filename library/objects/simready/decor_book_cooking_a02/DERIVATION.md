# decor_book_cooking_a02 — flat cover contact proxy, 0.2.0

Collider-only revision of `decor_book_cooking_a02@0.1.0`. The lowest point of
the CoACD proxy was 1.658 mm below the visual back cover.

* Fit `balance_support_foot(mode="sole")` in the original body frame.
  The lowest 0.25 mm of the visual fills 98.073% of its convex hull and
  97.966% of its minimum rotated rectangle. A 3 mm morphological
  closing is used for connectivity and centre checks only.
* Merge the four rectangle corners at the visual minimum (Z = 0.0000 mm)
  with the original upper vertices. Replace 18 sub-datum vertices;
  retain one convex hull and no separate thin prism. The support rectangle
  measures 199.793 × 145.896 mm. The projected COM margin is 72.580 mm,
  exceeding the required 7.295 mm.
* Retain the frame, visual, material, mass, COM and inertia without
  recomputing inertials from the revised contact surface.
