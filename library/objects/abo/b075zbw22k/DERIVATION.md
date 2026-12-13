# ABO B075ZBW22K: amazon brand – stone & beam bryson tall narrow 3-drawer bookcase, wood

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

44 retained hulls plus five fitted frame boxes. Connected components subdivided by 4 axis-aligned cuts chosen to reduce excess hull volume; separated islands have their own hulls. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

0.2.0: Split the convex top corners into separate uprights and a lintel so no diagonal face intrudes into the top shelf. Retain the shelf supports and drawer fronts. Changes are confined to collision and documentation; visual geometry and textures are unchanged.
