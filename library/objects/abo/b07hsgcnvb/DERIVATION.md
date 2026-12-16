# ABO B07HSGCNVB: brown and black open bookcase

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

43 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 43 → 43 (budget 64). Lost through-rays and signed premature hits: 829 → 829. Baseline covered scan area 7.2892374 of 7.5536927 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse0,0,span,0,0,2,0.2620049354,829,829,no_gain
coarse0,13,span,0,0,2,0.6449352256,829,829,no_gain
coarse0,26,span,0,0,2,1.0681739674000001,829,829,no_gain
coarse0,39,span,0,0,2,1.4511042576,829,829,no_gain
fine0,0,span,0,0,2,0.05038556450000001,829,829,no_gain
fine0,7,span,0,0,2,0.10077112900000001,829,829,no_gain
fine0,14,span,0,0,2,0.1511566935,829,829,no_gain
fine0,21,span,0,0,2,0.20154225800000003,829,829,no_gain
fine0,28,span,0,0,2,0.2519278225,829,829,no_gain
fine0,35,span,0,0,2,0.302313387,829,829,no_gain
fine0,42,span,0,0,2,0.35269895149999997,829,829,no_gain
fine0,49,span,0,0,2,0.403084516,829,829,no_gain
fine0,56,span,0,0,2,0.4534700805,829,829,no_gain
fine0,63,span,0,0,2,0.5038556449999999,829,829,no_gain
fine0,70,span,0,0,2,0.5542412095,829,829,no_gain
fine0,77,span,0,0,2,0.604626774,829,829,no_gain
fine0,84,span,0,0,2,0.6550123385000001,829,829,no_gain
fine0,98,span,0,0,2,0.7557834675,829,829,no_gain
fine0,105,span,0,0,2,0.806169032,829,829,no_gain
fine0,112,span,0,0,2,0.8565545965,829,829,no_gain
fine0,119,span,0,0,2,0.9069401610000001,829,829,no_gain
fine0,126,span,0,0,2,0.9573257255,829,829,no_gain
fine0,140,span,0,0,2,1.0580968544999998,829,829,no_gain
fine0,147,span,0,0,2,1.108482419,829,829,no_gain
fine0,154,span,0,0,2,1.1588679835,829,829,no_gain
fine0,161,span,0,0,2,1.209253548,829,829,no_gain
fine0,168,span,0,0,2,1.2596391125,829,829,no_gain
fine0,175,span,0,0,2,1.3100246770000001,829,829,no_gain
fine0,182,span,0,0,2,1.3604102415,829,829,no_gain
fine0,189,span,0,0,2,1.4107958059999999,829,829,no_gain
fine0,196,span,0,0,2,1.4611813705,829,829,no_gain
fine0,203,span,0,0,2,1.511566935,829,829,no_gain
fine0,210,span,0,0,2,1.5619524994999998,829,829,no_gain
fine0,217,span,0,0,2,1.612338064,829,829,no_gain
fine0,224,span,0,0,2,1.6627236285,829,829,no_gain
fine0,231,span,0,0,2,1.713109193,829,829,no_gain
fine0,238,span,0,0,2,1.7634947575000002,829,829,no_gain
fine0,245,span,0,0,2,1.813880322,829,829,no_gain
fine0,252,span,0,0,2,1.8642658865,829,829,no_gain
fine0,259,span,0,0,2,1.914651451,829,829,no_gain
fine0,266,span,0,0,2,1.9650370155,829,829,no_gain
coarse0,0,span,1,1,2,0.2620049354,829,829,no_gain
coarse0,13,span,1,1,2,0.6449352256,829,829,no_gain
coarse0,26,span,1,1,2,1.0681739674000001,829,829,no_gain
coarse0,39,span,1,1,2,1.4511042576,829,829,no_gain
fine0,0,span,1,1,2,0.05038556450000001,829,829,no_gain
fine0,7,span,1,1,2,0.10077112900000001,829,829,no_gain
fine0,14,span,1,1,2,0.1511566935,829,829,no_gain
fine0,21,span,1,1,2,0.20154225800000003,829,829,no_gain
fine0,28,span,1,1,2,0.2519278225,829,829,no_gain
fine0,35,span,1,1,2,0.302313387,829,829,no_gain
fine0,42,span,1,1,2,0.35269895149999997,829,829,no_gain
fine0,49,span,1,1,2,0.403084516,829,829,no_gain
fine0,56,span,1,1,2,0.4534700805,829,829,no_gain
fine0,63,span,1,1,2,0.5038556449999999,829,829,no_gain
fine0,70,span,1,1,2,0.5542412095,829,829,no_gain
fine0,77,span,1,1,2,0.604626774,829,829,no_gain
fine0,84,span,1,1,2,0.6550123385000001,829,829,no_gain
fine0,98,span,1,1,2,0.7557834675,829,829,no_gain
fine0,105,span,1,1,2,0.806169032,829,829,no_gain
fine0,112,span,1,1,2,0.8565545965,829,829,no_gain
fine0,119,span,1,1,2,0.9069401610000001,829,829,no_gain
fine0,126,span,1,1,2,0.9573257255,829,829,no_gain
fine0,140,span,1,1,2,1.0580968544999998,829,829,no_gain
fine0,147,span,1,1,2,1.108482419,829,829,no_gain
fine0,154,span,1,1,2,1.1588679835,829,829,no_gain
fine0,161,span,1,1,2,1.209253548,829,829,no_gain
fine0,168,span,1,1,2,1.2596391125,829,829,no_gain
fine0,175,span,1,1,2,1.3100246770000001,829,829,no_gain
fine0,182,span,1,1,2,1.3604102415,829,829,no_gain
fine0,189,span,1,1,2,1.4107958059999999,829,829,no_gain
fine0,196,span,1,1,2,1.4611813705,829,829,no_gain
fine0,203,span,1,1,2,1.511566935,829,829,no_gain
fine0,210,span,1,1,2,1.5619524994999998,829,829,no_gain
fine0,217,span,1,1,2,1.612338064,829,829,no_gain
fine0,224,span,1,1,2,1.6627236285,829,829,no_gain
fine0,231,span,1,1,2,1.713109193,829,829,no_gain
fine0,238,span,1,1,2,1.7634947575000002,829,829,no_gain
fine0,245,span,1,1,2,1.813880322,829,829,no_gain
fine0,252,span,1,1,2,1.8642658865,829,829,no_gain
fine0,259,span,1,1,2,1.914651451,829,829,no_gain
fine0,266,span,1,1,2,1.9650370155,829,829,no_gain
```

Listing size disregarded: 0.47904 × 2.029 × 0.22911 m vs scan 0.84736 × 0.43051 × 2.0154 m (category-size check).

Proxy geometry is approximate; local detail and openings may differ.
