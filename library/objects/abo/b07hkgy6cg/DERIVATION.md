# ABO B07HKGY6CG: black rectangular frame chandelier

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

48 bounded convex pieces from separated components with 12 axis-aligned cuts. Small trims omitted, thin parts thickened by up to 0.3 mm per side and vertices within 0.65 mm of the lowest point snapped to the visual base. Fixed, unlit assembly without articulation or cable dynamics.

Fixed object: no free joint, mass or inertia is authored. Mount fixed to the ceiling; mount.position_m is a local datum on the contact plane and mount.normal (+z) points into the ceiling. Not a floor-standing object. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Single opaque dielectric estimate for mixed lamp finishes and bulb/shade; no simulated illumination or moving parts. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Lamp checks

ABO-lamp-v2: up to 64 collision hulls. ABO-mount-grid-v2: declared datum and contact, opposed three-axis opening/depth grids on individual convex hulls. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view. Height-only discrepancy on a pendant/adjustable listing: structured listing height 358.9 mm, scan height 1220.5 mm. Both footprint axes within 12% of max(scan, 250 mm); kept native metric scan including its fixed hanging length.

listing describes one component (chandelier light body, welded mesh group 0, extents 0.85929 × 0.31186 × 0.29465 m). Retain the complete scan at native metric scale. Lamp rule 4: structured listing height 0.35890 m vs fixed scan height 1.22053 m, both footprint axes within tolerance.

Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b07hk3f2nh`. Separate package, not an alias.
