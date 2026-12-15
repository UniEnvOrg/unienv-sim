# ABO B07QTD914N: amazon brand - movian arendsee - juego de 2 taburetes de bar, blanco

Initially keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

52 bounded convex pieces. Connected components subdivided by 25 axis-aligned cuts chosen to reduce excess hull volume; then 4 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

Original listing sold as a pack of 2. The scan depicts one intact item. No components were extracted; no pack weight is used.

## Guided split log

Bounded convex hulls: 48 → 52 (budget 64). Lost through-rays and signed premature hits: 12 → 6. Baseline covered scan area 1.6404368 of 1.6446419 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
depth-z,1634,early,22,22,0,0.0039796056198347085,8025,8025,no_gain
depth-z,1633,early,22,22,0,0.0,8025,8025,no_gain
depth-z,1756,early,22,22,0,0.007959211239669417,8025,8025,no_gain
depth-z,1753,early,22,22,0,-0.0039796056198347085,8025,8025,no_gain
depth-z,1757,early,22,22,0,0.011938816859504126,8025,8025,no_gain
depth-z,1752,early,22,22,0,-0.007959211239669417,8025,8025,no_gain
depth-z,1758,early,22,22,0,0.015918422479338862,8025,8025,no_gain
depth-z,1751,early,22,22,0,-0.011938816859504126,8025,8025,no_gain
depth-z,1759,early,22,22,0,0.019898028099173543,8025,8025,no_gain
depth-z,1750,early,22,22,0,-0.015918422479338834,8025,8025,no_gain
depth-z,1760,early,22,22,0,0.02387763371900828,8025,8025,no_gain
depth-z,1749,early,22,22,0,-0.019898028099173543,8025,8025,no_gain
depth-z,1761,early,22,22,0,0.02785723933884296,8025,8025,no_gain
depth-z,1748,early,22,22,0,-0.02387763371900825,8025,8025,no_gain
depth-z,1762,early,22,22,0,0.031836844958677696,8025,8025,no_gain
depth-z,1747,early,22,22,0,-0.02785723933884296,8025,8025,no_gain
depth-z,1763,early,22,22,0,0.03581645057851238,8025,8025,no_gain
depth-z,1746,early,22,22,0,-0.03183684495867767,8025,8025,no_gain
depth-z,1764,early,22,22,0,0.03979605619834711,8025,8025,no_gain
depth-z,1745,early,22,22,0,-0.03581645057851238,8025,8025,no_gain
depth-z,1886,early,22,22,0,0.04377566181818185,8025,8025,no_gain
depth-z,1865,early,22,22,0,-0.03979605619834711,8025,8025,no_gain
depth-z,1887,early,22,22,0,0.04775526743801653,8025,8025,no_gain
depth-z,1864,early,22,22,0,-0.04377566181818182,8025,8025,no_gain
depth-z,1888,early,22,22,0,0.051734873057851266,8025,8025,no_gain
depth-z,1863,early,22,22,0,-0.04775526743801653,8025,8025,no_gain
depth-z,1889,early,22,22,0,0.05571447867768595,8025,8025,no_gain
depth-z,1862,early,22,22,0,-0.05173487305785124,8025,8025,no_gain
depth-z,2011,early,22,22,0,0.05969408429752068,8025,8025,no_gain
depth-z,1982,early,22,22,0,-0.05571447867768595,8025,8025,no_gain
depth-z,2012,early,22,22,0,0.06367368991735536,8025,8025,no_gain
depth-z,1981,early,22,22,0,-0.059694084297520655,8025,8025,no_gain
depth-z,2013,early,22,22,0,0.0676532955371901,8025,8025,no_gain
depth-z,1980,early,22,22,0,-0.06367368991735536,8025,8025,no_gain
depth-z,2135,early,22,22,0,0.07163290115702478,8025,8025,no_gain
depth-z,2100,early,22,22,0,-0.06765329553719007,8025,8025,no_gain
depth-z,2136,early,22,22,0,0.07561250677685952,8025,8025,no_gain
depth-z,2099,early,22,22,0,-0.07163290115702478,8025,8025,no_gain
depth-z,2137,early,22,22,0,0.0795921123966942,8025,8025,no_gain
depth-z,2098,early,22,22,0,-0.07561250677685949,8025,8025,no_gain
depth-z,2259,early,22,22,0,0.08357171801652893,8025,8025,no_gain
depth-z,2218,early,22,22,0,-0.0795921123966942,8025,8025,no_gain
depth-z,2260,early,22,22,0,0.08755132363636361,8025,8025,no_gain
depth-z,2217,early,22,22,0,-0.0835717180165289,8025,8025,no_gain
depth-z,2382,early,22,22,0,0.09153092925619835,8025,8025,no_gain
depth-z,2337,early,22,22,0,-0.08755132363636361,8025,8025,no_gain
depth-z,2383,early,22,22,0,0.09551053487603309,8025,8025,no_gain
depth-z,2336,early,22,22,0,-0.09153092925619835,8025,8025,no_gain
depth-z,2505,early,22,22,0,0.09949014049586777,8025,8025,no_gain
depth-z,2456,early,22,22,0,-0.09551053487603306,8025,8025,no_gain
depth-z,2506,early,22,22,0,0.1034697461157025,8025,8025,no_gain
depth-z,2455,early,22,22,0,-0.09949014049586777,8025,8025,no_gain
depth-z,2628,early,22,22,0,0.10744935173553719,8025,8025,no_gain
depth-z,2575,early,22,22,0,-0.10346974611570248,8025,8025,no_gain
depth-z,2629,early,22,22,0,0.11142895735537192,8025,8025,no_gain
depth-z,2574,early,22,22,0,-0.10744935173553719,8025,8025,no_gain
depth-z,2751,early,22,22,0,0.1154085629752066,8025,8025,no_gain
depth-z,2694,early,22,22,0,-0.1114289573553719,8025,8025,no_gain
depth-z,2873,early,22,22,0,0.11938816859504134,8025,8025,no_gain
depth-z,2814,early,22,22,0,-0.1154085629752066,8025,8025,no_gain
depth-z,4568,early,22,22,0,0.12336777421487602,8025,8025,no_gain
depth-z,2813,early,22,22,0,-0.11938816859504131,8025,8025,no_gain
depth-z,4448,early,22,22,0,0.12734737983471076,8025,8025,no_gain
depth-z,4506,early,22,22,0,-0.12336777421487602,8025,8025,no_gain
depth-z,4328,early,22,22,0,0.13132698545454544,8025,8025,no_gain
depth-z,4384,early,22,22,0,-0.12734737983471073,8025,8025,no_gain
depth-z,4208,early,22,22,0,0.13530659107438017,8025,8025,no_gain
depth-z,4262,early,22,22,0,-0.13132698545454546,8025,8025,no_gain
depth-z,3967,early,22,22,0,0.13928619669421485,8025,8025,no_gain
depth-z,4140,early,22,22,0,-0.13530659107438014,8025,8025,no_gain
depth-z,3847,early,22,22,0,0.1432658023140496,8025,8025,no_gain
depth-z,3897,early,22,22,0,-0.13928619669421488,8025,8025,no_gain
depth-z,3727,early,22,22,0,0.14724540793388433,8025,8025,no_gain
depth-z,3775,early,22,22,0,-0.14326580231404956,8025,8025,no_gain
depth-z,3607,early,22,22,0,0.151225013553719,8025,8025,no_gain
depth-z,3653,early,22,22,0,-0.1472454079338843,8025,8025,no_gain
depth-z,3850,early,22,22,0,0.15520461917355374,8025,8025,no_gain
depth-z,3773,early,22,22,0,-0.15122501355371898,8025,8025,no_gain
depth-z,3972,early,22,22,0,0.15918422479338842,8025,8025,no_gain
depth-z,3893,early,22,22,0,-0.15520461917355372,8025,8025,no_gain
depth-z,4094,early,22,22,0,0.16316383041322316,8025,8025,no_gain
depth-z,4013,early,22,22,0,-0.15918422479338842,8025,8025,no_gain
depth-z,4216,early,22,22,0,0.16714343603305784,8025,8025,no_gain
depth-z,4133,early,22,22,0,-0.16316383041322313,8025,8025,no_gain
depth-z,4338,early,22,22,0,0.17112304165289258,8025,8025,no_gain
depth-z,4374,early,22,22,0,-0.16714343603305784,8025,8025,no_gain
depth-z,4581,early,22,22,0,0.17510264727272726,8025,8025,no_gain
depth-z,4494,early,22,22,0,-0.17112304165289255,8025,8025,no_gain
depth-z,4703,early,22,22,0,0.179082252892562,8025,8025,no_gain
depth-z,4735,early,22,22,0,-0.17510264727272729,8025,8025,no_gain
depth-z,4946,early,22,22,0,0.18306185851239667,8025,8025,no_gain
depth-z,4855,early,22,22,0,-0.17908225289256197,8025,8025,no_gain
depth-z,5189,early,22,22,0,0.1870414641322314,8025,8025,no_gain
depth-z,5217,early,22,22,0,-0.18306185851239667,8025,8025,no_gain
depth-z,5432,early,22,22,0,0.1910210697520661,8025,8025,no_gain
depth-z,5458,early,22,22,0,-0.18704146413223138,8025,8025,no_gain
depth-z,5675,early,22,22,0,0.19500067537190083,8025,8025,no_gain
depth-z,5699,early,22,22,0,-0.19102106975206612,8025,8025,no_gain
depth-z,6039,early,22,22,0,0.19898028099173556,8025,8025,no_gain
depth-z,6061,early,22,22,0,-0.1950006753719008,8025,8025,no_gain
depth-z,6524,early,22,22,0,0.20295988661157024,8025,8025,no_gain
depth-z,6423,early,22,22,0,-0.19898028099173554,8025,8025,no_gain
depth-z,7130,early,22,22,0,0.20693949223140498,8025,8025,no_gain
depth-z,7027,early,22,22,0,-0.20295988661157024,8025,8025,no_gain
depth-z,3056,early,21,21,1,-0.17304811913043477,8025,8024,keep
depth-z,3114,early,20,20,1,-0.17304811913043477,8024,8023,keep
depth-z,12376,early,19,19,1,0.13326694231884056,8023,8021,keep
depth-z,12428,early,18,18,1,0.13326694231884056,8021,8019,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: -z early 1268.57 cm² (57.334%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.

The object wrapper applies a 90 degree rotation around Z to face +X.

This object has a fixed pose. The contact geometry is an approximation; no free-standing stability is assumed.
