# ABO B07BZPL164: navy office chair

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

38 bounded convex pieces. Connected components subdivided by 15 axis-aligned cuts chosen to reduce excess hull volume; then 16 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 22 → 38 (budget 64). Lost through-rays and signed premature hits: 127 → 17. Baseline covered scan area 1.7425931 of 1.7425931 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse0,37,span,7,7,1,0.20066004350000002,127,129,no_gain
fine1,148,1,7,7,0,-0.12466088000000003,127,124,keep
coarse0,37,span,8,23,1,0.20066004350000002,124,119,keep
fine1,156,span,8,24,2,0.49016726,119,102,keep
fine1,163,span,9,27,0,-0.062330440000000015,102,87,keep
fine1,165,span,10,29,0,0.062330439999999994,87,72,keep
fine1,149,1,12,25,2,0.46885563999999996,72,45,keep
fine1,166,span,11,31,2,0.51147888,45,43,keep
fine1,173,0,12,35,2,0.5327905000000001,43,43,no_gain
fine1,180,0,12,35,2,0.55410212,43,43,no_gain
fine1,187,0,12,35,2,0.57541374,43,43,no_gain
fine1,194,0,12,35,2,0.59672536,43,40,keep
coarse0,37,span,7,22,1,0.20066004350000002,40,39,keep
fine1,154,0,7,38,2,0.49016726,39,37,keep
fine1,161,0,8,41,2,0.51147888,37,36,keep
fine1,168,0,9,43,2,0.5327905000000001,36,36,no_gain
fine1,175,0,9,43,2,0.55410212,36,35,keep
fine1,194,0,17,37,0,0.12466087999999999,35,27,keep
fine1,182,0,10,45,2,0.57541374,27,25,keep
fine1,173,0,17,36,0,0.12466087999999999,25,22,keep
fine1,165,0,22,33,0,0.062330439999999994,22,17,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Multi-material input: omitted explicit unit base-colour factors before atlas packing (glTF default preserved); original GLB used for the source digest.

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b07bz8lj52`. Separate package, not an alias.
