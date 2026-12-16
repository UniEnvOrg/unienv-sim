# ABO B071KX42WG: gold tiled mirror

Rotate the legacy scan from -Y front to the canonical +X front about the upright Z axis. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

15 bounded convex pieces from connected components with CoACD for concave pieces (threshold 0.055, max 12 hulls per decomposition, seed 42). Small trims are omitted.

Fixed object: no free joint, mass or inertia is authored. Mount fixed to the wall; mount.position_m is a local datum on the contact plane and mount.normal (-x) points into the wall. Not a floor-standing object. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Reflective glass mirror. Low roughness dielectric approximates the polished face; frame shares that estimate. Original atlas, not a live reflected image; no guarantee of scene reflections. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

listing describes one component (one mirror panel, joined mesh group 1, extents 0.3084 × 0.02318 × 0.92638 m). Retain the complete scan at native metric scale.

Proxy geometry is approximate; local detail and openings may differ.
