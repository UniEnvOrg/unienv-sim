# ABO B076V9MWFL: amazon brand - solimo wall clock - paramount dark paneling

Rotate the legacy scan from -Y front to the canonical +X front about the upright Z axis. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

31 bounded convex pieces from connected components with CoACD for concave pieces (threshold 0.055, max 12 hulls per decomposition, seed 42). Small trims are omitted; surface openings and support elevations are approximate.

Fixed object: no free joint, mass or inertia is authored. Mount fixed to the wall; mount.position_m is a local datum at the measured back or upper extremum and mount.normal (-x) points into the wall. Not a floor-standing object. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Clock face represented as glass based on listing materials. Shared opaque dielectric estimate, including case, trim and hands. Fixed decoration only: hands do not move or indicate simulated time. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

Omitted the separate front cover of the source visual (2,800 triangles) because it renders opaque and obscures the textured clock face. The collision model retains the original extent.

Mounting uses the outer scan extent; a flush planar patch is not assumed.

This object has a fixed pose. The contact geometry is an approximation; no free-standing stability is assumed.
