# ABO B073P46SGR: brass exposed bulb chandelier

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 5 axis-aligned cuts chosen to reduce excess hull volume; separated islands have their own hulls. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and lowermost vertices within 0.65 mm snapped to the visual base. Mount plane and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Mount fixed to the ceiling; mount.position_m is a local datum on the contact plane and mount.normal (+z) points into the ceiling. Not a floor-standing object. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Single opaque dielectric estimate for mixed lamp finishes and bulb/shade; no simulated illumination or moving parts. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

Listing size disregarded: 0.5715 × 0.20002 × 0.44132 m vs scan 0.58839 × 0.53189 × 1.0588 m (category-size check).

Proxy geometry is approximate; local detail and openings may differ.
