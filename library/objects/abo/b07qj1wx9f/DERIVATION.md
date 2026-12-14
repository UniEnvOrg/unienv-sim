# ABO B07QJ1WX9F: stool

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

11 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 11 → 11 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 1.0889311 of 1.0889311 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
depth-z,1512,early,0,0,0,0.0019922385714285507,5877,5877,no_gain
depth-z,1511,early,0,0,0,-0.0019922385714285507,5877,5877,no_gain
depth-z,1513,early,0,0,0,0.0059767157142857075,5877,5877,no_gain
depth-z,1510,early,0,0,0,-0.0059767157142857075,5877,5877,no_gain
depth-z,1514,early,0,0,0,0.009961192857142864,5877,5877,no_gain
depth-z,1509,early,0,0,0,-0.009961192857142864,5877,5877,no_gain
depth-z,1515,early,0,0,0,0.013945669999999993,5877,5877,no_gain
depth-z,1508,early,0,0,0,-0.013945669999999993,5877,5877,no_gain
depth-z,1516,early,0,0,0,0.01793014714285715,5877,5877,no_gain
depth-z,1507,early,0,0,0,-0.01793014714285715,5877,5877,no_gain
depth-z,1517,early,0,0,0,0.02191462428571428,5877,5877,no_gain
depth-z,1506,early,0,0,0,-0.02191462428571428,5877,5877,no_gain
depth-z,1518,early,0,0,0,0.02589910142857141,5877,5877,no_gain
depth-z,1505,early,0,0,0,-0.02589910142857141,5877,5877,no_gain
depth-z,1519,early,0,0,0,0.029883578571428593,5877,5877,no_gain
depth-z,1504,early,0,0,0,-0.029883578571428565,5877,5877,no_gain
depth-z,1632,early,0,0,0,0.033868055714285694,5877,5877,no_gain
depth-z,1615,early,0,0,0,-0.03386805571428572,5877,5877,no_gain
depth-z,1633,early,0,0,0,0.03785253285714285,5877,5877,no_gain
depth-z,1614,early,0,0,0,-0.03785253285714288,5877,5877,no_gain
depth-z,1634,early,0,0,0,0.04183701000000001,5877,5877,no_gain
depth-z,1613,early,0,0,0,-0.04183701000000001,5877,5877,no_gain
depth-z,1635,early,0,0,0,0.04582148714285711,5877,5877,no_gain
depth-z,1612,early,0,0,0,-0.04582148714285714,5877,5877,no_gain
depth-z,1748,early,0,0,0,0.049805964285714266,5877,5877,no_gain
depth-z,1723,early,0,0,0,-0.049805964285714294,5877,5877,no_gain
depth-z,1749,early,0,0,0,0.05379044142857142,5877,5877,no_gain
depth-z,1722,early,0,0,0,-0.05379044142857142,5877,5877,no_gain
depth-z,1750,early,0,0,0,0.05777491857142858,5877,5877,no_gain
depth-z,1721,early,0,0,0,-0.05777491857142858,5877,5877,no_gain
depth-z,1863,early,0,0,0,0.061759395714285736,5877,5877,no_gain
depth-z,1832,early,0,0,0,-0.061759395714285736,5877,5877,no_gain
depth-z,1864,early,0,0,0,0.06574387285714284,5877,5877,no_gain
depth-z,1831,early,0,0,0,-0.06574387285714284,5877,5877,no_gain
depth-z,1865,early,0,0,0,0.06972835,5877,5877,no_gain
depth-z,1830,early,0,0,0,-0.06972835,5877,5877,no_gain
depth-z,1978,early,0,0,0,0.07371282714285715,5877,5877,no_gain
depth-z,1941,early,0,0,0,-0.07371282714285715,5877,5877,no_gain
depth-z,1979,early,0,0,0,0.07769730428571431,5877,5877,no_gain
depth-z,1940,early,0,0,0,-0.07769730428571428,5877,5877,no_gain
depth-z,2092,early,0,0,0,0.08168178142857146,5877,5877,no_gain
depth-z,2051,early,0,0,0,-0.08168178142857144,5877,5877,no_gain
depth-z,2093,early,0,0,0,0.08566625857142857,5877,5877,no_gain
depth-z,2162,early,0,0,0,-0.08566625857142857,5877,5877,no_gain
depth-z,2206,early,0,0,0,0.08965073571428572,5877,5877,no_gain
depth-z,2161,early,0,0,0,-0.08965073571428572,5877,5877,no_gain
depth-z,2319,early,0,0,0,0.09363521285714288,5877,5877,no_gain
depth-z,2272,early,0,0,0,-0.09363521285714285,5877,5877,no_gain
depth-z,2320,early,0,0,0,0.09761968999999998,5877,5877,no_gain
depth-z,2271,early,0,0,0,-0.09761969000000001,5877,5877,no_gain
depth-z,2433,early,0,0,0,0.10160416714285714,5877,5877,no_gain
depth-z,2382,early,0,0,0,-0.10160416714285714,5877,5877,no_gain
depth-z,2546,early,0,0,0,0.1055886442857143,5877,5877,no_gain
depth-z,2493,early,0,0,0,-0.10558864428571428,5877,5877,no_gain
depth-z,2659,early,0,0,0,0.1095731214285714,5877,5877,no_gain
depth-z,2604,early,0,0,0,-0.10957312142857144,5877,5877,no_gain
depth-z,2660,early,0,0,0,0.11355759857142855,5877,5877,no_gain
depth-z,2603,early,0,0,0,-0.11355759857142857,5877,5877,no_gain
depth-z,2773,early,0,0,0,0.11754207571428571,5877,5877,no_gain
depth-z,2714,early,0,0,0,-0.11754207571428572,5877,5877,no_gain
depth-z,2886,early,0,0,0,0.12152655285714287,5877,5877,no_gain
depth-z,2825,early,0,0,0,-0.12152655285714287,5877,5877,no_gain
depth-z,2999,early,0,0,0,0.12551103000000002,5877,5877,no_gain
depth-z,2936,early,0,0,0,-0.12551103,5877,5877,no_gain
depth-z,3112,early,0,0,0,0.12949550714285718,5877,5877,no_gain
depth-z,3047,early,0,0,0,-0.12949550714285715,5877,5877,no_gain
depth-z,3337,early,0,0,0,0.13347998428571434,5877,5877,no_gain
depth-z,3270,early,0,0,0,-0.13347998428571428,5877,5877,no_gain
depth-z,3450,early,0,0,0,0.13746446142857144,5877,5877,no_gain
depth-z,3381,early,0,0,0,-0.13746446142857144,5877,5877,no_gain
depth-z,3563,early,0,0,0,0.14144893857142854,5877,5877,no_gain
depth-z,3492,early,0,0,0,-0.1414489385714286,5877,5877,no_gain
depth-z,3788,early,0,0,0,0.1454334157142857,5877,5877,no_gain
depth-z,3715,early,0,0,0,-0.1454334157142857,5877,5877,no_gain
depth-z,4013,early,0,0,0,0.14941789285714285,5877,5877,no_gain
depth-z,3938,early,0,0,0,-0.14941789285714285,5877,5877,no_gain
depth-z,4126,early,0,0,0,0.15340237,5877,5877,no_gain
depth-z,4049,early,0,0,0,-0.15340237,5877,5877,no_gain
depth-z,4351,early,0,0,0,0.15738684714285717,5877,5877,no_gain
depth-z,4272,early,0,0,0,-0.15738684714285714,5877,5877,no_gain
depth-z,4688,early,0,0,0,0.16137132428571427,5877,5877,no_gain
depth-z,4607,early,0,0,0,-0.1613713242857143,5877,5877,no_gain
depth-z,5025,early,0,0,0,0.16535580142857143,5877,5877,no_gain
depth-z,4942,early,0,0,0,-0.16535580142857143,5877,5877,no_gain
depth-z,5474,early,0,0,0,0.16934027857142858,5877,5877,no_gain
depth-z,5389,early,0,0,0,-0.16934027857142858,5877,5877,no_gain
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: -z early 932.66 cm² (64.215%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.


## seat-v1/A6 deficit fills; 11 unchanged existing pieces + 3 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) only, slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 3/6 patches, 3 hulls; skipped 52 without a hit and 0 with d>80 mm. Before {'missing': 52, 'short_cells': 660, 'max_short_mm': 66.1459, 'phantom_cells': 0, 'max_phantom_mm': 0.1024}; after {'missing': 52, 'short_cells': 12, 'max_short_mm': 60.7, 'phantom_cells': 0, 'max_phantom_mm': 0.4278}.

- #1 at [22, 4]: 54 cells, 25.601 cm³ deficit, accepted, 1 hulls.
- #2 at [22, 76]: 55 cells, 36.731 cm³ deficit, accepted, 1 hulls.
- #3 at [36, 7]: 8 cells, 0.832 cm³ deficit, no 3x3, 0 hulls.
- #4 at [39, 85]: 1 cells, 0.271 cm³ deficit, no 3x3, 0 hulls.
- #5 at [40, 3]: 538 cells, 221.291 cm³ deficit, accepted, 1 hulls.
- #6 at [78, 41]: 4 cells, 0.404 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: residual, 0 residual horizontal events. Final proxy: 14 convex pieces. No motion or articulation claimed.
