# ABO B07THCJGT8: an amazon brand: movian arendsee, set of 2 bar stools

Initially keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

50 bounded convex pieces. Connected components subdivided by 8 axis-aligned cuts chosen to reduce excess hull volume; then 2 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

Original listing sold as a pack of 2. The scan depicts one intact item. No components were extracted; no pack weight is used.

## Guided split log

Bounded convex hulls: 48 → 50 (budget 64). Lost through-rays and signed premature hits: 4 → 3. Baseline covered scan area 1.6203574 of 1.6221500 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
depth-z,7694,early,11,11,1,-0.021920288260869558,8300,8300,no_gain
depth-z,7572,early,11,11,1,-0.02590579521739128,8300,8300,no_gain
depth-z,7816,early,11,11,1,-0.017934781304347835,8300,8300,no_gain
depth-z,7450,early,11,11,1,-0.02989130217391303,8300,8300,no_gain
depth-z,7938,early,11,11,1,-0.013949274347826113,8300,8300,no_gain
depth-z,7328,early,11,11,1,-0.03387680913043478,8300,8300,no_gain
depth-z,8060,early,11,11,1,-0.009963767391304335,8300,8300,no_gain
depth-z,7206,early,11,11,1,-0.03786231608695653,8300,8300,no_gain
depth-z,8182,early,11,11,1,-0.005978260434782612,8300,8300,no_gain
depth-z,7084,early,11,11,1,-0.04184782304347828,8300,8300,no_gain
depth-z,8304,early,11,11,1,-0.001992753478260889,8300,8300,no_gain
depth-z,6962,early,11,11,1,-0.045833330000000005,8300,8300,no_gain
depth-z,8426,early,11,11,1,0.001992753478260889,8300,8300,no_gain
depth-z,6840,early,11,11,1,-0.04981883695652173,8300,8300,no_gain
depth-z,8548,early,11,11,1,0.005978260434782612,8300,8300,no_gain
depth-z,6718,early,11,11,1,-0.05380434391304348,8300,8300,no_gain
depth-z,8670,early,11,11,1,0.009963767391304335,8300,8300,no_gain
depth-z,6596,early,11,11,1,-0.0577898508695652,8300,8300,no_gain
depth-z,8793,early,11,11,1,0.013949274347826057,8300,8300,no_gain
depth-z,6475,early,11,11,1,-0.06177535782608695,8300,8300,no_gain
depth-z,8915,early,11,11,1,0.017934781304347835,8300,8300,no_gain
depth-z,6353,early,11,11,1,-0.0657608647826087,8300,8300,no_gain
depth-z,9037,early,11,11,1,0.021920288260869558,8300,8300,no_gain
depth-z,6231,early,11,11,1,-0.06974637173913042,8300,8300,no_gain
depth-z,9159,early,11,11,1,0.02590579521739128,8300,8300,no_gain
depth-z,6109,early,11,11,1,-0.07373187869565218,8300,8300,no_gain
depth-z,9281,early,11,11,1,0.02989130217391306,8300,8300,no_gain
depth-z,5988,early,11,11,1,-0.0777173856521739,8300,8300,no_gain
depth-z,9404,early,11,11,1,0.03387680913043478,8300,8300,no_gain
depth-z,5866,early,11,11,1,-0.08170289260869565,8300,8300,no_gain
depth-z,9526,early,11,11,1,0.037862316086956505,8300,8300,no_gain
depth-z,5744,early,11,11,1,-0.08568839956521737,8300,8300,no_gain
depth-z,9648,early,11,11,1,0.04184782304347823,8300,8300,no_gain
depth-z,5622,early,11,11,1,-0.08967390652173912,8300,8300,no_gain
depth-z,9770,early,11,11,1,0.045833330000000005,8300,8300,no_gain
depth-z,5501,early,11,11,1,-0.09365941347826087,8300,8300,no_gain
depth-z,9893,early,11,11,1,0.04981883695652173,8300,8300,no_gain
depth-z,5379,early,11,11,1,-0.09764492043478262,8300,8300,no_gain
depth-z,10015,early,11,11,1,0.053804343913043506,8300,8300,no_gain
depth-z,5258,early,11,11,1,-0.10163042739130435,8300,8300,no_gain
depth-z,10138,early,11,11,1,0.05778985086956523,8300,8300,no_gain
depth-z,5136,early,11,11,1,-0.10561593434782607,8300,8300,no_gain
depth-z,10260,early,11,11,1,0.06177535782608695,8300,8300,no_gain
depth-z,5014,early,11,11,1,-0.10960144130434782,8300,8300,no_gain
depth-z,10382,early,11,11,1,0.06576086478260867,8300,8300,no_gain
depth-z,4893,early,11,11,1,-0.11358694826086954,8300,8300,no_gain
depth-z,10505,early,11,11,1,0.0697463717391304,8300,8300,no_gain
depth-z,4771,early,11,11,1,-0.11757245521739129,8300,8300,no_gain
depth-z,10627,early,11,11,1,0.07373187869565218,8300,8300,no_gain
depth-z,4650,early,11,11,1,-0.12155796217391304,8300,8300,no_gain
depth-z,10750,early,11,11,1,0.0777173856521739,8300,8300,no_gain
depth-z,4528,early,11,11,1,-0.1255434691304348,8300,8300,no_gain
depth-z,10873,early,11,11,1,0.08170289260869568,8300,8300,no_gain
depth-z,4407,early,11,11,1,-0.12952897608695652,8300,8300,no_gain
depth-z,10995,early,11,11,1,0.0856883995652174,8300,8300,no_gain
depth-z,4286,early,11,11,1,-0.13351448304347824,8300,8300,no_gain
depth-z,11118,early,11,11,1,0.08967390652173912,8300,8300,no_gain
depth-z,4164,early,11,11,1,-0.13749999,8300,8300,no_gain
depth-z,11240,early,11,11,1,0.09365941347826084,8300,8300,no_gain
depth-z,4043,early,11,11,1,-0.1414854969565217,8300,8300,no_gain
depth-z,11363,early,11,11,1,0.09764492043478257,8300,8300,no_gain
depth-z,3922,early,11,11,1,-0.14547100391304346,8300,8300,no_gain
depth-z,11486,early,11,11,1,0.10163042739130435,8300,8300,no_gain
depth-z,3800,early,11,11,1,-0.1494565108695652,8300,8300,no_gain
depth-z,11608,early,11,11,1,0.10561593434782607,8300,8300,no_gain
depth-z,3679,early,11,11,1,-0.15344201782608696,8300,8300,no_gain
depth-z,11731,early,11,11,1,0.10960144130434785,8300,8300,no_gain
depth-z,3570,early,11,11,1,-0.15742752478260869,8300,8300,no_gain
depth-z,11866,early,11,11,1,0.11358694826086957,8300,8300,no_gain
depth-z,3447,early,11,11,1,-0.1614130317391304,8300,8300,no_gain
depth-z,11987,early,11,11,1,0.11757245521739129,8300,8300,no_gain
depth-z,3324,early,11,11,1,-0.16539853869565216,8300,8300,no_gain
depth-z,12108,early,11,11,1,0.12155796217391307,8300,8300,no_gain
depth-z,3201,early,11,11,1,-0.1693840456521739,8300,8300,no_gain
depth-z,12229,early,11,11,1,0.12554346913043474,8300,8300,no_gain
depth-z,3078,early,11,11,1,-0.17336955260869563,8300,8300,no_gain
depth-z,12350,early,11,11,1,0.12952897608695652,8300,8300,no_gain
depth-z,2955,early,11,11,1,-0.17735505956521738,8300,8300,no_gain
depth-z,12471,early,11,11,1,0.13351448304347824,8300,8300,no_gain
depth-z,2832,early,11,11,1,-0.18134056652173913,8300,8300,no_gain
depth-z,12592,early,11,11,1,0.13749999000000002,8300,8300,no_gain
depth-z,2711,early,11,11,1,-0.18532607347826086,8300,8300,no_gain
depth-z,12715,early,11,11,1,0.14148549695652174,8300,8300,no_gain
depth-z,2590,early,11,11,1,-0.18931158043478258,8300,8300,no_gain
depth-z,12838,early,11,11,1,0.14547100391304346,8300,8300,no_gain
depth-z,2469,early,11,11,1,-0.19329708739130436,8300,8300,no_gain
depth-z,12962,early,11,11,1,0.14945651086956524,8300,8300,no_gain
depth-z,2349,early,11,11,1,-0.19728259434782608,8300,8300,no_gain
depth-z,13085,early,11,11,1,0.1534420178260869,8300,8300,no_gain
depth-z,2228,early,11,11,1,-0.2012681013043478,8300,8300,no_gain
depth-z,13209,early,11,11,1,0.15742752478260869,8300,8300,no_gain
depth-z,2108,early,11,11,1,-0.20525360826086955,8300,8300,no_gain
depth-z,13333,early,11,11,1,0.1614130317391304,8300,8300,no_gain
depth-z,1988,early,11,11,1,-0.2092391152173913,8300,8300,no_gain
depth-z,13457,early,11,11,1,0.1653985386956522,8300,8300,no_gain
depth-z,1867,early,11,11,1,-0.21322462217391303,8300,8300,no_gain
depth-z,13581,early,11,11,1,0.1693840456521739,8300,8300,no_gain
depth-z,1748,early,11,11,1,-0.21721012913043475,8300,8300,no_gain
depth-z,13705,early,11,11,1,0.17336955260869563,8300,8300,no_gain
depth-z,1628,early,11,11,1,-0.2211956360869565,8300,8300,no_gain
depth-z,13830,early,11,11,1,0.1773550595652174,8300,8300,no_gain
depth-z,1509,early,11,11,1,-0.22518114304347825,8300,8300,no_gain
depth-z,13956,early,11,11,1,0.18134056652173908,8300,8300,no_gain
depth-z,1391,early,11,11,1,-0.22916664999999997,8300,8300,no_gain
depth-z,14083,early,11,11,1,0.18532607347826086,8300,8300,no_gain
depth-z,1276,early,11,11,1,-0.23315215695652172,8300,8300,no_gain
depth-z,3034,early,7,7,0,0.1808811400819672,8300,8298,keep
depth-z,13680,early,11,10,0,-0.17690573040983607,8298,8296,keep
depth-z,3021,early,7,48,1,-0.17735505956521738,8296,8296,no_gain
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: -z early 1314.42 cm² (57.037%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.

The object wrapper applies a 90 degree rotation around Z to face +X.

This object has a fixed pose. The contact geometry is an approximation; no free-standing stability is assumed.

Product line: variant of `objects/abo/b07qtd914n`. The render and geometry use this listing’s own scan.
