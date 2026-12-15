# ABO B07QSBZLW4: marque amazon - movian arendsee - lot de 2 tabourets de bar, gris clair/ pieds en hévéa finition chêne huilé

Initially keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

53 bounded convex pieces. Connected components subdivided by 11 axis-aligned cuts chosen to reduce excess hull volume; then 5 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

Original listing sold as a pack of 2. The scan depicts one intact item. No components were extracted; no pack weight is used.

## Guided split log

Bounded convex hulls: 48 → 53 (budget 64). Lost through-rays and signed premature hits: 16 → 12. Baseline covered scan area 1.6491920 of 1.6491920 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
depth-z,1512,early,15,15,0,0.0,9085,9085,no_gain
depth-z,1511,early,15,15,0,-0.003999539999999996,9085,9085,no_gain
depth-z,1513,early,15,15,0,0.003999540000000024,9085,9085,no_gain
depth-z,1510,early,15,15,0,-0.007999079999999992,9085,9085,no_gain
depth-z,1514,early,15,15,0,0.007999079999999992,9085,9085,no_gain
depth-z,1509,early,15,15,0,-0.011998620000000015,9085,9085,no_gain
depth-z,1515,early,15,15,0,0.011998620000000015,9085,9085,no_gain
depth-z,1508,early,15,15,0,-0.015998159999999984,9085,9085,no_gain
depth-z,1516,early,15,15,0,0.015998159999999984,9085,9085,no_gain
depth-z,1507,early,15,15,0,-0.019997700000000007,9085,9085,no_gain
depth-z,1517,early,15,15,0,0.019997700000000007,9085,9085,no_gain
depth-z,1506,early,15,15,0,-0.023997240000000003,9085,9085,no_gain
depth-z,1518,early,15,15,0,0.023997239999999975,9085,9085,no_gain
depth-z,1505,early,15,15,0,-0.02799678,9085,9085,no_gain
depth-z,1519,early,15,15,0,0.02799678,9085,9085,no_gain
depth-z,1504,early,15,15,0,-0.031996319999999995,9085,9085,no_gain
depth-z,1520,early,15,15,0,0.03199632000000002,9085,9085,no_gain
depth-z,1503,early,15,15,0,-0.03599585999999999,9085,9085,no_gain
depth-z,1521,early,15,15,0,0.03599585999999999,9085,9085,no_gain
depth-z,1502,early,15,15,0,-0.039995399999999987,9085,9085,no_gain
depth-z,1522,early,15,15,0,0.039995400000000014,9085,9085,no_gain
depth-z,1622,early,15,15,0,-0.04399494000000001,9085,9085,no_gain
depth-z,1644,early,15,15,0,0.04399494000000004,9085,9085,no_gain
depth-z,1621,early,15,15,0,-0.047994480000000006,9085,9085,no_gain
depth-z,1645,early,15,15,0,0.047994480000000006,9085,9085,no_gain
depth-z,1620,early,15,15,0,-0.051994019999999974,9085,9085,no_gain
depth-z,1646,early,15,15,0,0.051994019999999974,9085,9085,no_gain
depth-z,1619,early,15,15,0,-0.05599356,9085,9085,no_gain
depth-z,1647,early,15,15,0,0.05599356,9085,9085,no_gain
depth-z,1739,early,15,15,0,-0.059993099999999994,9085,9085,no_gain
depth-z,1769,early,15,15,0,0.059993099999999966,9085,9085,no_gain
depth-z,1738,early,15,15,0,-0.06399264000000002,9085,9085,no_gain
depth-z,1770,early,15,15,0,0.06399263999999999,9085,9085,no_gain
depth-z,1737,early,15,15,0,-0.06799218000000001,9085,9085,no_gain
depth-z,1771,early,15,15,0,0.06799218000000001,9085,9085,no_gain
depth-z,1736,early,15,15,0,-0.07199171999999998,9085,9085,no_gain
depth-z,1893,early,15,15,0,0.07199171999999998,9085,9085,no_gain
depth-z,1856,early,15,15,0,-0.07599126,9085,9085,no_gain
depth-z,1894,early,15,15,0,0.07599126,9085,9085,no_gain
depth-z,1855,early,15,15,0,-0.0799908,9085,9085,no_gain
depth-z,1895,early,15,15,0,0.07999080000000003,9085,9085,no_gain
depth-z,1975,early,15,15,0,-0.08399034,9085,9085,no_gain
depth-z,2017,early,15,15,0,0.08399034,9085,9085,no_gain
depth-z,1974,early,15,15,0,-0.08798987999999999,9085,9085,no_gain
depth-z,2018,early,15,15,0,0.08798987999999996,9085,9085,no_gain
depth-z,1973,early,15,15,0,-0.09198941999999999,9085,9085,no_gain
depth-z,2140,early,15,15,0,0.09198941999999999,9085,9085,no_gain
depth-z,2093,early,15,15,0,-0.09598895999999998,9085,9085,no_gain
depth-z,2141,early,15,15,0,0.09598895999999996,9085,9085,no_gain
depth-z,2092,early,15,15,0,-0.09998850000000001,9085,9085,no_gain
depth-z,2142,early,15,15,0,0.09998849999999998,9085,9085,no_gain
depth-z,2212,early,15,15,0,-0.10398804,9085,9085,no_gain
depth-z,2264,early,15,15,0,0.10398804,9085,9085,no_gain
depth-z,2211,early,15,15,0,-0.10798757999999997,9085,9085,no_gain
depth-z,2265,early,15,15,0,0.10798757999999997,9085,9085,no_gain
depth-z,2331,early,15,15,0,-0.11198712,9085,9085,no_gain
depth-z,2387,early,15,15,0,0.11198712,9085,9085,no_gain
depth-z,2330,early,15,15,0,-0.11598665999999999,9085,9085,no_gain
depth-z,2509,early,15,15,0,0.11598666000000002,9085,9085,no_gain
depth-z,2450,early,15,15,0,-0.11998619999999999,9085,9085,no_gain
depth-z,2510,early,15,15,0,0.11998620000000004,9085,9085,no_gain
depth-z,2570,early,15,15,0,-0.12398574,9085,9085,no_gain
depth-z,2632,early,15,15,0,0.12398573999999996,9085,9085,no_gain
depth-z,2569,early,15,15,0,-0.12798527999999998,9085,9085,no_gain
depth-z,2754,early,15,15,0,0.12798527999999998,9085,9085,no_gain
depth-z,2689,early,15,15,0,-0.13198482,9085,9085,no_gain
depth-z,2755,early,15,15,0,0.13198482,9085,9085,no_gain
depth-z,2809,early,15,15,0,-0.13598436,9085,9085,no_gain
depth-z,2877,early,15,15,0,0.13598435999999997,9085,9085,no_gain
depth-z,2808,early,15,15,0,-0.1399839,9085,9085,no_gain
depth-z,2999,early,15,15,0,0.1399839,9085,9085,no_gain
depth-z,4743,early,15,15,0,-0.14398344,9085,9085,no_gain
depth-z,4815,early,15,15,0,0.14398344000000002,9085,9085,no_gain
depth-z,4621,early,15,15,0,-0.14798298,9085,9085,no_gain
depth-z,4695,early,15,15,0,0.14798298,9085,9085,no_gain
depth-z,4499,early,15,15,0,-0.15198252,9085,9085,no_gain
depth-z,4575,early,15,15,0,0.15198252,9085,9085,no_gain
depth-z,4498,early,15,15,0,-0.15598205999999998,9085,9085,no_gain
depth-z,4576,early,15,15,0,0.15598206000000003,9085,9085,no_gain
depth-z,4376,early,15,15,0,-0.1599816,9085,9085,no_gain
depth-z,4456,early,15,15,0,0.1599816,9085,9085,no_gain
depth-z,4254,early,15,15,0,-0.16398114,9085,9085,no_gain
depth-z,4336,early,15,15,0,0.16398113999999997,9085,9085,no_gain
depth-z,4132,early,15,15,0,-0.16798068,9085,9085,no_gain
depth-z,4216,early,15,15,0,0.16798068,9085,9085,no_gain
depth-z,4010,early,15,15,0,-0.17198022,9085,9085,no_gain
depth-z,4096,early,15,15,0,0.17198021999999996,9085,9085,no_gain
depth-z,3888,early,15,15,0,-0.17597975999999999,9085,9085,no_gain
depth-z,4097,early,15,15,0,0.17597975999999999,9085,9085,no_gain
depth-z,4129,early,15,15,0,-0.1799793,9085,9085,no_gain
depth-z,4219,early,15,15,0,0.1799793,9085,9085,no_gain
depth-z,4249,early,15,15,0,-0.18397883999999998,9085,9085,no_gain
depth-z,4341,early,15,15,0,0.18397883999999998,9085,9085,no_gain
depth-z,4369,early,15,15,0,-0.18797838,9085,9085,no_gain
depth-z,4584,early,15,15,0,0.18797838,9085,9085,no_gain
depth-z,4610,early,15,15,0,-0.19197792,9085,9085,no_gain
depth-z,4827,early,15,15,0,0.19197792000000002,9085,9085,no_gain
depth-z,4851,early,15,15,0,-0.19597746,9085,9085,no_gain
depth-z,4949,early,15,15,0,0.19597746,9085,9085,no_gain
depth-z,5092,early,15,15,0,-0.199977,9085,9085,no_gain
depth-z,5192,early,15,15,0,0.19997699999999996,9085,9085,no_gain
depth-z,5333,early,15,15,0,-0.20397653999999998,9085,9085,no_gain
depth-z,5435,early,15,15,0,0.20397653999999998,9085,9085,no_gain
depth-z,5574,early,15,15,0,-0.20797607999999998,9085,9085,no_gain
depth-z,5799,early,15,15,0,0.20797607999999995,9085,9085,no_gain
depth-z,5936,early,15,15,0,-0.21197561999999998,9085,9085,no_gain
depth-z,6042,early,15,15,0,0.21197561999999998,9085,9085,no_gain
depth-z,6298,early,15,15,0,-0.21597516,9085,9085,no_gain
depth-z,6527,early,15,15,0,0.21597516,9085,9085,no_gain
depth-z,6781,early,15,15,0,-0.2199747,9085,9085,no_gain
depth-z,7133,early,15,15,0,0.21997470000000002,9085,9085,no_gain
depth-z,7748,early,15,15,0,-0.22397424,9085,9085,no_gain
depth-z,4255,early,13,13,0,-0.1599816,9085,9082,keep
depth-z,4335,early,15,14,0,0.1599816,9082,9079,keep
depth-z,12326,early,12,12,0,0.1799793,9079,9076,keep
depth-z,12236,early,11,11,0,-0.1799793,9076,9073,keep
depth-z,12573,early,51,47,0,0.19997699999999996,9073,9072,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: -z early 1445.38 cm² (64.908%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.

The object wrapper applies a 90 degree rotation around Z to face +X.

This object has a fixed pose. The contact geometry is an approximation; no free-standing stability is assumed.

Product line: variant of `objects/abo/b07qtd914n`. The render and geometry use this listing’s own scan.
