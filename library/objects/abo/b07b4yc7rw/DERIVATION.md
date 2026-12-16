# ABO B07B4YC7RW: white and navy bed with upholstered headboard

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

51 bounded convex pieces. Connected components subdivided by 35 axis-aligned cuts chosen to reduce excess hull volume; then 3 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 51 (budget 64). Lost through-rays and signed premature hits: 20 → 14. Baseline covered scan area 43.0228691 of 43.0228691 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,147,0,35,35,1,-0.8318221079999999,20,19,keep
fine0,147,1,36,49,1,-0.8318221079999999,19,,degenerate
fine0,148,0,36,49,1,-0.554548072,19,19,no_gain
fine0,149,0,36,49,1,-0.277274036,19,18,keep
fine0,149,0,37,51,1,-0.277274036,18,,degenerate
fine0,150,1,37,51,1,0.0,18,14,keep
```

listing describes one component (headboard, welded mesh group 2, extents 2.205 × 0.11922 × 1.4085 m). Retain the complete scan at native metric scale.

Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b07b4w5s3j`. Separate package, not an alias.
