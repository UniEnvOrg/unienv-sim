# Cookbook — flat cover contact proxy, 0.2.0

In bedroom_1, the 0.1.x CoACD proxy rocked on alternating sets of two
and three contacts. Its lowest point sat 1.5314 mm below the visual.
This is a collider-only revision of `decor_book_cooking_a03@0.1.1`.

* Fit `balance_support_foot(mode="sole")` to the original hull in the
  upright body frame. The visual back cover is 1.74534 mm thick at the
  centre. Its bottom 0.25 mm band fills 96.825% of its convex hull and
  96.634% of its minimum rotated rectangle. A 3 mm morphological closing bridges
  the spine groove for the connectivity and centre checks only.
* Merge the four corners of that rectangle at the visual minimum (Z ≈ 0)
  with the existing upper vertices. Replace 22 sub-datum vertices; retain
  one convex hull, with no separate thin prism. The support rectangle
  measures 182.780 × 178.710 mm (32,664.670 mm²); projected COM margin
  87.628 mm, required 8.935 mm.
* Keep the frame, source visual, physics material, 0.3031 kg mass, COM,
  inertia and language annotations unchanged. Do not recompute inertials
  from the revised contact surface.
