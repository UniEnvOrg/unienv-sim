# ABO B07B79SZV1: chair

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

33 bounded convex pieces. Connected components subdivided by 10 axis-aligned cuts chosen to reduce excess hull volume; then 13 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 20 → 33 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 1.5499047 of 1.5499047 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
depth-z,2224,early,2,2,0,0.023909455294117643,10755,10755,no_gain
depth-z,2223,early,2,2,0,0.01992454607843136,10755,10755,no_gain
depth-z,2225,early,2,2,0,0.027894364509803926,10755,10755,no_gain
depth-z,2222,early,2,2,0,0.015939636862745132,10755,10755,no_gain
depth-z,2226,early,2,2,0,0.03187927372549021,10755,10755,no_gain
depth-z,2221,early,2,2,0,0.01195472764705885,10755,10755,no_gain
depth-z,2227,early,2,2,0,0.03586418294117649,10755,10755,no_gain
depth-z,2220,early,2,2,0,0.007969818431372566,10755,10755,no_gain
depth-z,2228,early,2,2,0,0.039849092156862775,10755,10755,no_gain
depth-z,2372,early,2,2,0,0.003984909215686283,10755,10755,no_gain
depth-z,2229,early,2,2,0,0.043834001372549,10755,10755,no_gain
depth-z,2371,early,2,2,0,0.0,10755,10755,no_gain
depth-z,2230,early,2,2,0,0.047818910588235286,10755,10755,no_gain
depth-z,2370,early,2,2,0,-0.003984909215686283,10755,10755,no_gain
depth-z,2231,early,2,2,0,0.05180381980392157,10755,10755,no_gain
depth-z,2369,early,2,2,0,-0.007969818431372566,10755,10755,no_gain
depth-z,2232,early,2,2,0,0.05578872901960785,10755,10755,no_gain
depth-z,2368,early,2,2,0,-0.011954727647058794,10755,10755,no_gain
depth-z,2233,early,2,2,0,0.059773638235294135,10755,10755,no_gain
depth-z,2367,early,2,2,0,-0.015939636862745077,10755,10755,no_gain
depth-z,2234,early,2,2,0,0.06375854745098042,10755,10755,no_gain
depth-z,2366,early,2,2,0,-0.01992454607843136,10755,10755,no_gain
depth-z,2235,early,2,2,0,0.06774345666666665,10755,10755,no_gain
depth-z,2365,early,2,2,0,-0.023909455294117643,10755,10755,no_gain
depth-z,2236,early,2,2,0,0.07172836588235293,10755,10755,no_gain
depth-z,2364,early,2,2,0,-0.027894364509803926,10755,10755,no_gain
depth-z,2237,early,2,2,0,0.07571327509803921,10755,10755,no_gain
depth-z,2363,early,2,2,0,-0.03187927372549021,10755,10755,no_gain
depth-z,2238,early,2,2,0,0.07969818431372544,10755,10755,no_gain
depth-z,2362,early,2,2,0,-0.03586418294117644,10755,10755,no_gain
depth-z,2239,early,2,2,0,0.08368309352941172,10755,10755,no_gain
depth-z,2361,early,2,2,0,-0.03984909215686272,10755,10755,no_gain
depth-z,2240,early,2,2,0,0.087668002745098,10755,10755,no_gain
depth-z,2360,early,2,2,0,-0.043834001372549,10755,10755,no_gain
depth-z,2241,early,2,2,0,0.09165291196078429,10755,10755,no_gain
depth-z,2359,early,2,2,0,-0.047818910588235286,10755,10755,no_gain
depth-z,2242,early,2,2,0,0.09563782117647057,10755,10755,no_gain
depth-z,2358,early,2,2,0,-0.05180381980392157,10755,10755,no_gain
depth-z,2243,early,2,2,0,0.0996227303921568,10755,10755,no_gain
depth-z,2357,early,2,2,0,-0.055788729019607824,10755,10755,no_gain
depth-z,2244,early,2,2,0,0.10360763960784308,10755,10755,no_gain
depth-z,2356,early,2,2,0,-0.05977363823529411,10755,10755,no_gain
depth-z,2092,early,2,2,0,0.10759254882352937,10755,10755,no_gain
depth-z,2355,early,2,2,0,-0.06375854745098039,10755,10755,no_gain
depth-z,2093,early,2,2,0,0.11157745803921565,10755,10755,no_gain
depth-z,2354,early,2,2,0,-0.06774345666666665,10755,10755,no_gain
depth-z,2094,early,2,2,0,0.11556236725490193,10755,10755,no_gain
depth-z,2353,early,2,2,0,-0.07172836588235293,10755,10755,no_gain
depth-z,2095,early,2,2,0,0.11954727647058822,10755,10755,no_gain
depth-z,2352,early,2,2,0,-0.07571327509803921,10755,10755,no_gain
depth-z,2096,early,2,2,0,0.12353218568627444,10755,10755,no_gain
depth-z,2351,early,2,2,0,-0.07969818431372547,10755,10755,no_gain
depth-z,2097,early,2,2,0,0.12751709490196073,10755,10755,no_gain
depth-z,2350,early,2,2,0,-0.08368309352941175,10755,10755,no_gain
depth-z,2098,early,2,2,0,0.131502004117647,10755,10755,no_gain
depth-z,2349,early,2,2,0,-0.08766800274509803,10755,10755,no_gain
depth-z,2099,early,2,2,0,0.1354869133333333,10755,10755,no_gain
depth-z,2348,early,2,2,0,-0.09165291196078429,10755,10755,no_gain
depth-z,2100,early,2,2,0,0.13947182254901958,10755,10755,no_gain
depth-z,2500,early,2,2,0,-0.09563782117647057,10755,10755,no_gain
depth-z,2101,early,2,2,0,0.14345673176470586,10755,10755,no_gain
depth-z,2499,early,2,2,0,-0.09962273039215686,10755,10755,no_gain
depth-z,2102,early,2,2,0,0.14744164098039214,10755,10755,no_gain
depth-z,2498,early,2,2,0,-0.10360763960784314,10755,10755,no_gain
depth-z,2103,early,2,2,0,0.15142655019607837,10755,10755,no_gain
depth-z,2497,early,2,2,0,-0.1075925488235294,10755,10755,no_gain
depth-z,2104,early,2,2,0,0.15541145941176465,10755,10755,no_gain
depth-z,2496,early,2,2,0,-0.11157745803921568,10755,10755,no_gain
depth-z,2105,early,2,2,0,0.15939636862745094,10755,10755,no_gain
depth-z,2495,early,2,2,0,-0.11556236725490193,10755,10755,no_gain
depth-z,2106,early,2,2,0,0.16338127784313722,10755,10755,no_gain
depth-z,2494,early,2,2,0,-0.11954727647058819,10755,10755,no_gain
depth-z,2107,early,2,2,0,0.1673661870588235,10755,10755,no_gain
depth-z,2493,early,2,2,0,-0.12353218568627447,10755,10755,no_gain
depth-z,2108,early,2,2,0,0.17135109627450978,10755,10755,no_gain
depth-z,2492,early,2,2,0,-0.12751709490196075,10755,10755,no_gain
depth-z,2109,early,2,2,0,0.175336005490196,10755,10755,no_gain
depth-z,2491,early,2,2,0,-0.131502004117647,10755,10755,no_gain
depth-z,2110,early,2,2,0,0.1793209147058823,10755,10755,no_gain
depth-z,2490,early,2,2,0,-0.1354869133333333,10755,10755,no_gain
depth-z,2111,early,2,2,0,0.18330582392156858,10755,10755,no_gain
depth-z,2489,early,2,2,0,-0.13947182254901958,10755,10755,no_gain
depth-z,2112,early,2,2,0,0.18729073313725486,10755,10755,no_gain
depth-z,2488,early,2,2,0,-0.14345673176470586,10755,10755,no_gain
depth-z,2113,early,2,2,0,0.19127564235294114,10755,10755,no_gain
depth-z,2487,early,2,2,0,-0.1474416409803921,10755,10755,no_gain
depth-z,2114,early,2,2,0,0.19526055156862737,10755,10755,no_gain
depth-z,2486,early,2,2,0,-0.1514265501960784,10755,10755,no_gain
depth-z,2115,early,2,2,0,0.19924546078431365,10755,10755,no_gain
depth-z,2485,early,2,2,0,-0.15541145941176468,10755,10755,no_gain
depth-z,2116,early,2,2,0,0.20323036999999994,10755,10755,no_gain
depth-z,2484,early,2,2,0,-0.15939636862745094,10755,10755,no_gain
depth-z,1964,early,2,2,0,0.20721527921568622,10755,10755,no_gain
depth-z,2483,early,2,2,0,-0.16338127784313722,10755,10755,no_gain
depth-z,1965,early,2,2,0,0.2112001884313725,10755,10755,no_gain
depth-z,2482,early,2,2,0,-0.1673661870588235,10755,10755,no_gain
depth-z,1966,early,2,2,0,0.2151850976470588,10755,10755,no_gain
depth-z,2481,early,2,2,0,-0.17135109627450976,10755,10755,no_gain
depth-z,1967,early,2,2,0,0.21917000686274507,10755,10755,no_gain
depth-z,2480,early,2,2,0,-0.17533600549019604,10755,10755,no_gain
depth-z,1968,early,2,2,0,0.22315491607843135,10755,10755,no_gain
depth-z,2479,early,2,2,0,-0.17932091470588232,10755,10755,no_gain
depth-z,1969,early,2,2,0,0.22713982529411764,10755,10755,no_gain
depth-z,2478,early,2,2,0,-0.18330582392156858,10755,10755,no_gain
depth-z,1970,early,2,2,0,0.23112473450980392,10755,10755,no_gain
depth-z,2477,early,2,2,0,-0.18729073313725486,10755,10755,no_gain
depth-z,1971,early,2,2,0,0.2351096437254902,10755,10755,no_gain
depth-z,2476,early,2,2,0,-0.19127564235294114,10755,10755,no_gain
depth-z,1972,early,2,2,0,0.23909455294117637,10755,10755,no_gain
depth-z,2628,early,2,2,0,-0.19526055156862743,10755,10755,no_gain
depth-z,2627,early,2,2,0,-0.19924546078431368,10755,10755,no_gain
depth-z,277,early,17,17,0,0.19127564235294114,10755,10740,keep
depth-z,6421,early,18,21,1,-0.08351765351999993,10742,10716,keep
depth-z,4432,early,18,22,1,-0.1352190580799999,10716,10707,keep
depth-z,546,early,17,20,0,0.043834001372549,10707,10703,keep
depth-z,3667,early,19,24,1,-0.15510421367999988,10703,10699,keep
depth-z,18773,early,1,1,0,0.12353218568627444,10699,10697,keep
depth-z,14836,early,2,31,1,0.13521905808000004,10718,10703,keep
depth-z,15295,early,3,33,0,0.28691346352941177,10703,10697,keep
depth-z,681,early,20,26,0,-0.027894364509803926,10697,10695,keep
depth-z,18429,early,1,30,0,-0.027894364509803926,10695,10694,keep
depth-z,413,early,23,27,0,0.12353218568627444,10694,10693,keep
depth-z,18943,early,4,34,0,0.19127564235294114,10693,10692,keep
depth-z,3361,early,26,28,0,0.28691346352941177,10692,10691,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: -z early 1704.46 cm² (63.094%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.


## seat-v1/A6 deficit fills; 33 unchanged existing pieces + 2 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 2/2 patches, 2 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 1562, 'max_short_mm': 18.3366, 'phantom_cells': 0, 'max_phantom_mm': 0.5505}; after {'missing': 0, 'short_cells': 0, 'max_short_mm': 3.9944, 'phantom_cells': 0, 'max_phantom_mm': 1.1547}.

- #1 at [30, 2]: 1520 cells, 364.825 cm³ deficit, accepted, 1 hulls.
- #2 at [88, 9]: 42 cells, 4.374 cm³ deficit, accepted, 1 hulls.
back: 0/0 patches, 0 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 0, 'max_short_mm': 2.3289, 'phantom_cells': 157, 'max_phantom_mm': 5.9502}; after {'missing': 0, 'short_cells': 0, 'max_short_mm': 2.3289, 'phantom_cells': 157, 'max_phantom_mm': 5.9502}.



## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: residual, 0 residual horizontal events. Final proxy: 35 convex pieces. No motion or articulation claimed.

Original listing sold as a pack of 2. The scan depicts one intact item. No components were extracted; no pack weight is used.
