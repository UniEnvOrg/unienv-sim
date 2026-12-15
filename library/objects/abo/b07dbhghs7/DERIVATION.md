# ABO B07DBHGHS7: amazon brand – ravenna home wood and metal detailed swivel kitchen bar stool, height, dark espresso

Initially keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

64 bounded convex pieces. Connected components subdivided by 5 axis-aligned cuts chosen to reduce excess hull volume; then 16 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 64 (budget 64). Lost through-rays and signed premature hits: 114 → 34. Baseline covered scan area 1.0604978 of 1.0715584 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,202,span,5,5,2,0.8099601617500001,114,107,keep
fine0,202,span,7,6,2,0.8099601617500001,107,96,keep
coarse0,48,span,0,0,2,0.8043742296,96,77,keep
fine1,214,span,7,49,0,0.04340672099999999,77,74,keep
fine0,152,0,2,1,2,0.6144525365,74,67,keep
fine1,212,span,11,51,0,-0.043406721,67,65,keep
fine1,198,0,18,12,0,-0.043406721,65,61,keep
fine1,200,0,21,14,0,0.04340672099999999,61,57,keep
fine1,220,0,8,54,0,0.0,57,55,keep
fine1,220,0,13,59,0,0.0,55,51,keep
coarse0,27,span,55,45,2,0.5921088079000001,51,48,keep
fine0,152,span,54,44,2,0.6144525365,48,44,keep
coarse0,27,span,53,43,2,0.5921088079000001,44,40,keep
fine1,231,0,22,13,0,-0.130220163,40,37,keep
fine1,237,0,19,11,0,0.130220163,37,34,keep
depth-z,926,early,30,18,0,-2.7755575615628914e-17,16227,16227,no_gain
depth-z,925,early,30,18,0,-0.003982267981651383,16227,16227,no_gain
depth-z,927,early,30,18,0,0.003982267981651383,16227,16227,no_gain
depth-z,924,early,30,18,0,-0.007964535963302738,16227,16227,no_gain
depth-z,928,early,30,18,0,0.007964535963302738,16227,16227,no_gain
depth-z,923,early,30,18,0,-0.011946803944954149,16227,16227,no_gain
depth-z,929,early,30,18,0,0.011946803944954149,16227,16227,no_gain
depth-z,922,early,30,18,0,-0.015929071926605504,16227,16227,no_gain
depth-z,930,early,30,18,0,0.015929071926605504,16227,16227,no_gain
depth-z,921,early,30,18,0,-0.019911339908256886,16227,16227,no_gain
depth-z,931,early,30,18,0,0.019911339908256886,16227,16227,no_gain
depth-z,920,early,30,18,0,-0.02389360788990824,16227,16227,no_gain
depth-z,932,early,30,18,0,0.02389360788990824,16227,16227,no_gain
depth-z,919,early,30,18,0,-0.027875875871559624,16227,16227,no_gain
depth-z,933,early,30,18,0,0.027875875871559624,16227,16227,no_gain
depth-z,918,early,30,18,0,-0.03185814385321101,16227,16227,no_gain
depth-z,934,early,30,18,0,0.03185814385321101,16227,16227,no_gain
depth-z,917,early,30,18,0,-0.03584041183486236,16227,16227,no_gain
depth-z,935,early,30,18,0,0.03584041183486239,16227,16227,no_gain
depth-z,1025,early,30,18,0,-0.03982267981651377,16227,16227,no_gain
depth-z,1045,early,30,18,0,0.039822679816513745,16227,16227,no_gain
depth-z,1024,early,30,18,0,-0.04380494779816513,16227,16227,no_gain
depth-z,1046,early,30,18,0,0.043804947798165156,16227,16227,no_gain
depth-z,1023,early,30,18,0,-0.04778721577981654,16227,16227,no_gain
depth-z,1047,early,30,18,0,0.04778721577981651,16227,16227,no_gain
depth-z,1022,early,30,18,0,-0.051769483761467894,16227,16227,no_gain
depth-z,1048,early,30,18,0,0.051769483761467866,16227,16227,no_gain
depth-z,1130,early,30,18,0,-0.05575175174311925,16227,16227,no_gain
depth-z,1158,early,30,18,0,0.05575175174311928,16227,16227,no_gain
depth-z,1129,early,30,18,0,-0.05973401972477063,16227,16227,no_gain
depth-z,1159,early,30,18,0,0.05973401972477063,16227,16227,no_gain
depth-z,1128,early,30,18,0,-0.06371628770642201,16227,16227,no_gain
depth-z,1160,early,30,18,0,0.06371628770642199,16227,16227,no_gain
depth-z,1236,early,30,18,0,-0.0676985556880734,16227,16227,no_gain
depth-z,1270,early,30,18,0,0.0676985556880734,16227,16227,no_gain
depth-z,1235,early,30,18,0,-0.07168082366972475,16227,16227,no_gain
depth-z,1271,early,30,18,0,0.07168082366972475,16227,16227,no_gain
depth-z,1343,early,30,18,0,-0.07566309165137614,16227,16227,no_gain
depth-z,1381,early,30,18,0,0.07566309165137616,16227,16227,no_gain
depth-z,1342,early,30,18,0,-0.07964535963302752,16227,16227,no_gain
depth-z,1382,early,30,18,0,0.07964535963302752,16227,16227,no_gain
depth-z,1341,early,30,18,0,-0.0836276276146789,16227,16227,no_gain
depth-z,1492,early,30,18,0,0.08362762761467893,16227,16227,no_gain
depth-z,1449,early,30,18,0,-0.08760989559633028,16227,16227,no_gain
depth-z,1493,early,30,18,0,0.08760989559633023,16227,16227,no_gain
depth-z,1557,early,30,18,0,-0.09159216357798164,16227,16227,no_gain
depth-z,1603,early,30,18,0,0.09159216357798164,16227,16227,no_gain
depth-z,1556,early,30,18,0,-0.09557443155963302,16227,16227,no_gain
depth-z,1604,early,30,18,0,0.09557443155963305,16227,16227,no_gain
depth-z,1664,early,30,18,0,-0.09955669954128439,16227,16227,no_gain
depth-z,1714,early,30,18,0,0.0995566995412844,16227,16227,no_gain
depth-z,1663,early,30,18,0,-0.10353896752293577,16227,16227,no_gain
depth-z,1715,early,30,18,0,0.10353896752293576,16227,16227,no_gain
depth-z,1771,early,30,18,0,-0.10752123550458716,16227,16227,no_gain
depth-z,1825,early,30,18,0,0.10752123550458717,16227,16227,no_gain
depth-z,1879,early,30,18,0,-0.11150350348623854,16227,16227,no_gain
depth-z,1935,early,30,18,0,0.11150350348623853,16227,16227,no_gain
depth-z,1987,early,30,18,0,-0.1154857714678899,16227,16227,no_gain
depth-z,2045,early,30,18,0,0.11548577146788988,16227,16227,no_gain
depth-z,1986,early,30,18,0,-0.11946803944954128,16227,16227,no_gain
depth-z,2046,early,30,18,0,0.11946803944954129,16227,16227,no_gain
depth-z,2094,early,30,18,0,-0.12345030743119265,16227,16227,no_gain
depth-z,2156,early,30,18,0,0.12345030743119265,16227,16227,no_gain
depth-z,2202,early,30,18,0,-0.12743257541284403,16227,16227,no_gain
depth-z,2266,early,30,18,0,0.127432575412844,16227,16227,no_gain
depth-z,2310,early,30,18,0,-0.1314148433944954,16227,16227,no_gain
depth-z,2376,early,30,18,0,0.1314148433944954,16227,16227,no_gain
depth-z,2418,early,30,18,0,-0.1353971113761468,16227,16227,no_gain
depth-z,2486,early,30,18,0,0.13539711137614677,16227,16227,no_gain
depth-z,2526,early,30,18,0,-0.13937937935779815,16227,16227,no_gain
depth-z,2596,early,30,18,0,0.13937937935779818,16227,16227,no_gain
depth-z,2634,early,30,18,0,-0.14336164733944953,16227,16227,no_gain
depth-z,2815,early,30,18,0,0.14336164733944953,16227,16227,no_gain
depth-z,2851,early,30,18,0,-0.14734391532110092,16227,16227,no_gain
depth-z,2925,early,30,18,0,0.1473439153211009,16227,16227,no_gain
depth-z,2959,early,30,18,0,-0.15132618330275227,16227,16227,no_gain
depth-z,3035,early,30,18,0,0.1513261833027523,16227,16227,no_gain
depth-z,3067,early,30,18,0,-0.15530845128440368,16227,16227,no_gain
depth-z,3254,early,30,18,0,0.15530845128440365,16227,16227,no_gain
depth-z,3284,early,30,18,0,-0.15929071926605504,16227,16227,no_gain
depth-z,3364,early,30,18,0,0.159290719266055,16227,16227,no_gain
depth-z,3501,early,30,18,0,-0.16327298724770642,16227,16227,no_gain
depth-z,3583,early,30,18,0,0.16327298724770642,16227,16227,no_gain
depth-z,3718,early,30,18,0,-0.1672552552293578,16227,16227,no_gain
depth-z,3802,early,30,18,0,0.16725525522935783,16227,16227,no_gain
depth-z,3935,early,30,18,0,-0.17123752321100916,16227,16227,no_gain
depth-z,4021,early,30,18,0,0.17123752321100913,16227,16227,no_gain
depth-z,4152,early,30,18,0,-0.17521979119266054,16227,16227,no_gain
depth-z,4349,early,30,18,0,0.17521979119266054,16227,16227,no_gain
depth-z,4587,early,30,18,0,-0.17920205917431192,16227,16227,no_gain
depth-z,4677,early,30,18,0,0.17920205917431195,16227,16227,no_gain
depth-z,5022,early,30,18,0,-0.18318432715596328,16227,16227,no_gain
depth-z,5114,early,30,18,0,0.18318432715596325,16227,16227,no_gain
depth-z,11826,early,17,9,0,-2.7755575615628914e-17,16227,15363,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: -z early 1251.57 cm² (71.462%), +z early 340.88 cm² (19.463%), +y early 292.20 cm² (26.193%), -y early 281.71 cm² (25.253%), +x early 217.46 cm² (24.900%), -x early 188.34 cm² (21.566%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.

The object wrapper applies a 90 degree rotation around Z to face +X.

This object has a fixed pose. The contact geometry is an approximation; no free-standing stability is assumed.

Product line: variant of `objects/abo/b07dbcfm4r`. The render and geometry use this listing’s own scan.
