# ABO B07BWK59HF: amazon brand – stone & beam andover right-facing sofa-chaise sectional, driftwood leather

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

22 bounded convex pieces from connected components with CoACD for concave pieces (threshold 0.055, max 12 hulls per decomposition, seed 42). Small trims are omitted; surface openings and support elevations are checked against the original scan before release.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.


## seat-v1 (A6 fills; A8 support: fixed grid had 8/50 visual hits (<44); largest axis-aligned rectangle within the seat patch, inset 15% each side, 7×7 grid plus centre, 40/15/40 mm p90/median/centre limits, ≥44 shared hits); 22 unchanged existing pieces + 42 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 5/9 patches, 38 hulls; skipped 70 without a hit and 265 with d>80 mm. Before {'missing': 70, 'short_cells': 65595, 'max_short_mm': 233.1239, 'phantom_cells': 384, 'max_phantom_mm': 235.3731}; after {'missing': 70, 'short_cells': 8851, 'max_short_mm': 233.1239, 'phantom_cells': 434, 'max_phantom_mm': 235.3731}.

- #1 at [79, 24]: 6301 cells, 1470.575 cm³ deficit, accepted, 1 hulls.
- #2 at [79, 56]: 1506 cells, 239.981 cm³ deficit, accepted, 1 hulls.
- #3 at [79, 120]: 7103 cells, 1752.640 cm³ deficit, remaining budget, 0 hulls.
- #4 at [79, 243]: 9625 cells, 2564.967 cm³ deficit, accepted, 4 hulls.
- #5 at [79, 334]: 1505 cells, 239.866 cm³ deficit, remaining budget, 0 hulls.
- #6 at [79, 397]: 37248 cells, 10259.074 cm³ deficit, accepted, 31 hulls.
- #7 at [158, 185]: 2034 cells, 505.763 cm³ deficit, accepted, 1 hulls.
- #8 at [178, 431]: 6 cells, 0.651 cm³ deficit, no 3x3, 0 hulls.
- #9 at [179, 291]: 2 cells, 0.209 cm³ deficit, no 3x3, 0 hulls.
back: 1/1 patches, 4 hulls; skipped 2 without a hit and 0 with d>80 mm. Before {'missing': 2, 'short_cells': 11335, 'max_short_mm': 44.2662, 'phantom_cells': 0, 'max_phantom_mm': 0}; after {'missing': 2, 'short_cells': 0, 'max_short_mm': 3.8923, 'phantom_cells': 0, 'max_phantom_mm': 2.8598}.

- #1 at [24, 129]: 11335 cells, 3981.660 cm³ deficit, accepted, 4 hulls.


## Release checks

Final proxy: 64 convex hulls including 42 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

The scan and the 126 × 61 × 33 inch listing show a complete sofa with a chaise, not a chair. Native scan 3.203 × 1.581 × 0.883 m retained.
