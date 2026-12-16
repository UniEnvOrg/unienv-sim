# ABO B082L1F4MS: black high-back office chair with silver arm supports and a five-spoke caster base

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces. Connected components subdivided by 5 axis-aligned cuts chosen to reduce excess hull volume; separated islands have their own hulls. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion. Major surface coverage 94.98%; degenerate pieces may use a local bounding box instead.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its adjusted base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

Retain the native metric scale of the scan. Used the bounded component and axis-cut recovery fit after an over-budget decomposition.

Lift near-black atlas texels (all RGB channels below 30) to charcoal sRGB (30,30,30) so shading is visible on the GL route. UVs, geometry and other colours unchanged.

Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b082kyymz6`. Separate package, not an alias.
