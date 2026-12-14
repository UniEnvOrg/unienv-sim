# ABO B07MCBL19Z: bed

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

64 bounded convex pieces. Connected components subdivided by 24 axis-aligned cuts chosen to reduce excess hull volume; then 16 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 64 (budget 64). Lost through-rays and signed premature hits: 4 → 4. Baseline covered scan area 33.7149000 of 33.7172303 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
depth-z,18298,early,14,14,1,-0.7812224447008547,24449,18732,keep
depth-z,110849,early,9,9,1,-0.013986079572649746,18746,18410,keep
depth-z,104654,early,6,6,1,-0.0619383523931627,18336,18187,keep
depth-z,9774,early,16,48,0,-0.2777000416041664,18192,18191,keep
depth-z,207535,early,15,13,0,-0.2734603463124997,18191,18190,keep
depth-z,207246,early,1,1,0,0.5363214543958335,18190,18183,keep
depth-z,144929,early,12,51,1,0.26973153461538435,18183,18081,keep
depth-z,75809,early,11,50,1,-0.3056957392307693,18081,18023,keep
depth-z,9950,early,28,20,0,0.4684863297291666,18022,18022,no_gain
depth-z,9951,early,28,20,0,0.4727260250208336,18022,18022,no_gain
depth-z,9949,early,28,20,0,0.4642466344375,18022,18022,no_gain
depth-z,9952,early,28,20,0,0.4769657203125002,18022,18022,no_gain
depth-z,9948,early,28,20,0,0.46000693914583346,18022,18015,keep
depth-z,72015,early,7,52,1,-0.3336678983760685,18015,18015,no_gain
depth-z,72495,early,7,52,1,-0.32967187564102574,18015,18015,no_gain
depth-z,71535,early,7,52,1,-0.3376639211111112,18015,18015,no_gain
depth-z,72975,early,7,52,1,-0.3256758529059831,18015,18015,no_gain
depth-z,71055,early,7,52,1,-0.34165994384615395,18015,18015,no_gain
depth-z,73455,early,7,52,1,-0.3216798301709404,18015,18015,no_gain
depth-z,70575,early,7,52,1,-0.3456559665811967,18015,18015,no_gain
depth-z,73935,early,7,52,1,-0.31768380743589764,18015,18015,no_gain
depth-z,70095,early,7,52,1,-0.3496519893162394,18015,18015,no_gain
depth-z,74415,early,7,52,1,-0.3136877847008548,18015,18014,keep
depth-z,9351,early,22,55,0,-0.03603740997916638,18014,17994,keep
depth-z,9716,early,21,54,0,-0.523602368520833,17994,17994,no_gain
depth-z,9715,early,21,54,0,-0.5278420638124997,17994,17994,no_gain
depth-z,9717,early,21,54,0,-0.5193626732291663,17994,17994,no_gain
depth-z,9714,early,21,54,0,-0.5320817591041663,17994,17994,no_gain
depth-z,9718,early,21,54,0,-0.5151229779374996,17994,17994,no_gain
depth-z,9713,early,21,54,0,-0.536321454395833,17994,17994,no_gain
depth-z,9719,early,21,54,0,-0.510883282645833,17994,17994,no_gain
depth-z,9712,early,21,54,0,-0.5405611496874996,17994,17994,no_gain
depth-z,9720,early,21,54,0,-0.5066435873541664,17994,17994,no_gain
depth-z,9711,early,21,54,0,-0.5448008449791664,17994,17994,no_gain
depth-z,9721,early,21,54,0,-0.5024038920624997,17994,17994,no_gain
depth-z,9710,early,21,54,0,-0.5490405402708329,17994,17994,no_gain
depth-z,9722,early,21,54,0,-0.498164196770833,17994,17994,no_gain
depth-z,9709,early,21,54,0,-0.5532802355624996,17994,17994,no_gain
depth-z,9723,early,21,54,0,-0.49392450147916633,17994,17994,no_gain
depth-z,9708,early,21,54,0,-0.5575199308541663,17994,17994,no_gain
depth-z,9724,early,21,54,0,-0.48968480618749965,17994,17994,no_gain
depth-z,9707,early,21,54,0,-0.561759626145833,17994,17994,no_gain
depth-z,9725,early,21,54,0,-0.485445110895833,17994,17994,no_gain
depth-z,9706,early,21,54,0,-0.5659993214374996,17994,17994,no_gain
depth-z,9726,early,21,54,0,-0.4812054156041663,17994,17994,no_gain
depth-z,9705,early,21,54,0,-0.5702390167291663,17994,17994,no_gain
depth-z,9727,early,21,54,0,-0.4769657203124996,17994,17994,no_gain
depth-z,9704,early,21,54,0,-0.574478712020833,17994,17994,no_gain
depth-z,9728,early,21,54,0,-0.47272602502083305,17994,17994,no_gain
depth-z,9703,early,21,54,0,-0.5787184073124996,17994,17994,no_gain
depth-z,9729,early,21,54,0,-0.46848632972916626,17994,17994,no_gain
depth-z,9702,early,21,54,0,-0.5829581026041663,17994,17994,no_gain
depth-z,9730,early,21,54,0,-0.4642466344374997,17994,17994,no_gain
depth-z,9701,early,21,54,0,-0.5871977978958329,17994,17994,no_gain
depth-z,9731,early,21,54,0,-0.460006939145833,17994,17994,no_gain
depth-z,9700,early,21,54,0,-0.5914374931874997,17994,17994,no_gain
depth-z,9732,early,21,54,0,-0.45576724385416634,17994,17994,no_gain
depth-z,9699,early,21,54,0,-0.5956771884791663,17994,17994,no_gain
depth-z,9733,early,21,54,0,-0.45152754856249966,17994,17994,no_gain
depth-z,9698,early,21,54,0,-0.599916883770833,17994,17994,no_gain
depth-z,9734,early,21,54,0,-0.447287853270833,17994,17994,no_gain
depth-z,9697,early,21,54,0,-0.6041565790624996,17994,17994,no_gain
depth-z,9735,early,21,54,0,-0.4430481579791664,17994,17994,no_gain
depth-z,9696,early,21,54,0,-0.6083962743541662,17994,17993,keep
depth-z,138255,early,9,53,1,0.21778323905982888,17993,17933,keep
depth-z,202046,early,0,0,1,0.7452582400854697,17933,17856,keep
depth-z,207591,early,22,57,0,-0.03603740997916638,17856,17721,keep
depth-z,207478,early,21,56,0,-0.5151229779374996,17721,17721,no_gain
depth-z,207479,early,21,56,0,-0.510883282645833,17721,17721,no_gain
depth-z,207477,early,21,56,0,-0.5193626732291663,17721,17721,no_gain
depth-z,207480,early,21,56,0,-0.5066435873541664,17721,17721,no_gain
depth-z,207476,early,21,56,0,-0.523602368520833,17721,17721,no_gain
depth-z,207481,early,21,56,0,-0.5024038920624997,17721,17721,no_gain
depth-z,207475,early,21,56,0,-0.5278420638124997,17721,17721,no_gain
depth-z,207482,early,21,56,0,-0.498164196770833,17721,17721,no_gain
depth-z,207474,early,21,56,0,-0.5320817591041663,17721,17721,no_gain
depth-z,207483,early,21,56,0,-0.49392450147916633,17721,17721,no_gain
depth-z,207473,early,21,56,0,-0.536321454395833,17721,17721,no_gain
depth-z,207484,early,21,56,0,-0.48968480618749965,17721,17721,no_gain
depth-z,207472,early,21,56,0,-0.5405611496874996,17721,17721,no_gain
depth-z,207485,early,21,56,0,-0.485445110895833,17721,17721,no_gain
depth-z,207471,early,21,56,0,-0.5448008449791664,17721,17721,no_gain
depth-z,207486,early,21,56,0,-0.4812054156041663,17721,17721,no_gain
depth-z,207470,early,21,56,0,-0.5490405402708329,17721,17721,no_gain
depth-z,207487,early,21,56,0,-0.4769657203124996,17721,17721,no_gain
depth-z,207469,early,21,56,0,-0.5532802355624996,17721,17721,no_gain
depth-z,207488,early,21,56,0,-0.47272602502083305,17721,17721,no_gain
depth-z,207468,early,21,56,0,-0.5575199308541663,17721,17721,no_gain
depth-z,207489,early,21,56,0,-0.46848632972916626,17721,17721,no_gain
depth-z,207467,early,21,56,0,-0.561759626145833,17721,17721,no_gain
depth-z,207490,early,21,56,0,-0.4642466344374997,17721,17721,no_gain
depth-z,207466,early,21,56,0,-0.5659993214374996,17721,17721,no_gain
depth-z,207491,early,21,56,0,-0.460006939145833,17721,17721,no_gain
depth-z,207465,early,21,56,0,-0.5702390167291663,17721,17721,no_gain
depth-z,207492,early,21,56,0,-0.45576724385416634,17721,17721,no_gain
depth-z,207464,early,21,56,0,-0.574478712020833,17721,17721,no_gain
depth-z,207493,early,21,56,0,-0.45152754856249966,17721,17721,no_gain
depth-z,207463,early,21,56,0,-0.5787184073124996,17721,17721,no_gain
depth-z,207494,early,21,56,0,-0.447287853270833,17721,17721,no_gain
depth-z,207462,early,21,56,0,-0.5829581026041663,17721,17721,no_gain
depth-z,207495,early,21,56,0,-0.4430481579791664,17721,17721,no_gain
depth-z,207461,early,21,56,0,-0.5871977978958329,17721,17721,no_gain
depth-z,207496,early,21,56,0,-0.4388084626874996,17721,17721,no_gain
depth-z,207460,early,21,56,0,-0.5914374931874997,17721,17721,no_gain
depth-z,207497,early,21,56,0,-0.43456876739583306,17721,17721,no_gain
depth-z,207459,early,21,56,0,-0.5956771884791663,17721,17721,no_gain
depth-z,207498,early,21,56,0,-0.4303290721041664,17721,17721,no_gain
depth-z,207458,early,21,56,0,-0.599916883770833,17721,17721,no_gain
depth-z,207499,early,21,56,0,-0.4260893768124996,17721,17721,no_gain
depth-z,207457,early,21,56,0,-0.6041565790624996,17721,17721,no_gain
depth-z,207500,early,21,56,0,-0.421849681520833,17721,17721,no_gain
depth-z,207456,early,21,56,0,-0.6083962743541662,17721,17721,no_gain
depth-z,207501,early,21,56,0,-0.41760998622916634,17721,17721,no_gain
depth-z,207455,early,21,56,0,-0.612635969645833,17721,17721,no_gain
depth-z,207502,early,21,56,0,-0.4133702909374998,17721,17721,no_gain
depth-z,207454,early,21,56,0,-0.6168756649374996,17721,17721,no_gain
depth-z,207503,early,21,56,0,-0.409130595645833,17721,17721,no_gain
depth-z,207453,early,21,56,0,-0.6211153602291664,17721,17720,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: -z early 3500.03 cm² (10.559%), -z early 641.42 cm² (1.935%), +z late 537.57 cm² (1.622%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.


## Native scan

Listing and native scan geometry. Listing describes headboard; scan is a complete bed. Decomposition diagnostics only, before any seat fills: budget, 4 residual horizontal events. Final proxy: 64 convex pieces. No motion or articulation claimed.
