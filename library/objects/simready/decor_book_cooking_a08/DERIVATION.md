# decor_book_cooking_a08 — support collider, 0.1.1

Collider-only revision of `decor_book_cooking_a08@0.1.0`: fit a flat cover sole.
The CoACD settings in the recipe describe the original decomposition.

Use `balance_support_foot(mode="sole", sole_band_m=0.000325)` on the
cover. Contract the fitted rectangle uniformly about its centre into the
lowest 1 mm of the visual (factor about 0.9977, then a rounding inset).
The 198.03 × 169.43 mm contact rectangle sits at the visual minimum;
the upper vertices of `hull_00` and all of `hull_01` are unchanged.

Keep the body frame, visual meshes, materials and source transforms.
Preserve the previous mass, COM, inertia and axes; the revised contact
geometry is not used to recompute mass properties.
