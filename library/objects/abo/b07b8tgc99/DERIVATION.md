# ABO B07B8TGC99: amazon brand – rivet retro steel clock, copper

Rotate the legacy scan from -Y front to the canonical +X front about the upright Z axis. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

Collision uses a fitted 64-sided disc split into four convex quadrants, not the source mesh. The scan has no glass cover, so the collider follows the open dial. The rim rises 22.334 mm above the dial and uses 32 convex sections. 4 separate convex hulls model the hands and hub; shallow dial markings are omitted. A box would obstruct the free space around the rim. Disc thickness 17.994 mm; local back X -20.164 mm, flush with the declared wall mount. Shallow recesses simplified. No moving parts.

Fixed object: no free joint, mass or inertia is authored. Mount fixed to the wall; mount.position_m is a local datum on the contact plane and mount.normal (-x) points into the wall. Not a floor-standing object. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Steel contact class based on the listed copper-finished steel case. Shared opaque dielectric estimate, including case, trim and hands. Fixed decoration only: hands do not move or indicate simulated time. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.
