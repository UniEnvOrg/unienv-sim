# ABO B07SMJY5GQ: light brown wooden corner bench with a slatted back

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

64 bounded convex pieces. Connected components subdivided by 5 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 48 → 64 (budget 64). Lost through-rays and signed premature hits: 3 → 3. Baseline covered scan area 8.4723320 of 9.0172110 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: -x late 1096.82 cm² (15.959%).

For late hits, continue through the original flagged regions until covered or at the hull budget. Fit additional bounded hulls to connected patches of first-hit scan faces. Split on the longest axis where needed to avoid new early pixels. Each line gives the view, zero-based hull index, face count, patch area in m² and residual pixel counts for that patch trial. Only `add` inserts a hull. Very thin patches may be thickened by 0.3 mm per side.

```jsonl
{"after": 6532, "before": 6810, "decision": "split", "index": 48, "plane": [2, 0.6950040150000001], "source_area_m2": 0.006409844604357477, "source_faces": 6, "view": "-x"}
{"after": 6531, "before": 6810, "decision": "split", "index": 48, "plane": [2, 0.695003985], "source_area_m2": 0.006407799894934072, "source_faces": 6, "view": "-x"}
{"after": 6531, "before": 6810, "decision": "split", "index": 48, "plane": [2, 0.695003985], "source_area_m2": 0.006397436066442641, "source_faces": 6, "view": "-x"}
{"after": 6386, "before": 6810, "decision": "add", "index": 48, "source_area_m2": 0.006378040154570935, "source_faces": 6, "view": "-x"}
{"after": 6108, "before": 6386, "decision": "split", "index": 49, "plane": [2, 0.6950040150000001], "source_area_m2": 0.006409844604357477, "source_faces": 6, "view": "-x"}
{"after": 6107, "before": 6386, "decision": "split", "index": 49, "plane": [2, 0.695003985], "source_area_m2": 0.006407799894934072, "source_faces": 6, "view": "-x"}
{"after": 6107, "before": 6386, "decision": "split", "index": 49, "plane": [2, 0.695003985], "source_area_m2": 0.006397436066442641, "source_faces": 6, "view": "-x"}
{"after": 5962, "before": 6386, "decision": "add", "index": 49, "source_area_m2": 0.006207580242647887, "source_faces": 4, "view": "-x"}
{"after": 5684, "before": 5962, "decision": "split", "index": 50, "plane": [2, 0.6950040150000001], "source_area_m2": 0.006409844604357477, "source_faces": 6, "view": "-x"}
{"after": 5683, "before": 5962, "decision": "split", "index": 50, "plane": [2, 0.695003985], "source_area_m2": 0.006407799894934072, "source_faces": 6, "view": "-x"}
{"after": 5683, "before": 5962, "decision": "split", "index": 50, "plane": [2, 0.695003985], "source_area_m2": 0.006397436066442641, "source_faces": 6, "view": "-x"}
{"after": 5538, "before": 5962, "decision": "add", "index": 50, "source_area_m2": 0.006207578777286084, "source_faces": 4, "view": "-x"}
{"after": 5260, "before": 5538, "decision": "split", "index": 51, "plane": [2, 0.6950040150000001], "source_area_m2": 0.006409844604357477, "source_faces": 6, "view": "-x"}
{"after": 5259, "before": 5538, "decision": "split", "index": 51, "plane": [2, 0.695003985], "source_area_m2": 0.006407799894934072, "source_faces": 6, "view": "-x"}
{"after": 5259, "before": 5538, "decision": "split", "index": 51, "plane": [2, 0.695003985], "source_area_m2": 0.006397436066442641, "source_faces": 6, "view": "-x"}
{"after": 5114, "before": 5538, "decision": "add", "index": 51, "source_area_m2": 0.0062075661433277154, "source_faces": 4, "view": "-x"}
{"after": 4836, "before": 5114, "decision": "split", "index": 52, "plane": [2, 0.6950040150000001], "source_area_m2": 0.006409844604357477, "source_faces": 6, "view": "-x"}
{"after": 4835, "before": 5114, "decision": "split", "index": 52, "plane": [2, 0.695003985], "source_area_m2": 0.006407799894934072, "source_faces": 6, "view": "-x"}
{"after": 4835, "before": 5114, "decision": "split", "index": 52, "plane": [2, 0.695003985], "source_area_m2": 0.006397436066442641, "source_faces": 6, "view": "-x"}
{"after": 4838, "before": 5114, "decision": "split", "index": 52, "plane": [2, 0.695004015], "source_area_m2": 0.006200806608924338, "source_faces": 4, "view": "-x"}
{"after": 4743, "before": 5114, "decision": "split", "index": 52, "plane": [2, 0.695206495], "source_area_m2": 0.006061564760128101, "source_faces": 2, "view": "-x"}
{"after": 4743, "before": 5114, "decision": "split", "index": 52, "plane": [2, 0.695206495], "source_area_m2": 0.006061563327075454, "source_faces": 2, "view": "-x"}
{"after": 4743, "before": 5114, "decision": "add", "index": 52, "source_area_m2": 0.006037123711137116, "source_faces": 2, "view": "-x"}
{"after": 4465, "before": 4743, "decision": "split", "index": 53, "plane": [2, 0.6950040150000001], "source_area_m2": 0.006409844604357477, "source_faces": 6, "view": "-x"}
{"after": 4464, "before": 4743, "decision": "split", "index": 53, "plane": [2, 0.695003985], "source_area_m2": 0.006407799894934072, "source_faces": 6, "view": "-x"}
{"after": 4464, "before": 4743, "decision": "split", "index": 53, "plane": [2, 0.695003985], "source_area_m2": 0.006397436066442641, "source_faces": 6, "view": "-x"}
{"after": 4467, "before": 4743, "decision": "split", "index": 53, "plane": [2, 0.695004015], "source_area_m2": 0.006200806608924338, "source_faces": 4, "view": "-x"}
{"after": 4372, "before": 4743, "decision": "split", "index": 53, "plane": [2, 0.695206495], "source_area_m2": 0.006061564760128101, "source_faces": 2, "view": "-x"}
{"after": 4372, "before": 4743, "decision": "split", "index": 53, "plane": [2, 0.695206495], "source_area_m2": 0.006061563327075454, "source_faces": 2, "view": "-x"}
{"after": 4372, "before": 4743, "decision": "add", "index": 53, "source_area_m2": 0.006037104461352309, "source_faces": 2, "view": "-x"}
{"after": 4094, "before": 4372, "decision": "split", "index": 54, "plane": [2, 0.6950040150000001], "source_area_m2": 0.006409844604357477, "source_faces": 6, "view": "-x"}
{"after": 4093, "before": 4372, "decision": "split", "index": 54, "plane": [2, 0.695003985], "source_area_m2": 0.006407799894934072, "source_faces": 6, "view": "-x"}
{"after": 4093, "before": 4372, "decision": "split", "index": 54, "plane": [2, 0.695003985], "source_area_m2": 0.006397436066442641, "source_faces": 6, "view": "-x"}
{"after": 4096, "before": 4372, "decision": "split", "index": 54, "plane": [2, 0.695004015], "source_area_m2": 0.006200806608924338, "source_faces": 4, "view": "-x"}
{"after": 4001, "before": 4372, "decision": "split", "index": 54, "plane": [2, 0.695206495], "source_area_m2": 0.006061564760128101, "source_faces": 2, "view": "-x"}
{"after": 4001, "before": 4372, "decision": "split", "index": 54, "plane": [2, 0.695206495], "source_area_m2": 0.006061563327075454, "source_faces": 2, "view": "-x"}
{"after": 4001, "before": 4372, "decision": "add", "index": 54, "source_area_m2": 0.006037103041201078, "source_faces": 2, "view": "-x"}
{"after": 3723, "before": 4001, "decision": "split", "index": 55, "plane": [2, 0.6950040150000001], "source_area_m2": 0.006409844604357477, "source_faces": 6, "view": "-x"}
{"after": 3722, "before": 4001, "decision": "split", "index": 55, "plane": [2, 0.695003985], "source_area_m2": 0.006407799894934072, "source_faces": 6, "view": "-x"}
{"after": 3722, "before": 4001, "decision": "split", "index": 55, "plane": [2, 0.695003985], "source_area_m2": 0.006397436066442641, "source_faces": 6, "view": "-x"}
{"after": 3725, "before": 4001, "decision": "split", "index": 55, "plane": [2, 0.695004015], "source_area_m2": 0.006200806608924338, "source_faces": 4, "view": "-x"}
{"after": 3630, "before": 4001, "decision": "split", "index": 55, "plane": [2, 0.695206495], "source_area_m2": 0.006061564760128101, "source_faces": 2, "view": "-x"}
{"after": 3630, "before": 4001, "decision": "split", "index": 55, "plane": [2, 0.695206495], "source_area_m2": 0.006061563327075454, "source_faces": 2, "view": "-x"}
{"after": 3630, "before": 4001, "decision": "add", "index": 55, "source_area_m2": 0.006037100910921033, "source_faces": 2, "view": "-x"}
{"after": 3352, "before": 3630, "decision": "split", "index": 56, "plane": [2, 0.6950040150000001], "source_area_m2": 0.006409844604357477, "source_faces": 6, "view": "-x"}
{"after": 3351, "before": 3630, "decision": "split", "index": 56, "plane": [2, 0.695003985], "source_area_m2": 0.006407799894934072, "source_faces": 6, "view": "-x"}
{"after": 3351, "before": 3630, "decision": "split", "index": 56, "plane": [2, 0.695003985], "source_area_m2": 0.006397436066442641, "source_faces": 6, "view": "-x"}
{"after": 3354, "before": 3630, "decision": "split", "index": 56, "plane": [2, 0.695004015], "source_area_m2": 0.006200806608924338, "source_faces": 4, "view": "-x"}
{"after": 3259, "before": 3630, "decision": "split", "index": 56, "plane": [2, 0.695206495], "source_area_m2": 0.006061564760128101, "source_faces": 2, "view": "-x"}
{"after": 3259, "before": 3630, "decision": "split", "index": 56, "plane": [2, 0.695206495], "source_area_m2": 0.006061563327075454, "source_faces": 2, "view": "-x"}
{"after": 3259, "before": 3630, "decision": "add", "index": 56, "source_area_m2": 0.00603710091092103, "source_faces": 2, "view": "-x"}
{"after": 2981, "before": 3259, "decision": "split", "index": 57, "plane": [2, 0.6950040150000001], "source_area_m2": 0.006409844604357477, "source_faces": 6, "view": "-x"}
{"after": 2980, "before": 3259, "decision": "split", "index": 57, "plane": [2, 0.695003985], "source_area_m2": 0.006407799894934072, "source_faces": 6, "view": "-x"}
{"after": 2980, "before": 3259, "decision": "split", "index": 57, "plane": [2, 0.695003985], "source_area_m2": 0.006397436066442641, "source_faces": 6, "view": "-x"}
{"after": 2983, "before": 3259, "decision": "split", "index": 57, "plane": [2, 0.695004015], "source_area_m2": 0.006200806608924338, "source_faces": 4, "view": "-x"}
{"after": 2888, "before": 3259, "decision": "split", "index": 57, "plane": [2, 0.695206495], "source_area_m2": 0.006061564760128101, "source_faces": 2, "view": "-x"}
{"after": 2888, "before": 3259, "decision": "split", "index": 57, "plane": [2, 0.695206495], "source_area_m2": 0.006061563327075454, "source_faces": 2, "view": "-x"}
{"after": 2888, "before": 3259, "decision": "add", "index": 57, "source_area_m2": 0.006037099834210109, "source_faces": 2, "view": "-x"}
{"after": 2610, "before": 2888, "decision": "split", "index": 58, "plane": [2, 0.6950040150000001], "source_area_m2": 0.006409844604357477, "source_faces": 6, "view": "-x"}
{"after": 2609, "before": 2888, "decision": "split", "index": 58, "plane": [2, 0.695003985], "source_area_m2": 0.006407799894934072, "source_faces": 6, "view": "-x"}
{"after": 2609, "before": 2888, "decision": "split", "index": 58, "plane": [2, 0.695003985], "source_area_m2": 0.006397436066442641, "source_faces": 6, "view": "-x"}
{"after": 2612, "before": 2888, "decision": "split", "index": 58, "plane": [2, 0.695004015], "source_area_m2": 0.006200806608924338, "source_faces": 4, "view": "-x"}
{"after": 2517, "before": 2888, "decision": "split", "index": 58, "plane": [2, 0.695206495], "source_area_m2": 0.006061564760128101, "source_faces": 2, "view": "-x"}
{"after": 2517, "before": 2888, "decision": "split", "index": 58, "plane": [2, 0.695206495], "source_area_m2": 0.006061563327075454, "source_faces": 2, "view": "-x"}
{"after": 2517, "before": 2888, "decision": "add", "index": 58, "source_area_m2": 0.00603707884432117, "source_faces": 2, "view": "-x"}
{"after": 2239, "before": 2517, "decision": "split", "index": 59, "plane": [2, 0.6950040150000001], "source_area_m2": 0.006409844604357477, "source_faces": 6, "view": "-x"}
{"after": 2238, "before": 2517, "decision": "split", "index": 59, "plane": [2, 0.695003985], "source_area_m2": 0.006407799894934072, "source_faces": 6, "view": "-x"}
{"after": 2238, "before": 2517, "decision": "split", "index": 59, "plane": [2, 0.695003985], "source_area_m2": 0.006397436066442641, "source_faces": 6, "view": "-x"}
{"after": 2241, "before": 2517, "decision": "split", "index": 59, "plane": [2, 0.695004015], "source_area_m2": 0.006200806608924338, "source_faces": 4, "view": "-x"}
{"after": 2146, "before": 2517, "decision": "split", "index": 59, "plane": [2, 0.695206495], "source_area_m2": 0.006061564760128101, "source_faces": 2, "view": "-x"}
{"after": 2146, "before": 2517, "decision": "split", "index": 59, "plane": [2, 0.695206495], "source_area_m2": 0.006061563327075454, "source_faces": 2, "view": "-x"}
{"after": 2346, "before": 2517, "decision": "split", "index": 59, "plane": [2, 0.695003925], "source_area_m2": 0.004208860206429559, "source_faces": 4, "view": "-x"}
{"after": 2358, "before": 2517, "decision": "split", "index": 59, "plane": [2, 0.695003895], "source_area_m2": 0.004064060316127347, "source_faces": 6, "view": "-x"}
{"after": 2345, "before": 2517, "decision": "split", "index": 59, "plane": [2, 0.6950040200000001], "source_area_m2": 0.0038497233387260804, "source_faces": 6, "view": "-x"}
{"after": 2343, "before": 2517, "decision": "split", "index": 59, "plane": [2, 0.69500399], "source_area_m2": 0.003849388285167949, "source_faces": 6, "view": "-x"}
{"after": 2513, "before": 2517, "decision": "split", "index": 59, "plane": [2, 0.69547996], "source_area_m2": 0.000198529284683905, "source_faces": 2, "view": "-x"}
{"after": 2513, "before": 2517, "decision": "split", "index": 59, "plane": [2, 0.69547996], "source_area_m2": 0.00019852739596262854, "source_faces": 2, "view": "-x"}
{"after": 2514, "before": 2517, "decision": "split", "index": 59, "plane": [2, 0.69547987], "source_area_m2": 0.00018688393669457536, "source_faces": 2, "view": "-x"}
{"after": 2515, "before": 2517, "decision": "split", "index": 59, "plane": [2, 0.6949723050000001], "source_area_m2": 0.00017104734778962887, "source_faces": 2, "view": "-x"}
{"after": 2464, "before": 2517, "decision": "add", "index": 59, "source_area_m2": 0.00016980163785492068, "source_faces": 2, "view": "-x"}
{"after": 2186, "before": 2464, "decision": "split", "index": 60, "plane": [2, 0.6950040150000001], "source_area_m2": 0.006409844604357477, "source_faces": 6, "view": "-x"}
{"after": 2185, "before": 2464, "decision": "split", "index": 60, "plane": [2, 0.695003985], "source_area_m2": 0.006407799894934072, "source_faces": 6, "view": "-x"}
{"after": 2185, "before": 2464, "decision": "split", "index": 60, "plane": [2, 0.695003985], "source_area_m2": 0.006397436066442641, "source_faces": 6, "view": "-x"}
{"after": 2188, "before": 2464, "decision": "split", "index": 60, "plane": [2, 0.695004015], "source_area_m2": 0.006200806608924338, "source_faces": 4, "view": "-x"}
{"after": 2093, "before": 2464, "decision": "split", "index": 60, "plane": [2, 0.695206495], "source_area_m2": 0.006061564760128101, "source_faces": 2, "view": "-x"}
{"after": 2093, "before": 2464, "decision": "split", "index": 60, "plane": [2, 0.695206495], "source_area_m2": 0.006061563327075454, "source_faces": 2, "view": "-x"}
{"after": 2293, "before": 2464, "decision": "split", "index": 60, "plane": [2, 0.695003925], "source_area_m2": 0.004208860206429559, "source_faces": 4, "view": "-x"}
{"after": 2305, "before": 2464, "decision": "split", "index": 60, "plane": [2, 0.695003895], "source_area_m2": 0.004064060316127347, "source_faces": 6, "view": "-x"}
{"after": 2292, "before": 2464, "decision": "split", "index": 60, "plane": [2, 0.6950040200000001], "source_area_m2": 0.0038497233387260804, "source_faces": 6, "view": "-x"}
{"after": 2290, "before": 2464, "decision": "split", "index": 60, "plane": [2, 0.69500399], "source_area_m2": 0.003849388285167949, "source_faces": 6, "view": "-x"}
{"after": 2460, "before": 2464, "decision": "split", "index": 60, "plane": [2, 0.69547996], "source_area_m2": 0.000198529284683905, "source_faces": 2, "view": "-x"}
{"after": 2460, "before": 2464, "decision": "split", "index": 60, "plane": [2, 0.69547996], "source_area_m2": 0.00019852739596262854, "source_faces": 2, "view": "-x"}
{"after": 2461, "before": 2464, "decision": "split", "index": 60, "plane": [2, 0.69547987], "source_area_m2": 0.00018688393669457536, "source_faces": 2, "view": "-x"}
{"after": 2462, "before": 2464, "decision": "split", "index": 60, "plane": [2, 0.6949723050000001], "source_area_m2": 0.00017104734778962887, "source_faces": 2, "view": "-x"}
{"after": 2455, "before": 2464, "decision": "add", "index": 60, "source_area_m2": 0.00013722475821380752, "source_faces": 2, "view": "-x"}
{"after": 2177, "before": 2455, "decision": "split", "index": 61, "plane": [2, 0.6950040150000001], "source_area_m2": 0.006409844604357477, "source_faces": 6, "view": "-x"}
{"after": 2176, "before": 2455, "decision": "split", "index": 61, "plane": [2, 0.695003985], "source_area_m2": 0.006407799894934072, "source_faces": 6, "view": "-x"}
{"after": 2176, "before": 2455, "decision": "split", "index": 61, "plane": [2, 0.695003985], "source_area_m2": 0.006397436066442641, "source_faces": 6, "view": "-x"}
{"after": 2179, "before": 2455, "decision": "split", "index": 61, "plane": [2, 0.695004015], "source_area_m2": 0.006200806608924338, "source_faces": 4, "view": "-x"}
{"after": 2084, "before": 2455, "decision": "split", "index": 61, "plane": [2, 0.695206495], "source_area_m2": 0.006061564760128101, "source_faces": 2, "view": "-x"}
{"after": 2084, "before": 2455, "decision": "split", "index": 61, "plane": [2, 0.695206495], "source_area_m2": 0.006061563327075454, "source_faces": 2, "view": "-x"}
{"after": 2284, "before": 2455, "decision": "split", "index": 61, "plane": [2, 0.695003925], "source_area_m2": 0.004208860206429559, "source_faces": 4, "view": "-x"}
{"after": 2296, "before": 2455, "decision": "split", "index": 61, "plane": [2, 0.695003895], "source_area_m2": 0.004064060316127347, "source_faces": 6, "view": "-x"}
{"after": 2283, "before": 2455, "decision": "split", "index": 61, "plane": [2, 0.6950040200000001], "source_area_m2": 0.0038497233387260804, "source_faces": 6, "view": "-x"}
{"after": 2281, "before": 2455, "decision": "split", "index": 61, "plane": [2, 0.69500399], "source_area_m2": 0.003849388285167949, "source_faces": 6, "view": "-x"}
{"after": 2451, "before": 2455, "decision": "split", "index": 61, "plane": [2, 0.69547996], "source_area_m2": 0.000198529284683905, "source_faces": 2, "view": "-x"}
{"after": 2451, "before": 2455, "decision": "split", "index": 61, "plane": [2, 0.69547996], "source_area_m2": 0.00019852739596262854, "source_faces": 2, "view": "-x"}
{"after": 2452, "before": 2455, "decision": "split", "index": 61, "plane": [2, 0.69547987], "source_area_m2": 0.00018688393669457536, "source_faces": 2, "view": "-x"}
{"after": 2453, "before": 2455, "decision": "split", "index": 61, "plane": [2, 0.6949723050000001], "source_area_m2": 0.00017104734778962887, "source_faces": 2, "view": "-x"}
{"after": 2452, "before": 2455, "decision": "split", "index": 61, "plane": [2, 0.22909283], "source_area_m2": 0.00010174255996536035, "source_faces": 2, "view": "-x"}
{"after": 2453, "before": 2455, "decision": "split", "index": 61, "plane": [2, 0.229092815], "source_area_m2": 0.00010161397729463936, "source_faces": 2, "view": "-x"}
{"after": 2447, "before": 2455, "decision": "split", "index": 61, "plane": [2, 0.694996205], "source_area_m2": 0.00010024926244888985, "source_faces": 1, "view": "-x"}
{"after": 2454, "before": 2455, "decision": "split", "index": 61, "plane": [2, 0.6954875899999999], "source_area_m2": 9.926426235516365e-05, "source_faces": 1, "view": "-x"}
{"after": 2454, "before": 2455, "decision": "split", "index": 61, "plane": [2, 0.69548756], "source_area_m2": 9.926423377055178e-05, "source_faces": 1, "view": "-x"}
{"after": 2446, "before": 2455, "decision": "split", "index": 61, "plane": [2, 0.695003985], "source_area_m2": 9.81970857328886e-05, "source_faces": 1, "view": "-x"}
{"after": 2453, "before": 2455, "decision": "add", "index": 61, "source_area_m2": 9.814228369870931e-05, "source_faces": 1, "view": "-x"}
{"after": 2175, "before": 2453, "decision": "split", "index": 62, "plane": [2, 0.6950040150000001], "source_area_m2": 0.006409844604357477, "source_faces": 6, "view": "-x"}
{"after": 2174, "before": 2453, "decision": "split", "index": 62, "plane": [2, 0.695003985], "source_area_m2": 0.006407799894934072, "source_faces": 6, "view": "-x"}
{"after": 2174, "before": 2453, "decision": "split", "index": 62, "plane": [2, 0.695003985], "source_area_m2": 0.006397436066442641, "source_faces": 6, "view": "-x"}
{"after": 2177, "before": 2453, "decision": "split", "index": 62, "plane": [2, 0.695004015], "source_area_m2": 0.006200806608924338, "source_faces": 4, "view": "-x"}
{"after": 2082, "before": 2453, "decision": "split", "index": 62, "plane": [2, 0.695206495], "source_area_m2": 0.006061564760128101, "source_faces": 2, "view": "-x"}
{"after": 2082, "before": 2453, "decision": "split", "index": 62, "plane": [2, 0.695206495], "source_area_m2": 0.006061563327075454, "source_faces": 2, "view": "-x"}
{"after": 2282, "before": 2453, "decision": "split", "index": 62, "plane": [2, 0.695003925], "source_area_m2": 0.004208860206429559, "source_faces": 4, "view": "-x"}
{"after": 2294, "before": 2453, "decision": "split", "index": 62, "plane": [2, 0.695003895], "source_area_m2": 0.004064060316127347, "source_faces": 6, "view": "-x"}
{"after": 2281, "before": 2453, "decision": "split", "index": 62, "plane": [2, 0.6950040200000001], "source_area_m2": 0.0038497233387260804, "source_faces": 6, "view": "-x"}
{"after": 2279, "before": 2453, "decision": "split", "index": 62, "plane": [2, 0.69500399], "source_area_m2": 0.003849388285167949, "source_faces": 6, "view": "-x"}
{"after": 2449, "before": 2453, "decision": "split", "index": 62, "plane": [2, 0.69547996], "source_area_m2": 0.000198529284683905, "source_faces": 2, "view": "-x"}
{"after": 2451, "before": 2453, "decision": "split", "index": 62, "plane": [2, 0.69547996], "source_area_m2": 0.00019852739596262854, "source_faces": 2, "view": "-x"}
{"after": 2450, "before": 2453, "decision": "split", "index": 62, "plane": [2, 0.69547987], "source_area_m2": 0.00018688393669457536, "source_faces": 2, "view": "-x"}
{"after": 2451, "before": 2453, "decision": "split", "index": 62, "plane": [2, 0.6949723050000001], "source_area_m2": 0.00017104734778962887, "source_faces": 2, "view": "-x"}
{"after": 2450, "before": 2453, "decision": "split", "index": 62, "plane": [2, 0.22909283], "source_area_m2": 0.00010174255996536035, "source_faces": 2, "view": "-x"}
{"after": 2451, "before": 2453, "decision": "split", "index": 62, "plane": [2, 0.229092815], "source_area_m2": 0.00010161397729463936, "source_faces": 2, "view": "-x"}
{"after": 2445, "before": 2453, "decision": "split", "index": 62, "plane": [2, 0.694996205], "source_area_m2": 0.00010024926244888985, "source_faces": 1, "view": "-x"}
{"after": 2452, "before": 2453, "decision": "split", "index": 62, "plane": [2, 0.6954875899999999], "source_area_m2": 9.926426235516365e-05, "source_faces": 1, "view": "-x"}
{"after": 2452, "before": 2453, "decision": "split", "index": 62, "plane": [2, 0.69548756], "source_area_m2": 9.926423377055178e-05, "source_faces": 1, "view": "-x"}
{"after": 2444, "before": 2453, "decision": "split", "index": 62, "plane": [2, 0.695003985], "source_area_m2": 9.81970857328886e-05, "source_faces": 1, "view": "-x"}
{"after": 2450, "before": 2453, "decision": "add", "index": 62, "source_area_m2": 9.813823433040994e-05, "source_faces": 1, "view": "-x"}
{"after": 2172, "before": 2450, "decision": "split", "index": 63, "plane": [2, 0.6950040150000001], "source_area_m2": 0.006409844604357477, "source_faces": 6, "view": "-x"}
{"after": 2171, "before": 2450, "decision": "split", "index": 63, "plane": [2, 0.695003985], "source_area_m2": 0.006407799894934072, "source_faces": 6, "view": "-x"}
{"after": 2171, "before": 2450, "decision": "split", "index": 63, "plane": [2, 0.695003985], "source_area_m2": 0.006397436066442641, "source_faces": 6, "view": "-x"}
{"after": 2174, "before": 2450, "decision": "split", "index": 63, "plane": [2, 0.695004015], "source_area_m2": 0.006200806608924338, "source_faces": 4, "view": "-x"}
{"after": 2079, "before": 2450, "decision": "split", "index": 63, "plane": [2, 0.695206495], "source_area_m2": 0.006061564760128101, "source_faces": 2, "view": "-x"}
{"after": 2079, "before": 2450, "decision": "split", "index": 63, "plane": [2, 0.695206495], "source_area_m2": 0.006061563327075454, "source_faces": 2, "view": "-x"}
{"after": 2279, "before": 2450, "decision": "split", "index": 63, "plane": [2, 0.695003925], "source_area_m2": 0.004208860206429559, "source_faces": 4, "view": "-x"}
{"after": 2291, "before": 2450, "decision": "split", "index": 63, "plane": [2, 0.695003895], "source_area_m2": 0.004064060316127347, "source_faces": 6, "view": "-x"}
{"after": 2278, "before": 2450, "decision": "split", "index": 63, "plane": [2, 0.6950040200000001], "source_area_m2": 0.0038497233387260804, "source_faces": 6, "view": "-x"}
{"after": 2276, "before": 2450, "decision": "split", "index": 63, "plane": [2, 0.69500399], "source_area_m2": 0.003849388285167949, "source_faces": 6, "view": "-x"}
{"after": 2448, "before": 2450, "decision": "split", "index": 63, "plane": [2, 0.69547996], "source_area_m2": 0.00019852739596262854, "source_faces": 2, "view": "-x"}
{"after": 2447, "before": 2450, "decision": "split", "index": 63, "plane": [2, 0.69547987], "source_area_m2": 0.00018688393669457536, "source_faces": 2, "view": "-x"}
{"after": 2448, "before": 2450, "decision": "split", "index": 63, "plane": [2, 0.6949723050000001], "source_area_m2": 0.00017104734778962887, "source_faces": 2, "view": "-x"}
{"after": 2447, "before": 2450, "decision": "split", "index": 63, "plane": [2, 0.22909283], "source_area_m2": 0.00010174255996536035, "source_faces": 2, "view": "-x"}
{"after": 2448, "before": 2450, "decision": "split", "index": 63, "plane": [2, 0.229092815], "source_area_m2": 0.00010161397729463936, "source_faces": 2, "view": "-x"}
{"after": 2442, "before": 2450, "decision": "split", "index": 63, "plane": [2, 0.694996205], "source_area_m2": 0.00010024926244888985, "source_faces": 1, "view": "-x"}
{"after": 2449, "before": 2450, "decision": "split", "index": 63, "plane": [2, 0.69547996], "source_area_m2": 9.928114337045372e-05, "source_faces": 1, "view": "-x"}
{"after": 2449, "before": 2450, "decision": "split", "index": 63, "plane": [2, 0.6954875899999999], "source_area_m2": 9.926426235516365e-05, "source_faces": 1, "view": "-x"}
{"after": 2449, "before": 2450, "decision": "split", "index": 63, "plane": [2, 0.69548756], "source_area_m2": 9.926423377055178e-05, "source_faces": 1, "view": "-x"}
{"after": 2441, "before": 2450, "decision": "split", "index": 63, "plane": [2, 0.695003985], "source_area_m2": 9.81970857328886e-05, "source_faces": 1, "view": "-x"}
{"after": 2449, "before": 2450, "decision": "split", "index": 63, "plane": [2, 0.6954799], "source_area_m2": 9.349799265084915e-05, "source_faces": 1, "view": "-x"}
{"after": 2449, "before": 2450, "decision": "split", "index": 63, "plane": [2, 0.69548765], "source_area_m2": 9.348649437135624e-05, "source_faces": 1, "view": "-x"}
{"after": 2449, "before": 2450, "decision": "split", "index": 63, "plane": [2, 0.69547996], "source_area_m2": 9.339803624198422e-05, "source_faces": 1, "view": "-x"}
{"after": 2449, "before": 2450, "decision": "split", "index": 63, "plane": [2, 0.6949723050000001], "source_area_m2": 8.552986474920895e-05, "source_faces": 1, "view": "-x"}
{"after": 2448, "before": 2450, "decision": "split", "index": 63, "plane": [2, 0.464454145], "source_area_m2": 6.034393363539332e-05, "source_faces": 2, "view": "-x"}
{"after": 2449, "before": 2450, "decision": "add", "index": 63, "source_area_m2": 4.885871027954807e-05, "source_faces": 1, "view": "-x"}
```

