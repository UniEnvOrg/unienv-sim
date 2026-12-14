# kitchenware_pan_c01 — support collider, 0.2.0

Collider-only revision of `kitchenware_pan_c01@0.1.1`: trim the pan base against the visual profile.
The CoACD settings in the recipe describe the original decomposition.

Only the base (`hull_07`, eighth piece) changes. It previously extended
4.13 mm below the visual. Intersect its convex solid with the lower planes
of the pan body: visual vertices with radius <131 mm and Z <15 mm,
keeping planes with outward normal Z <−0.15. Sample 24 azimuthal extrema
on the floor and 24 on the curved edge (half-sector offset); complete the
64 vertices by adding the largest remaining outward deviations. This trim
only removes material.
The unchanged authored COM makes the pan rest at about 10° on its base and handle, so G13 reports the upright (+Z) support check as failed.

Keep the body frame, visual meshes, materials and source transforms.
Preserve the previous mass, COM, inertia and axes; the revised contact
geometry is not used to recompute mass properties.
