# ABO B075YLMBYB: brown snowy cabin print

Rotate the legacy scan 90° about Z to the canonical +X front. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

5 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; separated islands have their own hulls. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion. Major surface coverage 125.31%; degenerate pieces may use a local bounding box instead.

Fixed object: no free joint, mass or inertia is authored. Mounted at the measured visual extremum; no emission or articulation. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

Omit 2 low-alpha glazing triangles (centroid atlas alpha below 100/255) from the visual mesh only to reveal the textured print in opaque renderers. No collision changes.

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.
