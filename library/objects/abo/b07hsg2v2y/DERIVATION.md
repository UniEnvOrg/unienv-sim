# ABO B07HSG2V2Y: amazon brand – rivet tinted-glass and metal round coffee table with storage shelf, brown, gold and walnut finish

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

16 bounded convex pieces from connected components with CoACD for concave pieces (threshold 0.055, max 12 hulls per decomposition, seed 42). Small trims are omitted; surface openings and support elevations are checked against the original scan before release.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

Repacked the ABO base-colour atlas from the original GLB, omitting explicit identity baseColorFactor values before flattening the two materials to avoid 8-bit multiplication overflow. Both RGB tiles match the opaque source images after bicubic resizing. Geometry, UVs, collision, placement and physics are unchanged from 0.1.0.
