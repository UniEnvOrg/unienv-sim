# ABO B075X12HW9: rivetto lampada da terra moderna con lampadina, legno e ottone

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

Open shade approximated by 24 tapered radial sectors at 1.19167–1.44678 m height. 17 separate fitted hulls for the solid body, stem and fittings, with axial slices for contoured bases. Small fasteners, some thin wires and recesses simplified. Fixed and unlit; no functional switching or articulation.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Lamp checks

ABO-lamp-v2: up to 64 collision hulls. Shade hulls 0–23. For premature (>40 mm) or extra top hits on internal fittings, split the assigned scan faces through the ray, individually or jointly. No fitting hull is deleted. Accept only improvements in total losses. Coordinates in the placed frame, zero-based IDs.

```json
{"after": {"early": 1, "extra": 0, "fitting": 1, "hulls": 41, "median_mm": 0.1226345909540981, "miss": 1, "ok": true, "p90_mm": 6.513717265627994, "shared": 62, "sparse": false}, "before": {"early": 58, "extra": 15, "fitting": 58, "hulls": 35, "median_mm": 1169.0509296909988, "miss": 0, "ok": false, "p90_mm": 1180.0144567509137, "shared": 63, "sparse": false}, "kept": [{"after": 43, "before": 58, "cuts": [{"axis": 1, "children": [35, 36], "parent": 28, "plane_m": 0.11765796279999996}], "h_after": 0, "h_before": 0, "ray": 106}, {"after": 33, "before": 43, "cuts": [{"axis": 0, "children": [41, 42], "parent": 35, "plane_m": 0.058829538599999974}], "h_after": 0, "h_before": 0, "ray": 18}, {"after": 25, "before": 33, "cuts": [{"axis": 0, "children": [47, 48], "parent": 41, "plane_m": -0.11765907719999998}], "h_after": 0, "h_before": 0, "ray": 67}, {"after": 17, "before": 25, "cuts": [{"axis": 1, "children": [53, 54], "parent": 48, "plane_m": 0.02941449069999998}], "h_after": 0, "h_before": 0, "ray": 71}, {"after": 7, "before": 17, "cuts": [{"axis": 1, "children": [59, 60], "parent": 42, "plane_m": -0.0882434721}], "h_after": 0, "h_before": 0, "ray": 30}, {"after": 1, "before": 7, "cuts": [{"axis": 0, "children": [65, 66], "parent": 53, "plane_m": 0.0}], "h_after": 0, "h_before": 0, "ray": 49}], "reject": {}}
```

ABO-visual-sweep-v1: 12 mm sphere swept against scan. ABO-lamp-support-v2: standard downward support grid; a sparse lamp grid with 20–29 shared samples qualifies only with zero misses, zero extras and p90 ≤2 mm. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
