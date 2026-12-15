# ABO B07B7J8GGS: brown and black open bookcase

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

5 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 5 → 5 (budget 64). Lost through-rays and signed premature hits: 1688 → 1688. Baseline covered scan area 3.1259941 of 3.1259941 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse0,0,span,0,0,2,0.0994407999,1688,1688,no_gain
coarse0,13,span,0,0,2,0.2447773536,1688,1688,no_gain
coarse0,26,span,0,0,2,0.4054124919,1688,1688,no_gain
coarse0,39,span,0,0,2,0.5507490456,1688,1688,no_gain
coarse1,0,span,0,0,0,-0.5045152434,1688,1688,no_gain
coarse1,1,span,0,0,0,-0.4204293695,1688,1688,no_gain
coarse1,2,span,0,0,0,-0.3363434956,1688,1688,no_gain
coarse1,3,span,0,0,0,-0.2522576217,1688,1688,no_gain
coarse1,4,span,0,0,0,-0.1681717478,1688,1688,no_gain
coarse1,5,span,0,0,0,-0.0840858739,1688,1688,no_gain
coarse1,6,span,0,0,0,0.0,1688,1688,no_gain
coarse1,7,span,0,0,0,0.0840858739,1688,1688,no_gain
coarse1,8,span,0,0,0,0.1681717478,1688,1688,no_gain
coarse1,9,span,0,0,0,0.2522576217,1688,1688,no_gain
coarse1,10,span,0,0,0,0.3363434956,1688,1688,no_gain
coarse1,11,span,0,0,0,0.4204293695,1688,1688,no_gain
coarse1,12,span,0,0,0,0.5045152434,1688,1688,no_gain
fine0,0,span,0,0,2,0.01912323075,1688,1688,no_gain
fine0,7,span,0,0,2,0.0382464615,1688,1688,no_gain
fine0,14,span,0,0,2,0.05736969225,1688,1688,no_gain
fine0,21,span,0,0,2,0.076492923,1688,1688,no_gain
fine0,28,span,0,0,2,0.09561615375,1688,1688,no_gain
fine0,35,span,0,0,2,0.1147393845,1688,1688,no_gain
fine0,42,span,0,0,2,0.13386261524999998,1688,1688,no_gain
fine0,49,span,0,0,2,0.15298584599999998,1688,1688,no_gain
fine0,56,span,0,0,2,0.17210907674999998,1688,1688,no_gain
fine0,63,span,0,0,2,0.19123230749999998,1688,1688,no_gain
fine0,70,span,0,0,2,0.21035553824999997,1688,1688,no_gain
fine0,77,span,0,0,2,0.229478769,1688,1688,no_gain
fine0,84,span,0,0,2,0.24860199975000002,1688,1688,no_gain
fine0,91,span,0,0,2,0.26772523049999997,1688,1688,no_gain
fine0,98,span,0,0,2,0.28684846125,1688,1688,no_gain
fine0,105,span,0,0,2,0.30597169199999996,1688,1688,no_gain
fine0,112,span,0,0,2,0.32509492275,1688,1688,no_gain
fine0,119,span,0,0,2,0.3442181535,1688,1688,no_gain
fine0,126,span,0,0,2,0.36334138425,1688,1688,no_gain
fine0,133,span,0,0,2,0.382464615,1688,1688,no_gain
fine0,140,span,0,0,2,0.40158784574999995,1688,1688,no_gain
fine0,147,span,0,0,2,0.42071107649999995,1688,1688,no_gain
fine0,154,span,0,0,2,0.43983430725,1688,1688,no_gain
fine0,161,span,0,0,2,0.458957538,1688,1688,no_gain
fine0,168,span,0,0,2,0.47808076875,1688,1688,no_gain
fine0,175,span,0,0,2,0.49720399950000005,1688,1688,no_gain
fine0,182,0,0,0,2,0.5163272302499999,1688,1688,no_gain
fine0,189,span,0,0,2,0.5354504609999999,1688,1688,no_gain
fine0,196,span,0,0,2,0.55457369175,1688,1688,no_gain
fine0,203,span,0,0,2,0.5736969225,1688,1688,no_gain
fine0,210,span,0,0,2,0.5928201532499999,1688,1688,no_gain
fine0,217,span,0,0,2,0.6119433839999999,1688,1688,no_gain
fine0,224,span,0,0,2,0.63106661475,1688,1688,no_gain
fine0,231,span,0,0,2,0.6501898455,1688,1688,no_gain
fine0,238,span,0,0,2,0.66931307625,1688,1688,no_gain
fine0,245,span,0,0,2,0.6884363069999999,1688,1688,no_gain
fine0,252,span,0,0,2,0.7075595377499999,1688,1688,no_gain
fine0,259,span,0,0,2,0.7266827685,1688,1688,no_gain
fine0,266,span,0,0,2,0.74580599925,1688,1688,no_gain
fine1,0,span,0,0,0,-0.360368031,1688,1688,no_gain
fine1,1,span,0,0,0,-0.240245354,1688,1688,no_gain
fine1,2,span,0,0,0,-0.120122677,1688,1688,no_gain
fine1,4,span,0,0,0,0.12012267699999996,1688,1688,no_gain
fine1,5,span,0,0,0,0.2402453539999999,1688,1688,no_gain
fine1,6,span,0,0,0,0.360368031,1688,1688,no_gain
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.
