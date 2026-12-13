# ABO B07HPC5SQ2: accent chair

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

20 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 13 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 7 → 20 (budget 64). Lost through-rays and signed premature hits: 74 → 12. Baseline covered scan area 3.0347039 of 3.0347039 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,1,1,5,5,1,-0.131379718,74,70,keep
fine0,1,0,4,4,1,-0.131379718,70,62,keep
fine0,4,1,7,8,2,0.018673348500000003,62,61,keep
fine0,4,0,5,10,2,0.018673348500000003,61,59,keep
fine0,9,1,9,12,2,0.037346697000000005,59,56,keep
fine0,9,0,6,14,2,0.037346697000000005,56,50,keep
fine0,34,1,11,16,2,0.0933667425,50,49,keep
fine0,34,0,7,18,2,0.0933667425,49,46,keep
fine0,41,1,13,20,1,0.19706957699999997,46,45,keep
fine0,41,0,8,22,1,0.19706957699999997,45,44,keep
fine0,127,1,14,23,2,0.3547936215,44,36,keep
fine0,127,0,8,25,2,0.3547936215,36,20,keep
fine0,137,1,16,28,1,0.06568985899999998,20,12,keep
```

## Depth clearance

ABO-depth6-v1: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view.
