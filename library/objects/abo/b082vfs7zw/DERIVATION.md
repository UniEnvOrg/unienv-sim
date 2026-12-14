# ABO B082VFS7ZW: grey patio chair

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

64 bounded convex pieces. Connected components subdivided by 4 axis-aligned cuts chosen to reduce excess hull volume; then 16 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 64 (budget 64). Lost through-rays and signed premature hits: 624 → 284. Baseline covered scan area 1.7406787 of 1.7470589 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse0,40,span,47,47,1,-0.20127099999999995,624,623,keep
coarse0,41,span,48,49,1,-0.16101679999999996,623,622,keep
coarse0,2,span,10,10,1,-0.16101679999999996,622,588,keep
coarse0,42,span,50,51,2,0.6400799999999999,588,554,keep
coarse0,5,span,11,53,1,-0.04025419999999999,554,545,keep
coarse0,5,span,12,57,1,-0.04025419999999999,545,,degenerate
coarse0,6,span,12,57,1,0.0,545,546,no_gain
coarse0,7,span,12,57,1,0.04025419999999996,545,521,keep
fine0,200,0,53,55,1,0.05750599999999998,521,483,keep
coarse0,9,span,13,59,1,0.1207626,483,462,keep
coarse1,28,span,53,54,2,0.4711699999999999,462,444,keep
coarse0,5,span,12,58,2,0.11556999999999998,444,399,keep
coarse1,4,span,11,56,0,-0.0868013986,399,397,keep
coarse1,4,span,15,62,0,-0.0868013986,397,382,keep
fine0,153,0,57,65,1,0.17251799999999998,382,355,keep
coarse1,6,span,12,69,0,0.0,355,355,no_gain
coarse1,7,span,12,69,0,0.043400699299999956,355,355,no_gain
coarse1,9,span,12,69,0,0.13020209789999998,355,342,keep
coarse1,6,span,17,71,0,0.0,342,342,no_gain
coarse1,7,span,17,71,0,0.043400699299999956,342,342,no_gain
coarse1,9,span,17,71,0,0.13020209789999998,342,319,keep
coarse0,40,span,57,50,2,0.6400799999999999,319,284,keep
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b082vfpxgj`. Separate package, not an alias.
