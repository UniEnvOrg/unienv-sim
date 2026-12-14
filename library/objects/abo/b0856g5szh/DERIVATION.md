# ABO B0856G5SZH: black bar stool

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

53 bounded convex pieces. Connected components subdivided by 33 axis-aligned cuts chosen to reduce excess hull volume; then 5 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 53 (budget 64). Lost through-rays and signed premature hits: 36 → 29. Baseline covered scan area 1.0736326 of 1.0736335 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine1,248,span,7,7,2,0.9404332289999999,36,35,keep
fine1,217,span,6,6,0,-0.16081718999999997,35,34,keep
fine1,220,0,34,32,0,0.0,34,34,no_gain
fine1,215,0,35,33,2,0.80981750275,34,34,no_gain
fine1,229,0,35,33,2,0.86206379325,34,34,no_gain
fine1,211,0,29,27,2,0.80981750275,34,34,no_gain
fine1,225,0,29,27,2,0.86206379325,34,34,no_gain
fine1,199,0,0,0,0,0.0,34,34,no_gain
fine1,217,0,7,51,2,0.835940648,34,32,keep
fine1,223,0,11,8,0,0.16081718999999997,32,32,no_gain
fine1,262,0,10,49,2,0.9926795195,32,32,no_gain
fine1,245,0,49,46,0,-0.16081718999999997,32,32,no_gain
fine1,251,0,43,40,0,0.16081718999999997,32,32,no_gain
fine1,231,0,8,53,2,0.8881869385000001,32,30,keep
coarse0,48,span,1,1,1,0.11236854299999999,30,29,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b0856fps6r`. Separate package, not an alias.
