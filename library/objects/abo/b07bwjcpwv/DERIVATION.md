# ABO B07BWJCPWV: blue sectional sofa with chaise

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

50 bounded convex pieces. Connected components subdivided by 18 axis-aligned cuts chosen to reduce excess hull volume; then 2 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 50 (budget 64). Lost through-rays and signed premature hits: 14 → 12. Baseline covered scan area 18.7091115 of 18.7091115 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine0,268,span,25,25,1,-0.24379255799999996,14,13,keep
fine0,271,0,23,23,1,0.48758511599999976,13,12,keep
```

Listing size disregarded: 2.6162 × 0.9652 × 0.762 m vs scan 2.4379 × 1.6217 × 0.98716 m (category-size check).

Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b07hz48zxs`. Separate package, not an alias.
