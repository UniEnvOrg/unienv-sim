# ABO B07HZ48ZXS: green upholstered sofa

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The converted scan uses metres and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 29 axis-aligned cuts chosen to reduce excess hull volume; separated islands have their own hulls. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion. Major surface coverage 100.00%; degenerate pieces may use a local bounding box instead.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

The source coordinates encode centimetres: interpreting them directly in metres yielded a 221 m wide sofa. Multiply the visual and all collision vertices and translations by 0.01 once, giving a 2.21 m sofa consistent with the listing. Runtime scale stays 1.

The scan uses corrected metric coordinates. Proxy geometry is approximate; local detail and openings may differ.