Separate finish variant of `objects/abo/b07smjy2bj`. Built from own scan with independently fitted collider.


## seat-v1 (A6 fills; A8 support: fixed grid had 0/50 visual hits (<44); largest axis-aligned rectangle within the seat patch, inset 15% each side, 7×7 grid plus centre, 75/35/75 mm p90/median/centre limits, ≥44 shared hits); 64 unchanged existing pieces + 0 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 0/2 patches, 0 hulls; skipped 26 without a hit and 0 with d>80 mm. Before {'missing': 26, 'short_cells': 69, 'max_short_mm': 6.9872, 'phantom_cells': 60, 'max_phantom_mm': 115.365}; after {'missing': 26, 'short_cells': 69, 'max_short_mm': 6.9872, 'phantom_cells': 60, 'max_phantom_mm': 115.365}.

- #1 at [90, 285]: 16 cells, 2.177 cm³ deficit, no 3x3, 0 hulls.
- #2 at [106, 286]: 53 cells, 8.874 cm³ deficit, no 3x3, 0 hulls.
back: 0/11 patches, 0 hulls; skipped 998 without a hit and 0 with d>80 mm. Before {'missing': 998, 'short_cells': 1848, 'max_short_mm': 21.252, 'phantom_cells': 1220, 'max_phantom_mm': 171.7766}; after {'missing': 998, 'short_cells': 1848, 'max_short_mm': 21.252, 'phantom_cells': 1220, 'max_phantom_mm': 171.7766}.

