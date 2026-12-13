# ABO B0825DNRYN: amazon brand – rivet scandinavian gray-wood table lamp with gray shade, led bulb included, grey

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

Open shade approximated by 24 tapered radial sectors at 0.21712–0.42820 m height. 10 separate fitted hulls for the solid body, stem and fittings, with axial slices for contoured bases. Small fasteners, some thin wires and recesses simplified. Fixed and unlit; no functional switching or articulation.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Lamp checks

ABO-lamp-v2: up to 64 collision hulls. Shade hulls 0–23. For premature (>40 mm) or extra top hits on internal fittings, split the assigned scan faces through the ray, individually or jointly. No fitting hull is deleted. Accept only improvements in total losses. Coordinates in the placed frame, zero-based IDs.

```json
{"after": {"early": 0, "extra": 0, "fitting": 0, "hulls": 34, "median_mm": 0.5528461033917909, "miss": 0, "ok": true, "p90_mm": 1.4962082786423858, "shared": 21, "sparse": true}, "before": {"early": 0, "extra": 0, "fitting": 0, "hulls": 34, "median_mm": 0.5528461033917909, "miss": 0, "ok": true, "p90_mm": 1.4962082786423858, "shared": 21, "sparse": true}, "kept": [], "reject": {}}
```

ABO-visual-sweep-v1: 12 mm sphere swept against scan. ABO-lamp-support-v2: standard downward support grid; a sparse lamp grid with 20–29 shared samples qualifies only with zero misses, zero extras and p90 ≤2 mm. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view. Sparse support criterion used: 21 shared, no misses or extras; p90 1.4962 mm.

Supplemental centre plus 7×7 grid: 36 shared hits, 14 rays through open air on both scan and proxy (no misses or extras), shared hit p90 1.8073 mm. This open lamp is not a furniture support surface.
