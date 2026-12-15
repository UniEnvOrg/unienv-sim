# ABO B0825DHRZ7: amazon brand – stone & beam contemporary textured 2-tone resin table lamp, led bulb included, beige

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

15 bounded convex pieces from separated components with 6 axis-aligned cuts. Small trims omitted, thin parts thickened by up to 0.3 mm per side and vertices within 0.65 mm of the lowest point snapped to the visual base. Fixed, unlit assembly without articulation or cable dynamics.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Lamp checks

ABO-lamp-v2: up to 64 collision hulls. ABO-visual-sweep-v1: 12 mm sphere swept against scan. ABO-lamp-support-v2: standard downward support grid; a sparse lamp grid with 20–29 shared samples qualifies only with zero misses, zero extras and p90 ≤2 mm. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

This object has a fixed pose. The contact geometry is an approximation; no free-standing stability is assumed.

Product line: variant of `objects/abo/b0825cp44g`. The render and geometry use this listing’s own scan.
