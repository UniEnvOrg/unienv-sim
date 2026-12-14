# ABO B07QGWNJB3: stool

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

11 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 11 → 11 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 1.1964763 of 1.1964763 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
depth-z,1498,early,0,0,0,0.0,5721,5721,no_gain
depth-z,1497,early,0,0,0,-0.003991591261261251,5721,5721,no_gain
depth-z,1499,early,0,0,0,0.003991591261261279,5721,5721,no_gain
depth-z,1496,early,0,0,0,-0.00798318252252253,5721,5721,no_gain
depth-z,1500,early,0,0,0,0.00798318252252253,5721,5721,no_gain
depth-z,1495,early,0,0,0,-0.011974773783783782,5721,5721,no_gain
depth-z,1501,early,0,0,0,0.011974773783783782,5721,5721,no_gain
depth-z,1502,early,0,0,0,0.015966365045045033,5721,5721,no_gain
depth-z,1494,early,0,0,0,-0.01596636504504506,5721,5721,no_gain
depth-z,1493,early,0,0,0,-0.019957956306306285,5721,5721,no_gain
depth-z,1503,early,0,0,0,0.019957956306306313,5721,5721,no_gain
depth-z,1492,early,0,0,0,-0.023949547567567564,5721,5721,no_gain
depth-z,1504,early,0,0,0,0.023949547567567564,5721,5721,no_gain
depth-z,1491,early,0,0,0,-0.027941138828828815,5721,5721,no_gain
depth-z,1505,early,0,0,0,0.027941138828828843,5721,5721,no_gain
depth-z,1601,early,0,0,0,-0.031932730090090095,5721,5721,no_gain
depth-z,1617,early,0,0,0,0.03193273009009012,5721,5721,no_gain
depth-z,1618,early,0,0,0,0.03592432135135132,5721,5721,no_gain
depth-z,1600,early,0,0,0,-0.035924321351351374,5721,5721,no_gain
depth-z,1599,early,0,0,0,-0.039915912612612625,5721,5721,no_gain
depth-z,1619,early,0,0,0,0.039915912612612625,5721,5721,no_gain
depth-z,1598,early,0,0,0,-0.04390750387387385,5721,5721,no_gain
depth-z,1620,early,0,0,0,0.04390750387387388,5721,5721,no_gain
depth-z,1708,early,0,0,0,-0.04789909513513513,5721,5721,no_gain
depth-z,1732,early,0,0,0,0.04789909513513513,5721,5721,no_gain
depth-z,1733,early,0,0,0,0.05189068639639638,5721,5721,no_gain
depth-z,1707,early,0,0,0,-0.05189068639639641,5721,5721,no_gain
depth-z,1706,early,0,0,0,-0.05588227765765766,5721,5721,no_gain
depth-z,1734,early,0,0,0,0.055882277657657686,5721,5721,no_gain
depth-z,1846,early,0,0,0,0.05987386891891888,5721,5721,no_gain
depth-z,1816,early,0,0,0,-0.05987386891891894,5721,5721,no_gain
depth-z,1815,early,0,0,0,-0.06386546018018019,5721,5721,no_gain
depth-z,1847,early,0,0,0,0.06386546018018019,5721,5721,no_gain
depth-z,1848,early,0,0,0,0.06785705144144144,5721,5721,no_gain
depth-z,1814,early,0,0,0,-0.06785705144144147,5721,5721,no_gain
depth-z,1924,early,0,0,0,-0.07184864270270269,5721,5721,no_gain
depth-z,1960,early,0,0,0,0.07184864270270275,5721,5721,no_gain
depth-z,1923,early,0,0,0,-0.07584023396396397,5721,5721,no_gain
depth-z,1961,early,0,0,0,0.075840233963964,5721,5721,no_gain
depth-z,2073,early,0,0,0,0.0798318252252252,5721,5721,no_gain
depth-z,2033,early,0,0,0,-0.07983182522522522,5721,5721,no_gain
depth-z,2032,early,0,0,0,-0.0838234164864865,5721,5721,no_gain
depth-z,2074,early,0,0,0,0.0838234164864865,5721,5721,no_gain
depth-z,2142,early,0,0,0,-0.08781500774774775,5721,5721,no_gain
depth-z,2186,early,0,0,0,0.08781500774774775,5721,5721,no_gain
depth-z,2252,early,0,0,0,-0.091806599009009,5721,5721,no_gain
depth-z,2298,early,0,0,0,0.09180659900900906,5721,5721,no_gain
depth-z,2299,early,0,0,0,0.09579819027027026,5721,5721,no_gain
depth-z,2251,early,0,0,0,-0.09579819027027028,5721,5721,no_gain
depth-z,2411,early,0,0,0,0.09978978153153151,5721,5721,no_gain
depth-z,2361,early,0,0,0,-0.09978978153153155,5721,5721,no_gain
depth-z,2471,early,0,0,0,-0.10378137279279279,5721,5721,no_gain
depth-z,2523,early,0,0,0,0.10378137279279281,5721,5721,no_gain
depth-z,2470,early,0,0,0,-0.10777296405405407,5721,5721,no_gain
depth-z,2524,early,0,0,0,0.10777296405405407,5721,5721,no_gain
depth-z,2636,early,0,0,0,0.11176455531531532,5721,5721,no_gain
depth-z,2580,early,0,0,0,-0.11176455531531533,5721,5721,no_gain
depth-z,2748,early,0,0,0,0.11575614657657657,5721,5721,no_gain
depth-z,2690,early,0,0,0,-0.11575614657657658,5721,5721,no_gain
depth-z,2800,early,0,0,0,-0.11974773783783785,5721,5721,no_gain
depth-z,2860,early,0,0,0,0.11974773783783788,5721,5721,no_gain
depth-z,2910,early,0,0,0,-0.12373932909909911,5721,5721,no_gain
depth-z,2972,early,0,0,0,0.12373932909909913,5721,5721,no_gain
depth-z,3084,early,0,0,0,0.12773092036036032,5721,5721,no_gain
depth-z,3020,early,0,0,0,-0.12773092036036038,5721,5721,no_gain
depth-z,3130,early,0,0,0,-0.13172251162162163,5721,5721,no_gain
depth-z,3196,early,0,0,0,0.13172251162162163,5721,5721,no_gain
depth-z,3351,early,0,0,0,-0.13571410288288288,5721,5721,no_gain
depth-z,3419,early,0,0,0,0.13571410288288288,5721,5721,no_gain
depth-z,3461,early,0,0,0,-0.13970569414414413,5721,5721,no_gain
depth-z,3531,early,0,0,0,0.1397056941441442,5721,5721,no_gain
depth-z,3754,early,0,0,0,0.14369728540540538,5721,5721,no_gain
depth-z,3682,early,0,0,0,-0.1436972854054054,5721,5721,no_gain
depth-z,3792,early,0,0,0,-0.1476888766666667,5721,5721,no_gain
depth-z,3866,early,0,0,0,0.1476888766666667,5721,5721,no_gain
depth-z,4013,early,0,0,0,-0.15168046792792794,5721,5721,no_gain
depth-z,4089,early,0,0,0,0.15168046792792794,5721,5721,no_gain
depth-z,4234,early,0,0,0,-0.1556720591891892,5721,5721,no_gain
depth-z,4312,early,0,0,0,0.1556720591891892,5721,5721,no_gain
depth-z,4566,early,0,0,0,-0.15966365045045045,5721,5721,no_gain
depth-z,4646,early,0,0,0,0.15966365045045045,5721,5721,no_gain
depth-z,4980,early,0,0,0,0.1636552417117117,5721,5721,no_gain
depth-z,4898,early,0,0,0,-0.16365524171171172,5721,5721,no_gain
depth-z,5341,early,0,0,0,-0.16764683297297298,5721,5721,no_gain
depth-z,5425,early,0,0,0,0.167646832972973,5721,5721,no_gain
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: -z early 911.56 cm² (59.291%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.


## seat-v1/A6 deficit fills; 11 unchanged existing pieces + 4 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) only, slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 4/8 patches, 4 hulls; skipped 49 without a hit and 6 with d>80 mm. Before {'missing': 49, 'short_cells': 590, 'max_short_mm': 96.3983, 'phantom_cells': 0, 'max_phantom_mm': 0}; after {'missing': 49, 'short_cells': 20, 'max_short_mm': 96.3983, 'phantom_cells': 0, 'max_phantom_mm': 0.0}.

- #1 at [22, 3]: 47 cells, 12.354 cm³ deficit, accepted, 1 hulls.
- #2 at [22, 16]: 401 cells, 199.786 cm³ deficit, accepted, 1 hulls.
- #3 at [37, 5]: 8 cells, 0.835 cm³ deficit, no 3x3, 0 hulls.
- #4 at [38, 2]: 92 cells, 47.764 cm³ deficit, accepted, 1 hulls.
- #5 at [68, 11]: 1 cells, 0.346 cm³ deficit, no 3x3, 0 hulls.
- #6 at [70, 12]: 1 cells, 0.200 cm³ deficit, no 3x3, 0 hulls.
- #7 at [71, 15]: 2 cells, 0.202 cm³ deficit, no 3x3, 0 hulls.
- #8 at [78, 32]: 32 cells, 3.428 cm³ deficit, accepted, 1 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: residual, 0 residual horizontal events. Final proxy: 15 convex pieces. No motion or articulation claimed.
