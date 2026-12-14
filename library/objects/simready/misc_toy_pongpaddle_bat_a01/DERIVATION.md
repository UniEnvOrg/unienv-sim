# misc_toy_pongpaddle_bat_a01 — support collider, 0.1.1

Collider-only revision of `misc_toy_pongpaddle_bat_a01@0.1.0`: fit disconnected support pads.
The CoACD settings in the recipe describe the original decomposition.

Use `balance_support_foot(mode="islands", island_clearance_m=0.001)`.
Rotate to the nearest stable lower face of the visual (3.0909°).
In the lowest 0.25 mm, union projected triangles on a 1 nm grid. Inscribe
one centred, uniformly contracted oriented rectangle per support island;
use an additional 0.995 inset. Resulting pad areas: 22.54, 100.24 mm².
Clip low hulls 1.00 mm above the visual minimum and merge each pad
into its owner at that minimum. The largest correction is 2.948 mm.
The horizontal COM margin is 6.59 mm in the fitting frame. Apply the
inverse rotation to all pieces before writing local USD coordinates.

The centre piece is clipped but has no pad. Only the two end pieces
support the paddle.

Keep the body frame, visual meshes, materials and source transforms.
Preserve the previous mass, COM, inertia and axes; the revised contact
geometry is not used to recompute mass properties.
