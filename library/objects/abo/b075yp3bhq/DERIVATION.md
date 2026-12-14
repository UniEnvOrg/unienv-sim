# ABO B075YP3BHQ: grey bar stool

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

27 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 11 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 16 → 27 (budget 64). Lost through-rays and signed premature hits: 152 → 9. Baseline covered scan area 1.4859025 of 1.4859025 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,210,span,0,0,1,-0.14984608800000002,152,139,keep
fine0,211,span,1,17,1,-0.09989739200000002,139,139,no_gain
fine0,212,span,1,17,1,-0.04994869600000001,139,132,keep
fine0,213,span,2,19,2,0.7476097795,132,90,keep
fine0,210,1,18,15,1,-0.14984608800000002,90,80,keep
fine0,210,0,17,14,1,-0.14984608800000002,80,75,keep
fine0,211,1,20,23,1,-0.09989739200000002,75,65,keep
fine0,211,0,18,25,1,-0.09989739200000002,65,60,keep
fine0,212,1,22,27,1,-0.04994869600000001,60,54,keep
fine0,212,0,19,29,1,-0.04994869600000001,54,51,keep
fine0,213,1,24,31,2,0.7476097795,51,23,keep
fine0,213,0,20,33,2,0.7476097795,23,9,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b075ymy1s1`. Separate package, not an alias.
