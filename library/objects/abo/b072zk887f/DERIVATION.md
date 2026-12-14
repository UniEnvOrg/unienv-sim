# ABO B072ZK887F: amazon brand – rivet meeks round side table with fabric storage basket, walnut and grey

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

42 bounded convex pieces. Connected components subdivided by 4 axis-aligned cuts chosen to reduce excess hull volume; then 21 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 21 → 42 (budget 64). Lost through-rays and signed premature hits: 251 → 50. Baseline covered scan area 1.2087069 of 1.2087069 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,14,0,10,10,2,0.046738475249999994,251,246,keep
fine0,27,1,7,7,2,0.062317967,246,240,keep
fine0,28,1,12,22,2,0.07789745875,240,236,keep
fine0,35,1,13,26,2,0.09347695049999999,236,234,keep
fine0,41,1,8,24,2,0.09347695049999999,234,231,keep
fine0,42,1,15,28,2,0.10905644224999998,231,229,keep
fine0,48,1,9,30,2,0.10905644224999998,229,226,keep
fine0,161,0,17,32,2,0.37390780199999996,226,184,keep
fine0,166,0,10,34,2,0.37390780199999996,184,138,keep
fine0,195,0,11,38,2,0.43622576899999993,138,131,keep
fine0,189,0,20,36,2,0.43622576899999993,131,121,keep
fine0,202,0,27,16,2,0.45180526074999994,121,112,keep
fine0,196,0,30,18,2,0.45180526074999994,112,100,keep
fine0,216,0,12,40,2,0.4829642442499999,100,94,keep
fine0,210,0,22,42,2,0.4829642442499999,94,86,keep
fine0,27,0,24,11,2,0.062317967,86,79,keep
fine0,21,0,27,13,2,0.062317967,79,71,keep
fine0,230,0,32,44,2,0.51412322775,71,67,keep
fine0,224,0,36,46,2,0.51412322775,67,61,keep
fine0,230,0,13,48,2,0.51412322775,61,56,keep
fine0,224,0,24,50,2,0.51412322775,56,50,keep
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Separate variant of `objects/abo/b0792hcfjr`. Built from own scan with independently fitted collider.

## Release ray checks

ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.
