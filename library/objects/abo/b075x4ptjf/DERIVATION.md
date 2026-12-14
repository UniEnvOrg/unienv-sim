# ABO B075X4PTJF: ottoman

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

64 bounded convex pieces. Connected components subdivided by 8 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 25 → 64 (budget 64). Lost through-rays and signed premature hits: 1 → 1. Baseline covered scan area 1.5486325 of 1.5487094 m²; 100.00000% of that coverage retained.

No cuts needed on this baseline.

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Flag any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also flag when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: +y late 169.34 cm² (7.817%), +x late 136.32 cm² (7.623%), -y late 133.73 cm² (6.173%).

For late hits, continue through the original flagged regions until covered or at the hull budget. Fit additional bounded hulls to connected patches of first-hit scan faces. Split on the longest axis where needed to avoid new early pixels. Each line gives the view, zero-based hull index, face count, patch area in m² and residual pixel counts for that patch trial. Only `add` inserts a hull. Very thin patches may be thickened by 0.3 mm per side.

```jsonl
{"after": 838, "before": 1065, "decision": "split", "index": 25, "plane": [0, 0.046866415], "source_area_m2": 0.015699389104829497, "source_faces": 62, "view": "+y"}
{"after": 895, "before": 1065, "decision": "add", "index": 25, "source_area_m2": 0.01122593998012565, "source_faces": 41, "view": "+y"}
{"after": 689, "before": 895, "decision": "split", "index": 26, "plane": [0, 0.046866415], "source_area_m2": 0.014624739011364511, "source_faces": 58, "view": "+y"}
{"after": 794, "before": 895, "decision": "split", "index": 26, "plane": [2, 0.342509355], "source_area_m2": 0.010101688955542773, "source_faces": 79, "view": "+y"}
{"after": 839, "before": 895, "decision": "add", "index": 26, "source_area_m2": 0.006542191408302596, "source_faces": 36, "view": "+y"}
{"after": 633, "before": 839, "decision": "split", "index": 27, "plane": [0, 0.046866415], "source_area_m2": 0.014624739011364513, "source_faces": 58, "view": "+y"}
{"after": 738, "before": 839, "decision": "split", "index": 27, "plane": [2, 0.342509355], "source_area_m2": 0.010101688955542773, "source_faces": 79, "view": "+y"}
{"after": 773, "before": 839, "decision": "add", "index": 27, "source_area_m2": 0.005947476300301792, "source_faces": 22, "view": "+y"}
{"after": 567, "before": 773, "decision": "split", "index": 28, "plane": [0, 0.046866415], "source_area_m2": 0.014624739011364513, "source_faces": 58, "view": "+y"}
{"after": 672, "before": 773, "decision": "split", "index": 28, "plane": [2, 0.342509355], "source_area_m2": 0.010101688955542773, "source_faces": 79, "view": "+y"}
{"after": 734, "before": 773, "decision": "add", "index": 28, "source_area_m2": 0.002935982054215173, "source_faces": 11, "view": "+y"}
{"after": 528, "before": 734, "decision": "split", "index": 29, "plane": [0, 0.046866415], "source_area_m2": 0.014624739011364513, "source_faces": 58, "view": "+y"}
{"after": 633, "before": 734, "decision": "split", "index": 29, "plane": [2, 0.342509355], "source_area_m2": 0.010101688955542773, "source_faces": 79, "view": "+y"}
{"after": 714, "before": 734, "decision": "add", "index": 29, "source_area_m2": 0.0021403531149944864, "source_faces": 8, "view": "+y"}
{"after": 508, "before": 714, "decision": "split", "index": 30, "plane": [0, 0.046866415], "source_area_m2": 0.014624739011364511, "source_faces": 58, "view": "+y"}
{"after": 613, "before": 714, "decision": "split", "index": 30, "plane": [2, 0.342509355], "source_area_m2": 0.010101688955542771, "source_faces": 79, "view": "+y"}
{"after": 682, "before": 714, "decision": "add", "index": 30, "source_area_m2": 0.0020060686825116303, "source_faces": 16, "view": "+y"}
{"after": 476, "before": 682, "decision": "split", "index": 31, "plane": [0, 0.046866415], "source_area_m2": 0.014624739011364515, "source_faces": 58, "view": "+y"}
{"after": 581, "before": 682, "decision": "split", "index": 31, "plane": [2, 0.342509355], "source_area_m2": 0.010101688955542774, "source_faces": 79, "view": "+y"}
{"after": 666, "before": 682, "decision": "add", "index": 31, "source_area_m2": 0.0017879980928793076, "source_faces": 10, "view": "+y"}
{"after": 460, "before": 666, "decision": "split", "index": 32, "plane": [0, 0.046866415], "source_area_m2": 0.014624739011364511, "source_faces": 58, "view": "+y"}
{"after": 565, "before": 666, "decision": "split", "index": 32, "plane": [2, 0.342509355], "source_area_m2": 0.010101688955542771, "source_faces": 79, "view": "+y"}
{"after": 652, "before": 666, "decision": "add", "index": 32, "source_area_m2": 0.0015493199383784285, "source_faces": 6, "view": "+y"}
{"after": 446, "before": 652, "decision": "split", "index": 33, "plane": [0, 0.046866415], "source_area_m2": 0.014624739011364511, "source_faces": 58, "view": "+y"}
{"after": 551, "before": 652, "decision": "split", "index": 33, "plane": [2, 0.342509355], "source_area_m2": 0.010101688955542773, "source_faces": 79, "view": "+y"}
{"after": 638, "before": 652, "decision": "add", "index": 33, "source_area_m2": 0.0015302633259550633, "source_faces": 6, "view": "+y"}
{"after": 432, "before": 638, "decision": "split", "index": 34, "plane": [0, 0.046866415], "source_area_m2": 0.014624739011364511, "source_faces": 58, "view": "+y"}
{"after": 537, "before": 638, "decision": "split", "index": 34, "plane": [2, 0.342509355], "source_area_m2": 0.010101688955542771, "source_faces": 79, "view": "+y"}
{"after": 620, "before": 638, "decision": "add", "index": 34, "source_area_m2": 0.0014663933237702357, "source_faces": 6, "view": "+y"}
{"after": 427, "before": 620, "decision": "split", "index": 35, "plane": [0, 0.046866415], "source_area_m2": 0.014624739011364511, "source_faces": 58, "view": "+y"}
{"after": 519, "before": 620, "decision": "split", "index": 35, "plane": [2, 0.342509355], "source_area_m2": 0.01010168895554277, "source_faces": 79, "view": "+y"}
{"after": 597, "before": 620, "decision": "add", "index": 35, "source_area_m2": 0.001458684517838175, "source_faces": 12, "view": "+y"}
{"after": 404, "before": 597, "decision": "split", "index": 36, "plane": [0, 0.046866415], "source_area_m2": 0.014624739011364511, "source_faces": 58, "view": "+y"}
{"after": 510, "before": 597, "decision": "split", "index": 36, "plane": [2, 0.342509355], "source_area_m2": 0.010101688955542771, "source_faces": 79, "view": "+y"}
{"after": 562, "before": 597, "decision": "add", "index": 36, "source_area_m2": 0.0013639143141372882, "source_faces": 14, "view": "+y"}
{"after": 369, "before": 562, "decision": "split", "index": 37, "plane": [0, 0.046866415], "source_area_m2": 0.014624739011364511, "source_faces": 58, "view": "+y"}
{"after": 475, "before": 562, "decision": "split", "index": 37, "plane": [2, 0.342509355], "source_area_m2": 0.010101688955542771, "source_faces": 79, "view": "+y"}
{"after": 556, "before": 562, "decision": "add", "index": 37, "source_area_m2": 0.0013174858300292207, "source_faces": 6, "view": "+y"}
{"after": 363, "before": 556, "decision": "split", "index": 38, "plane": [0, 0.046866415], "source_area_m2": 0.014624739011364513, "source_faces": 58, "view": "+y"}
{"after": 469, "before": 556, "decision": "split", "index": 38, "plane": [2, 0.342509355], "source_area_m2": 0.010101688955542774, "source_faces": 79, "view": "+y"}
{"after": 550, "before": 556, "decision": "split", "index": 38, "plane": [0, 0.05426923], "source_area_m2": 0.001300150617320396, "source_faces": 5, "view": "+y"}
{"after": 546, "before": 556, "decision": "add", "index": 38, "source_area_m2": 0.0010263994291181077, "source_faces": 4, "view": "+y"}
{"after": 353, "before": 546, "decision": "split", "index": 39, "plane": [0, 0.046866415], "source_area_m2": 0.014624739011364513, "source_faces": 58, "view": "+y"}
{"after": 459, "before": 546, "decision": "split", "index": 39, "plane": [2, 0.342509355], "source_area_m2": 0.010101688955542771, "source_faces": 79, "view": "+y"}
{"after": 540, "before": 546, "decision": "split", "index": 39, "plane": [0, 0.05426923], "source_area_m2": 0.001300150617320396, "source_faces": 5, "view": "+y"}
{"after": 539, "before": 546, "decision": "add", "index": 39, "source_area_m2": 0.0009119384884784437, "source_faces": 6, "view": "+y"}
{"after": 346, "before": 539, "decision": "split", "index": 40, "plane": [0, 0.046866415], "source_area_m2": 0.014624739011364511, "source_faces": 58, "view": "+y"}
{"after": 452, "before": 539, "decision": "split", "index": 40, "plane": [2, 0.342509355], "source_area_m2": 0.010101688955542774, "source_faces": 79, "view": "+y"}
{"after": 533, "before": 539, "decision": "split", "index": 40, "plane": [0, 0.05426923], "source_area_m2": 0.001300150617320396, "source_faces": 5, "view": "+y"}
{"after": 528, "before": 539, "decision": "add", "index": 40, "source_area_m2": 0.000873270764751485, "source_faces": 9, "view": "+y"}
{"after": 335, "before": 528, "decision": "split", "index": 41, "plane": [0, 0.046866415], "source_area_m2": 0.014624739011364513, "source_faces": 58, "view": "+y"}
{"after": 441, "before": 528, "decision": "split", "index": 41, "plane": [2, 0.342509355], "source_area_m2": 0.010101688955542773, "source_faces": 79, "view": "+y"}
{"after": 522, "before": 528, "decision": "split", "index": 41, "plane": [0, 0.05426923], "source_area_m2": 0.001300150617320396, "source_faces": 5, "view": "+y"}
{"after": 524, "before": 528, "decision": "add", "index": 41, "source_area_m2": 0.000785806145329546, "source_faces": 4, "view": "+y"}
{"after": 331, "before": 524, "decision": "split", "index": 42, "plane": [0, 0.046866415], "source_area_m2": 0.014624739011364511, "source_faces": 58, "view": "+y"}
{"after": 437, "before": 524, "decision": "split", "index": 42, "plane": [2, 0.342509355], "source_area_m2": 0.010101688955542773, "source_faces": 79, "view": "+y"}
{"after": 518, "before": 524, "decision": "split", "index": 42, "plane": [0, 0.05426923], "source_area_m2": 0.001300150617320396, "source_faces": 5, "view": "+y"}
{"after": 514, "before": 524, "decision": "add", "index": 42, "source_area_m2": 0.0006810279489070875, "source_faces": 3, "view": "+y"}
{"after": 323, "before": 514, "decision": "split", "index": 43, "plane": [0, 0.046866415], "source_area_m2": 0.014624739011364513, "source_faces": 58, "view": "+y"}
{"after": 427, "before": 514, "decision": "split", "index": 43, "plane": [2, 0.342509355], "source_area_m2": 0.010101688955542773, "source_faces": 79, "view": "+y"}
{"after": 508, "before": 514, "decision": "split", "index": 43, "plane": [0, 0.05426923], "source_area_m2": 0.001300150617320396, "source_faces": 5, "view": "+y"}
{"after": 511, "before": 514, "decision": "add", "index": 43, "source_area_m2": 0.0006758044942837675, "source_faces": 3, "view": "+y"}
{"after": 320, "before": 511, "decision": "split", "index": 44, "plane": [0, 0.046866415], "source_area_m2": 0.014624739011364511, "source_faces": 58, "view": "+y"}
{"after": 424, "before": 511, "decision": "split", "index": 44, "plane": [2, 0.342509355], "source_area_m2": 0.010101688955542773, "source_faces": 79, "view": "+y"}
{"after": 505, "before": 511, "decision": "split", "index": 44, "plane": [0, 0.05426923], "source_area_m2": 0.001300150617320396, "source_faces": 5, "view": "+y"}
{"after": 503, "before": 511, "decision": "add", "index": 44, "source_area_m2": 0.0006557136321270894, "source_faces": 6, "view": "+y"}
{"after": 312, "before": 503, "decision": "split", "index": 45, "plane": [0, 0.046866415], "source_area_m2": 0.014624739011364513, "source_faces": 58, "view": "+y"}
{"after": 416, "before": 503, "decision": "split", "index": 45, "plane": [2, 0.342509355], "source_area_m2": 0.010101688955542771, "source_faces": 79, "view": "+y"}
{"after": 497, "before": 503, "decision": "split", "index": 45, "plane": [0, 0.05426923], "source_area_m2": 0.001300150617320396, "source_faces": 5, "view": "+y"}
{"after": 499, "before": 503, "decision": "add", "index": 45, "source_area_m2": 0.0006082252807853498, "source_faces": 3, "view": "+y"}
{"after": 308, "before": 499, "decision": "split", "index": 46, "plane": [0, 0.046866415], "source_area_m2": 0.014624739011364513, "source_faces": 58, "view": "+y"}
{"after": 412, "before": 499, "decision": "split", "index": 46, "plane": [2, 0.342509355], "source_area_m2": 0.010101688955542773, "source_faces": 79, "view": "+y"}
{"after": 493, "before": 499, "decision": "split", "index": 46, "plane": [0, 0.05426923], "source_area_m2": 0.001300150617320396, "source_faces": 5, "view": "+y"}
{"after": 496, "before": 499, "decision": "add", "index": 46, "source_area_m2": 0.000591826268156801, "source_faces": 3, "view": "+y"}
{"after": 305, "before": 496, "decision": "split", "index": 47, "plane": [0, 0.046866415], "source_area_m2": 0.01462473901136451, "source_faces": 58, "view": "+y"}
{"after": 409, "before": 496, "decision": "split", "index": 47, "plane": [2, 0.342509355], "source_area_m2": 0.010101688955542774, "source_faces": 79, "view": "+y"}
{"after": 490, "before": 496, "decision": "split", "index": 47, "plane": [0, 0.05426923], "source_area_m2": 0.001300150617320396, "source_faces": 5, "view": "+y"}
{"after": 490, "before": 496, "decision": "add", "index": 47, "source_area_m2": 0.0005449825591073351, "source_faces": 6, "view": "+y"}
{"after": 299, "before": 490, "decision": "split", "index": 48, "plane": [0, 0.046866415], "source_area_m2": 0.014624739011364513, "source_faces": 58, "view": "+y"}
{"after": 403, "before": 490, "decision": "split", "index": 48, "plane": [2, 0.342509355], "source_area_m2": 0.010101688955542773, "source_faces": 79, "view": "+y"}
{"after": 484, "before": 490, "decision": "split", "index": 48, "plane": [0, 0.05426923], "source_area_m2": 0.001300150617320396, "source_faces": 5, "view": "+y"}
{"after": 487, "before": 490, "decision": "add", "index": 48, "source_area_m2": 0.0005435719242427343, "source_faces": 3, "view": "+y"}
{"after": 296, "before": 487, "decision": "split", "index": 49, "plane": [0, 0.046866415], "source_area_m2": 0.014624739011364515, "source_faces": 58, "view": "+y"}
{"after": 400, "before": 487, "decision": "split", "index": 49, "plane": [2, 0.342509355], "source_area_m2": 0.010101688955542774, "source_faces": 79, "view": "+y"}
{"after": 481, "before": 487, "decision": "split", "index": 49, "plane": [0, 0.05426923], "source_area_m2": 0.001300150617320396, "source_faces": 5, "view": "+y"}
{"after": 481, "before": 487, "decision": "add", "index": 49, "source_area_m2": 0.0005098528732249967, "source_faces": 2, "view": "+y"}
{"after": 290, "before": 481, "decision": "split", "index": 50, "plane": [0, 0.046866415], "source_area_m2": 0.014624739011364513, "source_faces": 58, "view": "+y"}
{"after": 394, "before": 481, "decision": "split", "index": 50, "plane": [2, 0.342509355], "source_area_m2": 0.010101688955542771, "source_faces": 79, "view": "+y"}
{"after": 475, "before": 481, "decision": "split", "index": 50, "plane": [0, 0.05426923], "source_area_m2": 0.001300150617320396, "source_faces": 5, "view": "+y"}
{"after": 478, "before": 481, "decision": "add", "index": 50, "source_area_m2": 0.0004920953432566991, "source_faces": 2, "view": "+y"}
{"after": 287, "before": 478, "decision": "split", "index": 51, "plane": [0, 0.046866415], "source_area_m2": 0.014624739011364513, "source_faces": 58, "view": "+y"}
{"after": 391, "before": 478, "decision": "split", "index": 51, "plane": [2, 0.342509355], "source_area_m2": 0.010101688955542771, "source_faces": 79, "view": "+y"}
{"after": 472, "before": 478, "decision": "split", "index": 51, "plane": [0, 0.05426923], "source_area_m2": 0.001300150617320396, "source_faces": 5, "view": "+y"}
{"after": 475, "before": 478, "decision": "add", "index": 51, "source_area_m2": 0.00048367195560350114, "source_faces": 2, "view": "+y"}
{"after": 284, "before": 475, "decision": "split", "index": 52, "plane": [0, 0.046866415], "source_area_m2": 0.014624739011364511, "source_faces": 58, "view": "+y"}
{"after": 388, "before": 475, "decision": "split", "index": 52, "plane": [2, 0.342509355], "source_area_m2": 0.010101688955542773, "source_faces": 79, "view": "+y"}
{"after": 469, "before": 475, "decision": "split", "index": 52, "plane": [0, 0.05426923], "source_area_m2": 0.001300150617320396, "source_faces": 5, "view": "+y"}
{"after": 472, "before": 475, "decision": "add", "index": 52, "source_area_m2": 0.00046888867399324976, "source_faces": 2, "view": "+y"}
{"after": 281, "before": 472, "decision": "split", "index": 53, "plane": [0, 0.046866415], "source_area_m2": 0.014624739011364511, "source_faces": 58, "view": "+y"}
{"after": 385, "before": 472, "decision": "split", "index": 53, "plane": [2, 0.342509355], "source_area_m2": 0.010101688955542773, "source_faces": 79, "view": "+y"}
{"after": 466, "before": 472, "decision": "split", "index": 53, "plane": [0, 0.05426923], "source_area_m2": 0.001300150617320396, "source_faces": 5, "view": "+y"}
{"after": 469, "before": 472, "decision": "add", "index": 53, "source_area_m2": 0.00046018749568326617, "source_faces": 3, "view": "+y"}
{"after": 278, "before": 469, "decision": "split", "index": 54, "plane": [0, 0.046866415], "source_area_m2": 0.014624739011364511, "source_faces": 58, "view": "+y"}
{"after": 382, "before": 469, "decision": "split", "index": 54, "plane": [2, 0.342509355], "source_area_m2": 0.010101688955542773, "source_faces": 79, "view": "+y"}
{"after": 463, "before": 469, "decision": "split", "index": 54, "plane": [0, 0.05426923], "source_area_m2": 0.001300150617320396, "source_faces": 5, "view": "+y"}
{"after": 467, "before": 469, "decision": "add", "index": 54, "source_area_m2": 0.00039527917194717027, "source_faces": 2, "view": "+y"}
{"after": 276, "before": 467, "decision": "split", "index": 55, "plane": [0, 0.046866415], "source_area_m2": 0.014624739011364511, "source_faces": 58, "view": "+y"}
{"after": 380, "before": 467, "decision": "split", "index": 55, "plane": [2, 0.342509355], "source_area_m2": 0.010101688955542773, "source_faces": 79, "view": "+y"}
{"after": 461, "before": 467, "decision": "split", "index": 55, "plane": [0, 0.05426923], "source_area_m2": 0.001300150617320396, "source_faces": 5, "view": "+y"}
{"after": 465, "before": 467, "decision": "add", "index": 55, "source_area_m2": 0.00038727619683927457, "source_faces": 2, "view": "+y"}
{"after": 274, "before": 465, "decision": "split", "index": 56, "plane": [0, 0.046866415], "source_area_m2": 0.014624739011364511, "source_faces": 58, "view": "+y"}
{"after": 378, "before": 465, "decision": "split", "index": 56, "plane": [2, 0.342509355], "source_area_m2": 0.010101688955542771, "source_faces": 79, "view": "+y"}
{"after": 459, "before": 465, "decision": "split", "index": 56, "plane": [0, 0.05426923], "source_area_m2": 0.001300150617320396, "source_faces": 5, "view": "+y"}
{"after": 463, "before": 465, "decision": "add", "index": 56, "source_area_m2": 0.00037285073104082, "source_faces": 2, "view": "+y"}
{"after": 272, "before": 463, "decision": "split", "index": 57, "plane": [0, 0.046866415], "source_area_m2": 0.014624739011364511, "source_faces": 58, "view": "+y"}
{"after": 376, "before": 463, "decision": "split", "index": 57, "plane": [2, 0.342509355], "source_area_m2": 0.01010168895554277, "source_faces": 79, "view": "+y"}
{"after": 457, "before": 463, "decision": "split", "index": 57, "plane": [0, 0.05426923], "source_area_m2": 0.001300150617320396, "source_faces": 5, "view": "+y"}
{"after": 460, "before": 463, "decision": "add", "index": 57, "source_area_m2": 0.0003638704301640795, "source_faces": 2, "view": "+y"}
{"after": 269, "before": 460, "decision": "split", "index": 58, "plane": [0, 0.046866415], "source_area_m2": 0.014624739011364513, "source_faces": 58, "view": "+y"}
{"after": 373, "before": 460, "decision": "split", "index": 58, "plane": [2, 0.342509355], "source_area_m2": 0.010101688955542773, "source_faces": 79, "view": "+y"}
{"after": 454, "before": 460, "decision": "split", "index": 58, "plane": [0, 0.05426923], "source_area_m2": 0.001300150617320396, "source_faces": 5, "view": "+y"}
{"after": 458, "before": 460, "decision": "add", "index": 58, "source_area_m2": 0.000360658340192087, "source_faces": 2, "view": "+y"}
{"after": 267, "before": 458, "decision": "split", "index": 59, "plane": [0, 0.046866415], "source_area_m2": 0.014624739011364513, "source_faces": 58, "view": "+y"}
{"after": 371, "before": 458, "decision": "split", "index": 59, "plane": [2, 0.342509355], "source_area_m2": 0.01010168895554277, "source_faces": 79, "view": "+y"}
{"after": 452, "before": 458, "decision": "split", "index": 59, "plane": [0, 0.05426923], "source_area_m2": 0.001300150617320396, "source_faces": 5, "view": "+y"}
{"after": 454, "before": 458, "decision": "add", "index": 59, "source_area_m2": 0.0003320966282469547, "source_faces": 2, "view": "+y"}
{"after": 263, "before": 454, "decision": "split", "index": 60, "plane": [0, 0.046866415], "source_area_m2": 0.014624739011364515, "source_faces": 58, "view": "+y"}
{"after": 367, "before": 454, "decision": "split", "index": 60, "plane": [2, 0.342509355], "source_area_m2": 0.010101688955542773, "source_faces": 79, "view": "+y"}
{"after": 448, "before": 454, "decision": "split", "index": 60, "plane": [0, 0.05426923], "source_area_m2": 0.001300150617320396, "source_faces": 5, "view": "+y"}
{"after": 452, "before": 454, "decision": "add", "index": 60, "source_area_m2": 0.00033123086934517605, "source_faces": 2, "view": "+y"}
{"after": 261, "before": 452, "decision": "split", "index": 61, "plane": [0, 0.046866415], "source_area_m2": 0.014624739011364515, "source_faces": 58, "view": "+y"}
{"after": 365, "before": 452, "decision": "split", "index": 61, "plane": [2, 0.342509355], "source_area_m2": 0.010101688955542771, "source_faces": 79, "view": "+y"}
{"after": 446, "before": 452, "decision": "split", "index": 61, "plane": [0, 0.05426923], "source_area_m2": 0.001300150617320396, "source_faces": 5, "view": "+y"}
{"after": 449, "before": 452, "decision": "add", "index": 61, "source_area_m2": 0.00032817919827479193, "source_faces": 2, "view": "+y"}
{"after": 258, "before": 449, "decision": "split", "index": 62, "plane": [0, 0.046866415], "source_area_m2": 0.014624739011364513, "source_faces": 58, "view": "+y"}
{"after": 362, "before": 449, "decision": "split", "index": 62, "plane": [2, 0.342509355], "source_area_m2": 0.010101688955542771, "source_faces": 79, "view": "+y"}
{"after": 443, "before": 449, "decision": "split", "index": 62, "plane": [0, 0.05426923], "source_area_m2": 0.001300150617320396, "source_faces": 5, "view": "+y"}
{"after": 447, "before": 449, "decision": "add", "index": 62, "source_area_m2": 0.0003112387491776583, "source_faces": 2, "view": "+y"}
{"after": 256, "before": 447, "decision": "split", "index": 63, "plane": [0, 0.046866415], "source_area_m2": 0.014624739011364513, "source_faces": 58, "view": "+y"}
{"after": 360, "before": 447, "decision": "split", "index": 63, "plane": [2, 0.342509355], "source_area_m2": 0.010101688955542771, "source_faces": 79, "view": "+y"}
{"after": 441, "before": 447, "decision": "split", "index": 63, "plane": [0, 0.05426923], "source_area_m2": 0.001300150617320396, "source_faces": 5, "view": "+y"}
{"after": 445, "before": 447, "decision": "add", "index": 63, "source_area_m2": 0.000272072389758955, "source_faces": 2, "view": "+y"}
```


