# utensil_knife_cleaver_b04 — support collider, 0.1.2

Collider-only revision of `utensil_knife_cleaver_b04@0.1.1`: fit disconnected support pads.
The CoACD settings in the recipe describe the original decomposition.

Use `balance_support_foot(mode="islands", island_clearance_m=0.0005)`.
Rotate to the nearest stable lower face of the visual (3.3496°).
In the lowest 0.25 mm, union projected triangles on a 1 nm grid. Inscribe
one centred, uniformly contracted oriented rectangle per support island;
use an additional 0.995 inset. Resulting pad areas: 86.95, 153.54 mm².
Clip low hulls 0.50 mm above the visual minimum and merge each pad
into its owner at that minimum. The largest correction is 0.465 mm.
The horizontal COM margin is 8.74 mm in the fitting frame. Apply the
inverse rotation to all pieces before writing local USD coordinates.

Keep the body frame, visual meshes, materials and source transforms.
Preserve the previous mass, COM, inertia and axes; the revised contact
geometry is not used to recompute mass properties.