- #1 at [17, 118]: 168 cells, 88.611 cm³ deficit, remaining budget, 0 hulls.
- #2 at [35, 118]: 168 cells, 89.211 cm³ deficit, remaining budget, 0 hulls.
- #3 at [52, 118]: 168 cells, 88.655 cm³ deficit, remaining budget, 0 hulls.
- #4 at [70, 118]: 168 cells, 89.211 cm³ deficit, remaining budget, 0 hulls.
- #5 at [124, 118]: 168 cells, 88.140 cm³ deficit, remaining budget, 0 hulls.
- #6 at [141, 118]: 168 cells, 89.211 cm³ deficit, remaining budget, 0 hulls.
- #7 at [159, 118]: 168 cells, 88.755 cm³ deficit, remaining budget, 0 hulls.
- #8 at [210, 118]: 168 cells, 89.211 cm³ deficit, remaining budget, 0 hulls.
- #9 at [227, 118]: 168 cells, 89.211 cm³ deficit, remaining budget, 0 hulls.
- #10 at [245, 118]: 168 cells, 89.211 cm³ deficit, remaining budget, 0 hulls.
- #11 at [262, 118]: 168 cells, 89.211 cm³ deficit, remaining budget, 0 hulls.


## Release checks

Final proxy: 64 convex hulls including 0 seat-v1 fills. ABO-visual-sweep-v1: 12 mm support probe swept against the scan, 20 mm release. ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

The long back is on the -X side, facing +X. On the L-shaped seat the anchored grid checks the return and the swept contact probe checks the other leg.
