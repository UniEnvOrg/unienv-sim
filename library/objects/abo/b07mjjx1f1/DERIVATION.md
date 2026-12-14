# ABO B07MJJX1F1: bed

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

64 bounded convex pieces. Connected components subdivided by 24 axis-aligned cuts chosen to reduce excess hull volume; then 16 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 64 (budget 64). Lost through-rays and signed premature hits: 3 → 3. Baseline covered scan area 33.8351925 of 33.8375228 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
depth-z,106576,early,1,1,1,-0.047993949850746565,20542,20491,keep
depth-z,110850,early,12,11,1,-0.015997983283582373,20501,20274,keep
depth-z,9774,early,18,16,0,-0.27928764424999963,20200,20199,keep
depth-z,207534,early,17,15,0,-0.27928764424999963,20201,20058,keep
depth-z,207248,early,4,3,0,0.54791545475,20045,19754,keep
depth-z,138255,early,2,49,1,0.21597277432835793,19578,19155,keep
depth-z,72977,early,1,48,1,-0.327958657313433,19155,19153,keep
depth-z,8510,early,29,22,0,0.4711646517500001,19154,19066,keep
depth-z,76290,early,15,50,1,-0.3039616823880599,18999,18896,keep
depth-z,144450,early,17,51,1,0.26396672417910416,18889,18817,keep
depth-z,9351,early,25,53,0,-0.0362434347499998,18817,18811,keep
depth-z,9716,early,24,52,0,-0.5265957872499997,18811,18811,no_gain
depth-z,9717,early,24,52,0,-0.5223318537499997,18811,18811,no_gain
depth-z,9715,early,24,52,0,-0.5308597207499997,18811,18811,no_gain
depth-z,9718,early,24,52,0,-0.5180679202499997,18811,18811,no_gain
depth-z,9714,early,24,52,0,-0.5351236542499996,18811,18811,no_gain
depth-z,9719,early,24,52,0,-0.5138039867499997,18811,18811,no_gain
depth-z,9713,early,24,52,0,-0.5393875877499996,18811,18811,no_gain
depth-z,9720,early,24,52,0,-0.5095400532499997,18811,18811,no_gain
depth-z,9712,early,24,52,0,-0.5436515212499997,18811,18811,no_gain
depth-z,9721,early,24,52,0,-0.5052761197499996,18811,18811,no_gain
depth-z,9711,early,24,52,0,-0.5479154547499997,18811,18811,no_gain
depth-z,9722,early,24,52,0,-0.5010121862499997,18811,18811,no_gain
depth-z,9710,early,24,52,0,-0.5521793882499997,18811,18811,no_gain
depth-z,9723,early,24,52,0,-0.4967482527499997,18811,18811,no_gain
depth-z,9709,early,24,52,0,-0.5564433217499997,18811,18811,no_gain
depth-z,9724,early,24,52,0,-0.4924843192499997,18811,18811,no_gain
depth-z,9708,early,24,52,0,-0.5607072552499996,18811,18811,no_gain
depth-z,9725,early,24,52,0,-0.4882203857499996,18811,18811,no_gain
depth-z,9707,early,24,52,0,-0.5649711887499996,18811,18811,no_gain
depth-z,9726,early,24,52,0,-0.4839564522499997,18811,18811,no_gain
depth-z,9706,early,24,52,0,-0.5692351222499996,18811,18811,no_gain
depth-z,9727,early,24,52,0,-0.47969251874999963,18811,18811,no_gain
depth-z,9705,early,24,52,0,-0.5734990557499997,18811,18811,no_gain
depth-z,9728,early,24,52,0,-0.47542858524999976,18811,18811,no_gain
depth-z,9704,early,24,52,0,-0.5777629892499997,18811,18811,no_gain
depth-z,9729,early,24,52,0,-0.47116465174999966,18811,18811,no_gain
depth-z,9703,early,24,52,0,-0.5820269227499997,18811,18811,no_gain
depth-z,9730,early,24,52,0,-0.4669007182499997,18811,18811,no_gain
depth-z,9702,early,24,52,0,-0.5862908562499997,18811,18811,no_gain
depth-z,9731,early,24,52,0,-0.4626367847499997,18811,18811,no_gain
depth-z,9701,early,24,52,0,-0.5905547897499996,18811,18811,no_gain
depth-z,9732,early,24,52,0,-0.4583728512499996,18811,18811,no_gain
depth-z,9700,early,24,52,0,-0.5948187232499996,18811,18811,no_gain
depth-z,9733,early,24,52,0,-0.45410891774999973,18811,18811,no_gain
depth-z,9699,early,24,52,0,-0.5990826567499996,18811,18810,keep
depth-z,202046,early,5,2,1,0.7439062226865667,18810,18703,keep
depth-z,207479,early,23,54,0,-0.5138039867499997,18703,18637,keep
depth-z,207591,early,25,55,0,-0.0362434347499998,18634,18453,keep
depth-z,207208,early,7,56,0,0.37735811475000025,18453,18439,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: -z early 2719.19 cm² (8.233%), -z early 783.44 cm² (2.372%), +z late 541.11 cm² (1.638%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.


## Native scan

Listing and native scan geometry. Listing describes headboard; scan is a complete bed. Decomposition diagnostics only, before any seat fills: budget, 3 residual horizontal events. Final proxy: 64 convex pieces. No motion or articulation claimed.