## seat-v1/A6 deficit fills; 64 unchanged existing pieces + 0 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) only, slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 0/5 patches, 0 hulls; skipped 78 without a hit and 54 with d>80 mm. Before {'missing': 78, 'short_cells': 8955, 'max_short_mm': 174.1537, 'phantom_cells': 0, 'max_phantom_mm': 0.4341}; after {'missing': 78, 'short_cells': 8955, 'max_short_mm': 174.1537, 'phantom_cells': 0, 'max_phantom_mm': 0.4341}.

- #1 at [37, 2]: 8895 cells, 1891.029 cm³ deficit, remaining budget, 0 hulls.
- #2 at [37, 89]: 1 cells, 0.112 cm³ deficit, no 3x3, 0 hulls.
- #3 at [85, 86]: 3 cells, 0.614 cm³ deficit, no 3x3, 0 hulls.
- #4 at [130, 119]: 1 cells, 0.678 cm³ deficit, no 3x3, 0 hulls.
- #5 at [138, 9]: 1 cells, 0.101 cm³ deficit, no 3x3, 0 hulls.


## Native scan

Listing and native scan geometry. Decomposition diagnostics only, before any seat fills: budget, 1 residual horizontal events. Final proxy: 64 convex pieces. No motion or articulation claimed.
