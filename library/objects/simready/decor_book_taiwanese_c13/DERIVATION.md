# decor_book_taiwanese_c13 — flat cover contact proxy, 0.2.0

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
