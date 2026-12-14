# ABO B07MCBKT3M: bed

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

64 bounded convex pieces. Connected components subdivided by 27 axis-aligned cuts chosen to reduce excess hull volume; then 16 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 64 (budget 64). Lost through-rays and signed premature hits: 5 → 5. Baseline covered scan area 32.8838173 of 32.8892545 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
depth-z,110849,early,13,13,1,-0.015971007931769976,15477,15150,keep
depth-z,9774,early,19,18,0,-0.27834568056249975,15067,15066,keep
depth-z,207534,early,18,17,0,-0.27834568056249975,15067,14952,keep
depth-z,207728,early,0,0,0,0.5460674801875001,14946,14943,keep
depth-z,144929,early,15,49,1,0.2675143828571426,14945,14843,keep
depth-z,75809,early,14,48,1,-0.30744190268656724,14843,14787,keep
depth-z,9950,early,32,26,0,0.46957553743750013,14786,14785,keep
depth-z,9351,early,24,51,0,-0.03612119518749979,14785,14779,keep
depth-z,9716,early,23,50,0,-0.5248197183124997,14779,14779,no_gain
depth-z,9717,early,23,50,0,-0.5205701659374997,14779,14779,no_gain
depth-z,9715,early,23,50,0,-0.5290692706874998,14779,14779,no_gain
depth-z,9718,early,23,50,0,-0.5163206135624997,14779,14779,no_gain
depth-z,9714,early,23,50,0,-0.5333188230624997,14779,14779,no_gain
depth-z,9719,early,23,50,0,-0.5120710611874997,14779,14779,no_gain
depth-z,9713,early,23,50,0,-0.5375683754374998,14779,14779,no_gain
depth-z,9720,early,23,50,0,-0.5078215088124998,14779,14779,no_gain
depth-z,9712,early,23,50,0,-0.5418179278124997,14779,14779,no_gain
depth-z,9721,early,23,50,0,-0.5035719564374997,14779,14779,no_gain
depth-z,9711,early,23,50,0,-0.5460674801874996,14779,14779,no_gain
depth-z,9722,early,23,50,0,-0.4993224040624997,14779,14779,no_gain
depth-z,9710,early,23,50,0,-0.5503170325624998,14779,14779,no_gain
depth-z,9723,early,23,50,0,-0.4950728516874997,14779,14779,no_gain
depth-z,9709,early,23,50,0,-0.5545665849374997,14779,14779,no_gain
depth-z,9724,early,23,50,0,-0.4908232993124997,14779,14779,no_gain
depth-z,9708,early,23,50,0,-0.5588161373124997,14779,14779,no_gain
depth-z,9725,early,23,50,0,-0.4865737469374998,14779,14779,no_gain
depth-z,9707,early,23,50,0,-0.5630656896874997,14779,14779,no_gain
depth-z,9726,early,23,50,0,-0.48232419456249975,14779,14779,no_gain
depth-z,9706,early,23,50,0,-0.5673152420624997,14779,14779,no_gain
depth-z,9727,early,23,50,0,-0.47807464218749973,14779,14779,no_gain
depth-z,9705,early,23,50,0,-0.5715647944374997,14779,14779,no_gain
depth-z,9728,early,23,50,0,-0.4738250898124997,14779,14779,no_gain
depth-z,9704,early,23,50,0,-0.5758143468124997,14779,14779,no_gain
depth-z,9729,early,23,50,0,-0.4695755374374997,14779,14779,no_gain
depth-z,9703,early,23,50,0,-0.5800638991874998,14779,14779,no_gain
depth-z,9730,early,23,50,0,-0.46532598506249967,14779,14779,no_gain
depth-z,9702,early,23,50,0,-0.5843134515624997,14779,14779,no_gain
depth-z,9731,early,23,50,0,-0.46107643268749976,14779,14779,no_gain
depth-z,9701,early,23,50,0,-0.5885630039374997,14779,14779,no_gain
depth-z,9732,early,23,50,0,-0.45682688031249974,14779,14779,no_gain
depth-z,9700,early,23,50,0,-0.5928125563124997,14779,14779,no_gain
depth-z,9733,early,23,50,0,-0.4525773279374997,14779,14779,no_gain
depth-z,9699,early,23,50,0,-0.5970621086874998,14779,14779,no_gain
depth-z,9734,early,23,50,0,-0.4483277755624998,14779,14779,no_gain
depth-z,9698,early,23,50,0,-0.6013116610624998,14779,14779,no_gain
depth-z,9735,early,23,50,0,-0.4440782231874998,14779,14779,no_gain
depth-z,9697,early,23,50,0,-0.6055612134374997,14779,14779,no_gain
depth-z,9736,early,23,50,0,-0.43982867081249966,14779,14779,no_gain
depth-z,9696,early,23,50,0,-0.6098107658124997,14779,14779,no_gain
depth-z,9737,early,23,50,0,-0.43557911843749975,14779,14779,no_gain
depth-z,9695,early,23,50,0,-0.6140603181874997,14779,14779,no_gain
depth-z,9738,early,23,50,0,-0.4313295660624997,14779,14779,no_gain
depth-z,9694,early,23,50,0,-0.6183098705624996,14779,14778,keep
depth-z,207479,early,21,52,0,-0.5120710611874997,14778,14703,keep
depth-z,207590,early,23,53,0,-0.04037074756249981,14695,14511,keep
depth-z,9733,early,26,65,0,-0.4525773279374997,14511,14511,no_gain
depth-z,9734,early,26,65,0,-0.4483277755624998,14511,14511,no_gain
depth-z,9732,early,26,65,0,-0.45682688031249974,14511,14511,no_gain
depth-z,9735,early,26,65,0,-0.4440782231874998,14511,14511,no_gain
depth-z,9731,early,26,65,0,-0.46107643268749976,14511,14511,no_gain
depth-z,9736,early,26,65,0,-0.43982867081249966,14511,14511,no_gain
depth-z,9730,early,26,65,0,-0.46532598506249967,14511,14511,no_gain
depth-z,9737,early,26,65,0,-0.43557911843749975,14511,14511,no_gain
depth-z,9729,early,26,65,0,-0.4695755374374997,14511,14511,no_gain
depth-z,9738,early,26,65,0,-0.4313295660624997,14511,14511,no_gain
depth-z,9728,early,26,65,0,-0.4738250898124997,14511,14511,no_gain
depth-z,9739,early,26,65,0,-0.4270800136874997,14511,14511,no_gain
depth-z,9727,early,26,65,0,-0.47807464218749973,14511,14511,no_gain
depth-z,9740,early,26,65,0,-0.4228304613124998,14511,14511,no_gain
depth-z,9726,early,26,65,0,-0.48232419456249975,14511,14511,no_gain
depth-z,9741,early,26,65,0,-0.4185809089374998,14511,14511,no_gain
depth-z,9725,early,26,65,0,-0.4865737469374998,14511,14511,no_gain
depth-z,9742,early,26,65,0,-0.41433135656249975,14511,14511,no_gain
depth-z,9724,early,26,65,0,-0.4908232993124997,14511,14511,no_gain
depth-z,9743,early,26,65,0,-0.41008180418749973,14511,14511,no_gain
depth-z,9723,early,26,65,0,-0.4950728516874997,14511,14511,no_gain
depth-z,9744,early,26,65,0,-0.4058322518124997,14511,14511,no_gain
depth-z,9722,early,26,65,0,-0.4993224040624997,14511,14511,no_gain
depth-z,9745,early,26,65,0,-0.4015826994374997,14511,14511,no_gain
depth-z,9721,early,26,65,0,-0.5035719564374997,14511,14511,no_gain
depth-z,9746,early,26,65,0,-0.3973331470624998,14511,14511,no_gain
depth-z,9720,early,26,65,0,-0.5078215088124998,14511,14511,no_gain
depth-z,9747,early,26,65,0,-0.39308359468749976,14511,14511,no_gain
depth-z,9719,early,26,65,0,-0.5120710611874997,14511,14511,no_gain
depth-z,9748,early,26,65,0,-0.38883404231249974,14511,14511,no_gain
depth-z,9718,early,26,65,0,-0.5163206135624997,14511,14511,no_gain
depth-z,9749,early,26,65,0,-0.38458448993749983,14511,14511,no_gain
depth-z,9717,early,26,65,0,-0.5205701659374997,14511,14511,no_gain
depth-z,9750,early,26,65,0,-0.3803349375624998,14511,14511,no_gain
depth-z,9716,early,26,65,0,-0.5248197183124997,14511,14511,no_gain
depth-z,9751,early,26,65,0,-0.3760853851874997,14511,14511,no_gain
depth-z,9715,early,26,65,0,-0.5290692706874998,14511,14511,no_gain
depth-z,9752,early,26,65,0,-0.37183583281249966,14511,14511,no_gain
depth-z,9714,early,26,65,0,-0.5333188230624997,14511,14511,no_gain
depth-z,9753,early,26,65,0,-0.36758628043749975,14511,14511,no_gain
depth-z,9713,early,26,65,0,-0.5375683754374998,14511,14511,no_gain
depth-z,9754,early,26,65,0,-0.3633367280624997,14511,14511,no_gain
depth-z,9712,early,26,65,0,-0.5418179278124997,14511,14511,no_gain
depth-z,9755,early,26,65,0,-0.3590871756874997,14511,14511,no_gain
depth-z,9711,early,26,65,0,-0.5460674801874996,14511,14511,no_gain
depth-z,9756,early,26,65,0,-0.3548376233124998,14511,14511,no_gain
depth-z,9710,early,26,65,0,-0.5503170325624998,14511,14511,no_gain
depth-z,9757,early,26,65,0,-0.3505880709374998,14511,14511,no_gain
depth-z,9709,early,26,65,0,-0.5545665849374997,14511,14511,no_gain
depth-z,9758,early,26,65,0,-0.34633851856249964,14511,14511,no_gain
depth-z,9708,early,26,65,0,-0.5588161373124997,14511,14511,no_gain
depth-z,9759,early,26,65,0,-0.34208896618749973,14511,14511,no_gain
depth-z,9707,early,26,65,0,-0.5630656896874997,14511,14511,no_gain
depth-z,9760,early,26,65,0,-0.3378394138124997,14511,14511,no_gain
depth-z,9706,early,26,65,0,-0.5673152420624997,14511,14511,no_gain
depth-z,9761,early,26,65,0,-0.3335898614374997,14511,14511,no_gain
depth-z,9705,early,26,65,0,-0.5715647944374997,14511,14511,no_gain
depth-z,9762,early,26,65,0,-0.3293403090624998,14511,14511,no_gain
depth-z,9704,early,26,65,0,-0.5758143468124997,14511,14511,no_gain
depth-z,9763,early,26,65,0,-0.32509075668749976,14511,14511,no_gain
depth-z,9703,early,26,65,0,-0.5800638991874998,14511,14511,no_gain
depth-z,9764,early,26,65,0,-0.32084120431249974,14511,14511,no_gain
depth-z,9702,early,26,65,0,-0.5843134515624997,14511,,degenerate
depth-z,9765,early,26,65,0,-0.31659165193749983,14511,14511,no_gain
depth-z,9701,early,26,65,0,-0.5885630039374997,14511,,degenerate
depth-z,9766,early,26,65,0,-0.3123420995624997,14511,14511,no_gain
depth-z,9700,early,26,65,0,-0.5928125563124997,14511,,degenerate
depth-z,9767,early,26,65,0,-0.3080925471874997,14511,14511,no_gain
depth-z,9699,early,26,65,0,-0.5970621086874998,14511,,degenerate
depth-z,9768,early,26,65,0,-0.30384299481249977,14511,14511,no_gain
depth-z,9698,early,26,65,0,-0.6013116610624998,14511,14511,no_gain
depth-z,9769,early,26,65,0,-0.29959344243749975,14511,14511,no_gain
depth-z,9697,early,26,65,0,-0.6055612134374997,14511,14511,no_gain
depth-z,9770,early,26,65,0,-0.2953438900624997,14511,14511,no_gain
depth-z,9696,early,26,65,0,-0.6098107658124997,14511,14511,no_gain
depth-z,9771,early,26,65,0,-0.2910943376874998,14511,14511,no_gain
depth-z,9695,early,26,65,0,-0.6140603181874997,14511,14511,no_gain
depth-z,9772,early,26,65,0,-0.2868447853124998,14511,14511,no_gain
depth-z,9694,early,26,65,0,-0.6183098705624996,14511,,degenerate
depth-z,9773,early,26,65,0,-0.28259523293749966,14511,14511,no_gain
depth-z,210609,early,1,55,1,0.8145214045202555,14511,14201,keep
depth-z,207688,early,0,54,0,0.37608538518750034,14054,14048,keep
depth-z,160289,early,19,57,1,0.3952824463113004,14048,14045,keep
depth-z,9500,early,40,61,0,0.5970621086875001,14045,13975,keep
depth-z,58529,early,16,58,1,-0.4511809740724948,13975,13974,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: -z early 1742.04 cm² (5.261%), -z early 883.15 cm² (2.667%), +z late 532.27 cm² (1.607%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.


## Native scan

Listing and native scan geometry. Listing describes headboard; scan is a complete bed. Decomposition diagnostics only, before any seat fills: budget, 5 residual horizontal events. Final proxy: 64 convex pieces. No motion or articulation claimed.
