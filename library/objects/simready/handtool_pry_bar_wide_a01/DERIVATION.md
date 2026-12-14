# handtool_pry_bar_wide_a01 — support collider, 0.1.1

Collider-only revision of `handtool_pry_bar_wide_a01@0.1.0`: fit a flat support sole.
The CoACD settings in the recipe describe the original decomposition.

Use `balance_support_foot(mode="sole")` with a 0.25 mm visual slice.
Contract the fitted rectangle about its centre into that slice (factor
about 0.9036, then 0.9999 for rounding). Merge the four corners of the
76.64 × 13.48 mm contact rectangle at the visual minimum with the
retained upper vertices of the original single hull.

Keep the body frame, visual meshes, materials and source transforms.
Preserve the previous mass, COM, inertia and axes; the revised contact
geometry is not used to recompute mass properties.
