# ABO B07B4YC7TJ: bed

Rotate +90 degrees about upright Z; legacy -Y front becomes +X. Native scale retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

64 bounded convex pieces. Connected components subdivided by 33 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 64 (budget 64). Lost through-rays and signed premature hits: 8 → 8. Baseline covered scan area 24.8852485 of 24.9395209 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: +z late 609.63 cm² (1.892%).

For late hits, continue through the original flagged regions until covered or at the hull budget. Fit additional bounded hulls to connected patches of first-hit scan faces. Split on the longest axis where needed to avoid new early pixels. Each line gives the view, zero-based hull index, face count, patch area in m² and residual pixel counts for that patch trial. Only `add` inserts a hull. Very thin patches may be thickened by 0.3 mm per side.

```jsonl
{"after": 909, "before": 3569, "decision": "split", "index": 48, "plane": [0, 0.20423284499999975], "source_area_m2": 0.37873532251881464, "source_faces": 363, "view": "+z"}
{"after": 3537, "before": 3569, "decision": "add", "index": 48, "source_area_m2": 0.0042372820192069826, "source_faces": 2, "view": "+z"}
{"after": 909, "before": 3537, "decision": "split", "index": 49, "plane": [0, 0.20423284499999975], "source_area_m2": 0.3787353225188147, "source_faces": 363, "view": "+z"}
{"after": 3526, "before": 3537, "decision": "split", "index": 49, "plane": [2, 0.49022255499999967], "source_area_m2": 0.0020005970759181496, "source_faces": 1, "view": "+z"}
{"after": 2750, "before": 3537, "decision": "add", "index": 49, "source_area_m2": 0.09014027230700838, "source_faces": 60, "view": "+z"}
{"after": 921, "before": 2750, "decision": "split", "index": 50, "plane": [1, 0.19080970999999958], "source_area_m2": 0.2950105743832959, "source_faces": 312, "view": "+z"}
{"after": 2739, "before": 2750, "decision": "split", "index": 50, "plane": [2, 0.49022255499999967], "source_area_m2": 0.0020005970759181496, "source_faces": 1, "view": "+z"}
{"after": 2278, "before": 2750, "decision": "split", "index": 50, "plane": [1, -0.09500738500000022], "source_area_m2": 0.0749449585977645, "source_faces": 66, "view": "+z"}
{"after": 920, "before": 2750, "decision": "add", "index": 50, "source_area_m2": 0.22006561578553147, "source_faces": 262, "view": "+z"}
{"after": 448, "before": 920, "decision": "split", "index": 51, "plane": [1, -0.09422777000000016], "source_area_m2": 0.07524149714706009, "source_faces": 62, "view": "+z"}
{"after": 541, "before": 920, "decision": "split", "index": 51, "plane": [1, 0.5625365399999994], "source_area_m2": 0.043083629698948245, "source_faces": 43, "view": "+z"}
{"after": 865, "before": 920, "decision": "add", "index": 51, "source_area_m2": 0.0122369525841147, "source_faces": 24, "view": "+z"}
{"after": 393, "before": 865, "decision": "split", "index": 52, "plane": [1, -0.09422777000000016], "source_area_m2": 0.07524149714706009, "source_faces": 62, "view": "+z"}
{"after": 488, "before": 865, "decision": "split", "index": 52, "plane": [1, 0.5625365399999994], "source_area_m2": 0.04308362969894823, "source_faces": 43, "view": "+z"}
{"after": 853, "before": 865, "decision": "add", "index": 52, "source_area_m2": 0.003468275903295275, "source_faces": 4, "view": "+z"}
{"after": 381, "before": 853, "decision": "split", "index": 53, "plane": [1, -0.09422777000000016], "source_area_m2": 0.07524149714706009, "source_faces": 62, "view": "+z"}
{"after": 476, "before": 853, "decision": "split", "index": 53, "plane": [1, 0.5625365399999994], "source_area_m2": 0.04308362969894823, "source_faces": 43, "view": "+z"}
{"after": 842, "before": 853, "decision": "split", "index": 53, "plane": [2, 0.49022255499999967], "source_area_m2": 0.0020005970759181496, "source_faces": 1, "view": "+z"}
{"after": 667, "before": 853, "decision": "split", "index": 53, "plane": [1, -0.23752612500000003], "source_area_m2": 0.02931602926919654, "source_faces": 32, "view": "+z"}
{"after": 567, "before": 853, "decision": "add", "index": 53, "source_area_m2": 0.04592546787786354, "source_faces": 40, "view": "+z"}
{"after": 190, "before": 567, "decision": "split", "index": 54, "plane": [1, 0.5625365399999994], "source_area_m2": 0.04308362969894823, "source_faces": 43, "view": "+z"}
{"after": 381, "before": 567, "decision": "split", "index": 54, "plane": [1, -0.22207053000000004], "source_area_m2": 0.03119028360308821, "source_faces": 28, "view": "+z"}
{"after": 556, "before": 567, "decision": "split", "index": 54, "plane": [2, 0.49022255499999967], "source_area_m2": 0.0020005970759181496, "source_faces": 1, "view": "+z"}
{"after": 451, "before": 567, "decision": "add", "index": 54, "source_area_m2": 0.017734355401278108, "source_faces": 27, "view": "+z"}
{"after": 265, "before": 451, "decision": "split", "index": 55, "plane": [1, -0.22207053000000004], "source_area_m2": 0.03119028360308821, "source_faces": 28, "view": "+z"}
{"after": 190, "before": 451, "decision": "add", "index": 55, "source_area_m2": 0.026047925367322415, "source_faces": 27, "view": "+z"}
{"after": 4, "before": 190, "decision": "split", "index": 56, "plane": [1, -0.22207053000000004], "source_area_m2": 0.03119028360308821, "source_faces": 28, "view": "+z"}
{"after": 186, "before": 190, "decision": "split", "index": 56, "plane": [2, 0.49022255499999967], "source_area_m2": 0.0020005970759181496, "source_faces": 1, "view": "+z"}
{"after": 74, "before": 190, "decision": "split", "index": 56, "plane": [1, -0.30144750499999995], "source_area_m2": 0.018454873319872885, "source_faces": 23, "view": "+z"}
{"after": 120, "before": 190, "decision": "add", "index": 56, "source_area_m2": 0.012735410283215327, "source_faces": 17, "view": "+z"}
{"after": 4, "before": 120, "decision": "split", "index": 57, "plane": [1, -0.29567444000000004], "source_area_m2": 0.018655452937315322, "source_faces": 19, "view": "+z"}
{"after": 116, "before": 120, "decision": "split", "index": 57, "plane": [2, 0.49022255499999967], "source_area_m2": 0.0020005970759181496, "source_faces": 1, "view": "+z"}
{"after": 85, "before": 120, "decision": "split", "index": 57, "plane": [2, 0.5872446239814639], "source_area_m2": 0.00829091987090378, "source_faces": 17, "view": "+z"}
{"after": 39, "before": 120, "decision": "add", "index": 57, "source_area_m2": 0.010364533066411549, "source_faces": 14, "view": "+z"}
{"after": 4, "before": 39, "decision": "split", "index": 58, "plane": [2, 0.5872617049999996], "source_area_m2": 0.008025637102718041, "source_faces": 8, "view": "+z"}
{"after": 35, "before": 39, "decision": "split", "index": 58, "plane": [2, 0.49022255499999967], "source_area_m2": 0.0020005970759181496, "source_faces": 1, "view": "+z"}
{"after": 27, "before": 39, "decision": "add", "index": 58, "source_area_m2": 0.004144547338990723, "source_faces": 7, "view": "+z"}
{"after": 4, "before": 27, "decision": "split", "index": 59, "plane": [1, -0.339204], "source_area_m2": 0.004041799441181559, "source_faces": 5, "view": "+z"}
{"after": 23, "before": 27, "decision": "split", "index": 59, "plane": [2, 0.49022255499999967], "source_area_m2": 0.0020005970759181496, "source_faces": 1, "view": "+z"}
{"after": 23, "before": 27, "decision": "split", "index": 59, "plane": [2, 0.6064769510857101], "source_area_m2": 0.000962417897504349, "source_faces": 3, "view": "+z"}
{"after": 8, "before": 27, "decision": "split", "index": 59, "plane": [2, 0.6189274749999997], "source_area_m2": 0.003079381543677211, "source_faces": 6, "view": "+z"}
{"after": 23, "before": 27, "decision": "split", "index": 59, "plane": [1, 0.6753088849999994], "source_area_m2": 0.0014928114170725576, "source_faces": 2, "view": "+z"}
{"after": 27, "before": 27, "decision": "no_gain", "index": 59, "source_area_m2": 0.000507785658845593, "source_faces": 1, "view": "+z"}
{"after": 27, "before": 27, "decision": "no_gain", "index": 59, "source_area_m2": 0.0002489797270835094, "source_faces": 3, "view": "+z"}
{"after": 23, "before": 27, "decision": "add", "index": 59, "source_area_m2": 0.000713438170420839, "source_faces": 4, "view": "+z"}
{"after": 4, "before": 23, "decision": "split", "index": 60, "plane": [2, 0.6189274749999997], "source_area_m2": 0.0030799640109430457, "source_faces": 4, "view": "+z"}
{"after": 19, "before": 23, "decision": "split", "index": 60, "plane": [2, 0.49022255499999967], "source_area_m2": 0.0020005970759181496, "source_faces": 1, "view": "+z"}
{"after": 18, "before": 23, "decision": "split", "index": 60, "plane": [1, -0.3184116900000001], "source_area_m2": 0.0015046566229026037, "source_faces": 3, "view": "+z"}
{"after": 9, "before": 23, "decision": "add", "index": 60, "source_area_m2": 0.0015753073880404413, "source_faces": 5, "view": "+z"}
{"after": 5, "before": 9, "decision": "split", "index": 61, "plane": [2, 0.49022255499999967], "source_area_m2": 0.0020005970759181496, "source_faces": 1, "view": "+z"}
{"after": 4, "before": 9, "decision": "split", "index": 61, "plane": [2, 0.6061816199999996], "source_area_m2": 0.0019337419601316447, "source_faces": 2, "view": "+z"}
{"after": 5, "before": 9, "decision": "split", "index": 61, "plane": [1, 0.6753088849999994], "source_area_m2": 0.0014928114170725576, "source_faces": 2, "view": "+z"}
{"after": 9, "before": 9, "decision": "no_gain", "index": 61, "source_area_m2": 0.000507785658845593, "source_faces": 1, "view": "+z"}
{"after": 6, "before": 9, "decision": "add", "index": 61, "source_area_m2": 0.0009624397190082758, "source_faces": 3, "view": "+z"}
{"after": 2, "before": 6, "decision": "split", "index": 62, "plane": [2, 0.49022255499999967], "source_area_m2": 0.0020005970759181496, "source_faces": 1, "view": "+z"}
{"after": 4, "before": 6, "decision": "split", "index": 62, "plane": [2, 0.6061816199999996], "source_area_m2": 0.0009717689246785606, "source_faces": 1, "view": "+z"}
{"after": 2, "before": 6, "decision": "split", "index": 62, "plane": [1, 0.6753088849999994], "source_area_m2": 0.0014928114170725576, "source_faces": 2, "view": "+z"}
{"after": 6, "before": 6, "decision": "no_gain", "index": 62, "source_area_m2": 0.000507785658845593, "source_faces": 1, "view": "+z"}
{"after": 6, "before": 6, "decision": "no_gain", "index": 62, "source_area_m2": 0.00024352965482146328, "source_faces": 1, "view": "+z"}
{"after": 4, "before": 6, "decision": "add", "index": 62, "source_area_m2": 0.0007282392698570972, "source_faces": 2, "view": "+z"}
{"after": 0, "before": 4, "decision": "split", "index": 63, "plane": [2, 0.49022255499999967], "source_area_m2": 0.0020005970759181496, "source_faces": 1, "view": "+z"}
{"after": 0, "before": 4, "decision": "split", "index": 63, "plane": [1, 0.6753088849999994], "source_area_m2": 0.0014928114170725576, "source_faces": 2, "view": "+z"}
{"after": 4, "before": 4, "decision": "no_gain", "index": 63, "source_area_m2": 0.000507785658845593, "source_faces": 1, "view": "+z"}
{"before": 4, "decision": "degenerate", "index": 63, "source_area_m2": 0.0009852284042192296, "source_faces": 3, "view": "+z"}
{"after": 0, "before": 4, "decision": "split", "index": 63, "plane": [2, 0.47388527249999957], "source_area_m2": 0.0005075830128533278, "source_faces": 3, "view": "+z"}
{"after": 1, "before": 4, "decision": "split", "index": 63, "plane": [1, 0.6907668724999992], "source_area_m2": 0.00037500497344821057, "source_faces": 3, "view": "+z"}
{"after": 1, "before": 4, "decision": "add", "index": 63, "source_area_m2": 0.00013257803940511755, "source_faces": 4, "view": "+z"}
```


## Native scan

Listing and native scan geometry. Listing describes headboard; scan is a complete bed. Decomposition diagnostics only, before any seat fills: pass, 8 residual horizontal events. Final proxy: 64 convex pieces. No motion or articulation claimed.
