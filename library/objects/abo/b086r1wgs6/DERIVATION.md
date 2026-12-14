# ABO B086R1WGS6: beige upholstered recliner

The raised back is on the +Y side of the upright scan; rotated +90 degrees about Z to move the back to -X and face +X. Native size retained. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

57 bounded convex pieces. Connected components subdivided by 5 axis-aligned cuts chosen to reduce excess hull volume; then 9 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 57 (budget 64). Lost through-rays and signed premature hits: 7 → 7. Baseline covered scan area 7.5589710 of 7.7393975 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
depth-z,7415,early,13,13,0,0.04399273474103593,13953,13953,no_gain
depth-z,7423,early,13,13,0,0.07598745091633463,13953,13953,no_gain
depth-z,7414,early,13,13,0,0.039993395219123484,13953,13953,no_gain
depth-z,7424,early,13,13,0,0.07998679043824708,13953,13953,no_gain
depth-z,7413,early,13,13,0,0.03599405569721115,13953,13953,no_gain
depth-z,7676,early,13,13,0,0.0839861299601593,13953,13952,keep
depth-z,26668,early,13,48,1,0.013936292524271865,13952,13948,keep
depth-z,26783,early,15,49,1,0.013936292524271865,13949,13788,keep
depth-z,7674,early,8,8,0,0.07598745091633463,13788,11817,keep
depth-z,26668,early,8,54,1,0.013936292524271865,11817,10997,keep
depth-z,10636,early,15,50,0,-0.12397952517928285,10997,10220,keep
depth-z,34995,early,6,6,1,0.14533562203883493,10220,10220,no_gain
depth-z,35246,early,6,6,1,0.14931741990291264,10220,10220,no_gain
depth-z,35497,early,6,6,1,0.15329921776699035,10220,10220,no_gain
depth-z,35748,early,6,6,1,0.15728101563106794,10220,10220,no_gain
depth-z,35999,early,6,6,1,0.16126281349514565,10220,10220,no_gain
depth-z,36250,early,6,6,1,0.16524461135922336,10220,10220,no_gain
depth-z,36502,early,6,6,1,0.16922640922330096,10220,10220,no_gain
depth-z,36754,early,6,6,1,0.17320820708737866,10220,10220,no_gain
depth-z,37006,early,6,6,1,0.17719000495145626,10220,10220,no_gain
depth-z,37259,early,6,6,1,0.18117180281553397,10220,10220,no_gain
depth-z,37511,early,6,6,1,0.18515360067961167,10220,10220,no_gain
depth-z,37763,early,6,6,1,0.18913539854368938,10220,10220,no_gain
depth-z,38015,early,6,6,1,0.19311719640776698,10220,10220,no_gain
depth-z,38267,early,6,6,1,0.19709899427184469,10220,10220,no_gain
depth-z,38519,early,6,6,1,0.20108079213592228,10220,10220,no_gain
depth-z,38772,early,6,6,1,0.20506259,10220,10220,no_gain
depth-z,39024,early,6,6,1,0.20904438786407759,10220,10220,no_gain
depth-z,39276,early,6,6,1,0.2130261857281553,10220,10220,no_gain
depth-z,39528,early,6,6,1,0.2170079835922331,10220,10220,no_gain
depth-z,39780,early,6,6,1,0.2209897814563107,10220,10220,no_gain
depth-z,16710,early,6,6,1,-0.14533562203883482,10220,10220,no_gain
depth-z,16459,early,6,6,1,-0.14931741990291253,10220,10220,no_gain
depth-z,16208,early,6,6,1,-0.15329921776699018,10220,10220,no_gain
depth-z,15957,early,6,6,1,-0.1572810156310679,10220,10220,no_gain
depth-z,15706,early,6,6,1,-0.1612628134951455,10220,10220,no_gain
depth-z,15455,early,6,6,1,-0.1652446113592232,10220,10220,no_gain
depth-z,15204,early,6,6,1,-0.16922640922330084,10220,10220,no_gain
depth-z,14953,early,6,6,1,-0.17320820708737852,10220,10220,no_gain
depth-z,14702,early,6,6,1,-0.1771900049514562,10220,10220,no_gain
depth-z,14451,early,6,6,1,-0.18117180281553386,10220,10220,no_gain
depth-z,14200,early,6,6,1,-0.18515360067961154,10220,10220,no_gain
depth-z,13911,early,6,6,1,-0.1891353985436892,10220,10220,no_gain
depth-z,13660,early,6,6,1,-0.19311719640776687,10220,10220,no_gain
depth-z,13409,early,6,6,1,-0.19709899427184452,10220,10220,no_gain
depth-z,13158,early,6,6,1,-0.2010807921359222,10220,10220,no_gain
depth-z,12907,early,6,6,1,-0.2050625899999999,10220,10220,no_gain
depth-z,12656,early,6,6,1,-0.20904438786407753,10220,10220,no_gain
depth-z,12405,early,6,6,1,-0.21302618572815524,10220,10220,no_gain
depth-z,12154,early,6,6,1,-0.2170079835922329,10220,10220,no_gain
depth-z,11903,early,6,6,1,-0.22098978145631057,10220,10220,no_gain
depth-z,33980,early,17,51,0,-0.11998018565737045,10220,9132,keep
depth-z,14162,early,8,56,0,-0.07598745091633469,9132,8162,keep
depth-z,15490,early,20,52,1,-0.1652446113592232,8162,7189,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: -z early 2220.84 cm² (29.549%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.




## seat-v1/A6 calibration only; 57 unchanged existing pieces + 7 deficit fills, ≤64 hulls. 5 mm grid; probe closing r=12 mm. Seat (+Z) and back (+X), slope <60°, anchored deficits >4 mm and ≤80 mm with a 3×3 core, ranked by integrated deficit; up to 2 mm overlap capped at total thickness 80 mm, 4 mm tile tolerance both ways, ≤52 vertices. Arms and base unchanged. No physical mass or support foot adjustment for fixed assets.

seat: 2/20 patches, 2 hulls; skipped 0 without a hit and 1 with d>80 mm. Before {'missing': 0, 'short_cells': 5014, 'max_short_mm': 80.4073, 'phantom_cells': 172, 'max_phantom_mm': 6.8691}; after {'missing': 0, 'short_cells': 775, 'max_short_mm': 80.4073, 'phantom_cells': 172, 'max_phantom_mm': 6.8691}.

- #1 at [73, 30]: 32 cells, 14.758 cm³ deficit, remaining budget, 0 hulls.
- #2 at [75, 131]: 19 cells, 4.284 cm³ deficit, no 3x3, 0 hulls.
- #3 at [79, 126]: 1 cells, 1.304 cm³ deficit, no 3x3, 0 hulls.
- #4 at [83, 37]: 3649 cells, 546.212 cm³ deficit, accepted, 1 hulls.
- #5 at [85, 130]: 6 cells, 1.052 cm³ deficit, no 3x3, 0 hulls.
- #6 at [88, 33]: 4 cells, 0.720 cm³ deficit, no 3x3, 0 hulls.
- #7 at [92, 130]: 7 cells, 1.071 cm³ deficit, no 3x3, 0 hulls.
- #8 at [103, 129]: 1 cells, 0.287 cm³ deficit, no 3x3, 0 hulls.
- #9 at [119, 126]: 7 cells, 0.749 cm³ deficit, no 3x3, 0 hulls.
- #10 at [125, 37]: 2 cells, 0.212 cm³ deficit, no 3x3, 0 hulls.
- #11 at [126, 127]: 1 cells, 0.143 cm³ deficit, no 3x3, 0 hulls.
- #12 at [127, 36]: 1 cells, 0.139 cm³ deficit, no 3x3, 0 hulls.
- #13 at [147, 39]: 55 cells, 5.840 cm³ deficit, remaining budget, 0 hulls.
- #14 at [170, 131]: 1 cells, 0.118 cm³ deficit, no 3x3, 0 hulls.
- #15 at [173, 31]: 1 cells, 0.117 cm³ deficit, no 3x3, 0 hulls.
- #16 at [174, 105]: 10 cells, 1.074 cm³ deficit, no 3x3, 0 hulls.
- #17 at [177, 18]: 604 cells, 91.226 cm³ deficit, remaining budget, 0 hulls.
- #18 at [181, 138]: 1 cells, 0.102 cm³ deficit, no 3x3, 0 hulls.
- #19 at [181, 74]: 590 cells, 94.803 cm³ deficit, accepted, 1 hulls.
- #20 at [197, 90]: 21 cells, 2.892 cm³ deficit, no 3x3, 0 hulls.
back: 2/4 patches, 5 hulls; skipped 0 without a hit and 0 with d>80 mm. Before {'missing': 0, 'short_cells': 3772, 'max_short_mm': 47.2711, 'phantom_cells': 146, 'max_phantom_mm': 16.7405}; after {'missing': 0, 'short_cells': 36, 'max_short_mm': 13.8162, 'phantom_cells': 146, 'max_phantom_mm': 16.7405}.

- #1 at [24, 154]: 1500 cells, 356.692 cm³ deficit, accepted, 2 hulls.
- #2 at [24, 157]: 34 cells, 4.324 cm³ deficit, remaining budget, 0 hulls.
- #3 at [70, 155]: 2237 cells, 514.163 cm³ deficit, accepted, 3 hulls.
- #4 at [137, 197]: 1 cells, 0.345 cm³ deficit, no 3x3, 0 hulls.

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b07p5lnmms`. Separate package, not an alias.
