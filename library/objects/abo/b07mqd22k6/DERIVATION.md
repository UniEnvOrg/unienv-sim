# ABO B07MQD22K6: bed

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

64 bounded convex pieces. Connected components subdivided by 28 axis-aligned cuts chosen to reduce excess hull volume; then 16 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 64 (budget 64). Lost through-rays and signed premature hits: 4 → 4. Baseline covered scan area 40.8571916 of 40.8626288 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
depth-z,18778,early,11,11,1,-0.9698438716041667,25519,19701,keep
depth-z,9775,early,11,48,0,-0.2981527012499997,20701,20238,keep
depth-z,10446,early,34,32,0,0.5847490962500002,20215,19179,keep
depth-z,113250,early,2,2,1,-0.021767069437500286,17289,16972,keep
depth-z,107537,early,38,34,1,-0.07497546139583355,16895,16746,keep
depth-z,212333,early,37,33,0,-0.3073977462499997,16747,16736,keep
depth-z,147810,early,3,55,1,0.3265060415624996,16736,16657,keep
depth-z,77730,early,2,54,1,-0.37971443352083356,16657,16585,keep
depth-z,9831,early,15,51,0,-0.03929144124999984,16583,16552,keep
depth-z,10196,early,14,50,0,-0.5708815287499996,16552,16552,no_gain
depth-z,10197,early,14,50,0,-0.5662590062499997,16552,16552,no_gain
depth-z,10195,early,14,50,0,-0.5755040512499997,16552,16552,no_gain
depth-z,10194,early,14,50,0,-0.5801265737499997,16552,16552,no_gain
depth-z,10198,early,14,50,0,-0.5616364837499996,16552,16552,no_gain
depth-z,10193,early,14,50,0,-0.5847490962499996,16552,16552,no_gain
depth-z,10199,early,14,50,0,-0.5570139612499997,16552,16552,no_gain
depth-z,10192,early,14,50,0,-0.5893716187499997,16552,16552,no_gain
depth-z,10200,early,14,50,0,-0.5523914387499996,16552,16552,no_gain
depth-z,10191,early,14,50,0,-0.5939941412499996,16552,16552,no_gain
depth-z,10201,early,14,50,0,-0.5477689162499997,16552,16552,no_gain
depth-z,10190,early,14,50,0,-0.5986166637499997,16552,16552,no_gain
depth-z,10202,early,14,50,0,-0.5431463937499996,16552,16552,no_gain
depth-z,10189,early,14,50,0,-0.6032391862499996,16552,16552,no_gain
depth-z,10203,early,14,50,0,-0.5385238712499997,16552,16552,no_gain
depth-z,10188,early,14,50,0,-0.6078617087499997,16552,16552,no_gain
depth-z,10204,early,14,50,0,-0.5339013487499996,16552,16552,no_gain
depth-z,10187,early,14,50,0,-0.6124842312499996,16552,16552,no_gain
depth-z,10205,early,14,50,0,-0.5292788262499997,16552,16552,no_gain
depth-z,10186,early,14,50,0,-0.6171067537499997,16552,16552,no_gain
depth-z,10206,early,14,50,0,-0.5246563037499996,16552,16552,no_gain
depth-z,10185,early,14,50,0,-0.6217292762499996,16552,16552,no_gain
depth-z,10207,early,14,50,0,-0.5200337812499997,16552,16552,no_gain
depth-z,10184,early,14,50,0,-0.6263517987499996,16552,16552,no_gain
depth-z,10208,early,14,50,0,-0.5154112587499996,16552,16552,no_gain
depth-z,10183,early,14,50,0,-0.6309743212499996,16552,16552,no_gain
depth-z,10209,early,14,50,0,-0.5107887362499997,16552,16552,no_gain
depth-z,10182,early,14,50,0,-0.6355968437499997,16552,16552,no_gain
depth-z,10210,early,14,50,0,-0.5061662137499996,16552,16552,no_gain
depth-z,10181,early,14,50,0,-0.6402193662499996,16552,16552,no_gain
depth-z,10211,early,14,50,0,-0.5015436912499996,16552,16552,no_gain
depth-z,10180,early,14,50,0,-0.6448418887499996,16552,16552,no_gain
depth-z,10212,early,14,50,0,-0.4969211687499996,16552,16552,no_gain
depth-z,10213,early,14,50,0,-0.49229864624999975,16552,16552,no_gain
depth-z,10179,early,14,50,0,-0.6494644112499997,16552,16552,no_gain
depth-z,10214,early,14,50,0,-0.4876761237499997,16552,16552,no_gain
depth-z,10178,early,14,50,0,-0.6540869337499997,16552,16552,no_gain
depth-z,10215,early,14,50,0,-0.48305360124999974,16552,16552,no_gain
depth-z,10177,early,14,50,0,-0.6587094562499997,16552,16552,no_gain
depth-z,10176,early,14,50,0,-0.6633319787499996,16552,16552,no_gain
depth-z,10216,early,14,50,0,-0.4784310787499997,16552,16552,no_gain
depth-z,10217,early,14,50,0,-0.47380855624999973,16552,16552,no_gain
depth-z,10175,early,14,50,0,-0.6679545012499997,16552,16552,no_gain
depth-z,10174,early,14,50,0,-0.6725770237499996,16552,16552,no_gain
depth-z,10218,early,14,50,0,-0.4691860337499997,16552,16552,no_gain
depth-z,10173,early,14,50,0,-0.6771995462499996,16552,16552,no_gain
depth-z,10219,early,14,50,0,-0.4645635112499997,16552,16552,no_gain
depth-z,10172,early,14,50,0,-0.6818220687499996,16552,16552,no_gain
depth-z,10220,early,14,50,0,-0.45994098874999967,16552,16552,no_gain
depth-z,10221,early,14,50,0,-0.4553184662499997,16552,16552,no_gain
depth-z,10171,early,14,50,0,-0.6864445912499997,16552,16552,no_gain
depth-z,10170,early,14,50,0,-0.6910671137499996,16552,16552,no_gain
depth-z,10222,early,14,50,0,-0.45069594374999966,16552,16552,no_gain
depth-z,10169,early,14,50,0,-0.6956896362499996,16552,16552,no_gain
depth-z,10223,early,14,50,0,-0.4460734212499997,16552,16552,no_gain
depth-z,10168,early,14,50,0,-0.7003121587499996,16552,16552,no_gain
depth-z,10224,early,14,50,0,-0.44145089874999965,16552,16552,no_gain
depth-z,10225,early,14,50,0,-0.4368283762499997,16552,16552,no_gain
depth-z,10167,early,14,50,0,-0.7049346812499997,16552,16552,no_gain
depth-z,10166,early,14,50,0,-0.7095572037499996,16552,16552,no_gain
depth-z,10226,early,14,50,0,-0.43220585374999965,16552,16552,no_gain
depth-z,10165,early,14,50,0,-0.7141797262499996,16552,16552,no_gain
depth-z,10227,early,14,50,0,-0.4275833312499997,16552,16552,no_gain
depth-z,10164,early,14,50,0,-0.7188022487499997,16552,16552,no_gain
depth-z,10228,early,14,50,0,-0.42296080874999964,16552,16552,no_gain
depth-z,10229,early,14,50,0,-0.4183382862499997,16552,16552,no_gain
depth-z,10163,early,14,50,0,-0.7234247712499997,16552,16552,no_gain
depth-z,10162,early,14,50,0,-0.7280472937499997,16552,16552,no_gain
depth-z,10230,early,14,50,0,-0.41371576374999963,16552,16552,no_gain
depth-z,10161,early,14,50,0,-0.7326698162499996,16552,16552,no_gain
depth-z,10231,early,14,50,0,-0.4090932412499997,16552,16552,no_gain
depth-z,10160,early,14,50,0,-0.7372923387499997,16552,16552,no_gain
depth-z,10232,early,14,50,0,-0.4044707187499996,16552,16552,no_gain
depth-z,10159,early,14,50,0,-0.7419148612499996,16552,16552,no_gain
depth-z,10233,early,14,50,0,-0.3998481962499997,16552,16552,no_gain
depth-z,10158,early,14,50,0,-0.7465373837499996,16552,16552,no_gain
depth-z,10234,early,14,50,0,-0.3952256737499996,16552,16552,no_gain
depth-z,10157,early,14,50,0,-0.7511599062499996,16552,16552,no_gain
depth-z,10235,early,14,50,0,-0.39060315124999967,16552,16552,no_gain
depth-z,10156,early,14,50,0,-0.7557824287499997,16552,16552,no_gain
depth-z,10236,early,14,50,0,-0.3859806287499996,16552,16552,no_gain
depth-z,10155,early,14,50,0,-0.7604049512499996,16552,16552,no_gain
depth-z,10237,early,14,50,0,-0.38135810624999966,16552,16552,no_gain
depth-z,10154,early,14,50,0,-0.7650274737499996,16552,16552,no_gain
depth-z,10238,early,14,50,0,-0.3767355837499996,16552,16552,no_gain
depth-z,10153,early,14,50,0,-0.7696499962499996,16552,16552,no_gain
depth-z,10239,early,14,50,0,-0.37211306124999965,16552,16552,no_gain
depth-z,10240,early,14,50,0,-0.3674905387499997,16552,16552,no_gain
depth-z,10152,early,14,50,0,-0.7742725187499997,16552,16552,no_gain
depth-z,10151,early,14,50,0,-0.7788950412499996,16552,16552,no_gain
depth-z,10241,early,14,50,0,-0.36286801624999965,16552,16552,no_gain
depth-z,10242,early,14,50,0,-0.3582454937499998,16552,16552,no_gain
depth-z,10150,early,14,50,0,-0.7835175637499996,16552,16552,no_gain
depth-z,10243,early,14,50,0,-0.35362297124999975,16552,16552,no_gain
depth-z,10149,early,14,50,0,-0.7881400862499996,16552,16552,no_gain
depth-z,10244,early,14,50,0,-0.3490004487499998,16552,16552,no_gain
depth-z,10148,early,14,50,0,-0.7927626087499997,16552,16552,no_gain
depth-z,10245,early,14,50,0,-0.34437792624999974,16552,16552,no_gain
depth-z,10147,early,14,50,0,-0.7973851312499997,16552,16552,no_gain
depth-z,10246,early,14,50,0,-0.3397554037499998,16552,16552,no_gain
depth-z,10146,early,14,50,0,-0.8020076537499996,16552,16552,no_gain
depth-z,10247,early,14,50,0,-0.33513288124999974,16552,16552,no_gain
depth-z,10145,early,14,50,0,-0.8066301762499997,16552,16552,no_gain
depth-z,10248,early,14,50,0,-0.3305103587499998,16552,16552,no_gain
depth-z,10144,early,14,50,0,-0.8112526987499996,16552,16552,no_gain
depth-z,10143,early,14,50,0,-0.8158752212499996,16552,16552,no_gain
depth-z,10249,early,14,50,0,-0.32588783624999973,16552,16552,no_gain
depth-z,10250,early,14,50,0,-0.3212653137499998,16552,16552,no_gain
depth-z,10142,early,14,50,0,-0.8204977437499996,16552,16552,no_gain
depth-z,10141,early,14,50,0,-0.8251202662499996,16552,16552,no_gain
depth-z,10251,early,14,50,0,-0.3166427912499997,16552,16552,no_gain
depth-z,10140,early,14,50,0,-0.8297427887499995,16552,16552,no_gain
depth-z,10252,early,14,50,0,-0.3120202687499998,16552,16552,no_gain
depth-z,10139,early,14,50,0,-0.8343653112499996,16552,16552,no_gain
depth-z,10253,early,14,50,0,-0.3073977462499997,16552,16552,no_gain
depth-z,10254,early,14,50,0,-0.30277522374999977,16552,16552,no_gain
depth-z,10138,early,14,50,0,-0.8389878337499996,16552,16552,no_gain
depth-z,74417,early,42,56,1,-0.4087371927708334,16552,16500,keep
depth-z,142098,early,44,57,1,0.27329764960416636,16500,16462,keep
depth-z,212390,early,41,59,0,-0.043913963749999674,16463,16268,keep
depth-z,212276,early,40,58,0,-0.5708815287499996,16271,16266,keep
depth-z,12846,early,39,53,1,-1.0327265166458335,16266,15921,keep
depth-z,10407,early,38,52,0,0.40447071875000007,15921,15921,no_gain
depth-z,10406,early,38,52,0,0.39984819625,15921,15921,no_gain
depth-z,10408,early,38,52,0,0.40909324125000013,15921,15921,no_gain
depth-z,10405,early,38,52,0,0.39522567374999995,15921,15921,no_gain
depth-z,10409,early,38,52,0,0.41371576374999997,15921,15921,no_gain
depth-z,10404,early,38,52,0,0.39060315125000034,15921,15921,no_gain
depth-z,10410,early,38,52,0,0.41833828625,15921,15921,no_gain
depth-z,10403,early,38,52,0,0.3859806287500003,15921,15921,no_gain
depth-z,10411,early,38,52,0,0.4229608087500001,15921,15921,no_gain
depth-z,10402,early,38,52,0,0.3813581062500002,15921,15921,no_gain
depth-z,10412,early,38,52,0,0.42758333125000014,15921,15921,no_gain
depth-z,10401,early,38,52,0,0.37673558375000016,15921,15921,no_gain
depth-z,10413,early,38,52,0,0.43220585375,15921,15920,keep
depth-z,163650,early,5,61,1,0.48613121743749965,15920,15916,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: -z early 2468.29 cm² (5.536%), -z early 1564.29 cm² (3.508%), -z early 1139.23 cm² (2.555%), +z late 712.60 cm² (1.598%), +z early 533.28 cm² (1.196%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.


## Native scan

Listing and native scan geometry. Listing describes headboard; scan is a complete bed. Decomposition diagnostics only, before any seat fills: budget, 4 residual horizontal events. Final proxy: 64 convex pieces. No motion or articulation claimed.
