# kitchenware_spatula_h01 — support collider, 0.1.2

Collider-only revision of `kitchenware_spatula_h01@0.1.1`: fit disconnected support pads.
The CoACD settings in the recipe describe the original decomposition.

Use `balance_support_foot(mode="islands", island_clearance_m=0.00045)`.
Rotate to the nearest stable lower face of the visual (0.0551°).
In the lowest 0.25 mm, union projected triangles on a 1 nm grid. Inscribe
one centred, uniformly contracted oriented rectangle per support island;
use an additional 0.995 inset. Resulting pad areas: 126.54, 24.64, 271.60 mm².
Clip low hulls 0.45 mm above the visual minimum and merge each pad
into its owner at that minimum. The largest correction is 2.977 mm.
The horizontal COM margin is 20.77 mm in the fitting frame. Apply the
inverse rotation to all pieces before writing local USD coordinates.

The old lowest tip projected 2.527 mm below the visual. Split the shared
handle hull in the gap between its two pads, normal to their centroid
line. The two resulting pieces and the original broad-end piece retain
the same physics material; the override adds its third binding.

Keep the body frame, visual meshes, materials and source transforms.
Preserve the previous mass, COM, inertia and axes; the revised contact
geometry is not used to recompute mass properties.
