# ABO B07149T97D: dark purple hanging pendant light

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

59 bounded pieces; scan component / shade sectors / hull count: [[0, 11, 11], [1, 11, 11]]. Vertical subdivision on tall shells, 3 additional cuts on other parts. Small trims simplified; thin surfaces thickened by up to 0.3 mm per side, sector vertices rounded to 0.01 mm. Fixed assembly without emission, articulation or cable dynamics.

Fixed object: no free joint, mass or inertia is authored. Mount fixed to the ceiling; mount.position_m is a local datum on the contact plane and mount.normal (+z) points into the ceiling. Not a floor-standing object. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Single opaque dielectric estimate for mixed lamp finishes and bulb/shade; no simulated illumination or moving parts. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Lamp checks

ABO-lamp-v2: up to 64 collision hulls. ABO-mount-grid-v2: declared datum and contact, opposed three-axis opening/depth grids on individual convex hulls. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view. Height-only discrepancy on a pendant/adjustable listing: structured listing height 1600.2 mm, scan height 848.6 mm. Both footprint axes within 12% of max(scan, 250 mm); kept native metric scan including its fixed hanging length.

Listing size disregarded: 0.3048 × 0.3048 × 1.6002 m vs scan 0.34103 × 0.34103 × 0.84861 m (category-size check). Lamp rule 4: structured listing height 1.60020 m vs fixed scan height 0.84861 m, both footprint axes within tolerance.

Proxy geometry is approximate; local detail and openings may differ.
