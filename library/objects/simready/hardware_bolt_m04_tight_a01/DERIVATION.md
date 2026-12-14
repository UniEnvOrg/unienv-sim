# hardware_bolt_m04_tight_a01 — support collider, 0.2.0

Collider-only revision of `hardware_bolt_m04_tight_a01@0.1.0`: fit the head sole and close the head-to-shaft proxy gap.
The CoACD settings in the recipe describe the original decomposition.

Use `balance_support_foot(mode="sole", base_thickness_m=0.004)` on
the head with the default 0.25 mm visual slice. Retain 24 azimuthal
extrema of the foot, inset XY by a factor of 0.999, and merge them with
the upper vertices at the original datum. Extend the complete convex XY
perimeter of the shaft to the 4.000 mm visual shoulder to close the
0.975 mm proxy gap. Keep the head and shaft as separate convex pieces.

Keep the body frame, visual meshes, materials and source transforms.
Preserve the previous mass, COM, inertia and axes; the revised contact
geometry is not used to recompute mass properties.
