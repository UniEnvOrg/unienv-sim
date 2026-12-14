# ABO B00IFHPVEU: black office chair

Rotate about Z to put the front at +X, based on the offset of the scan’s dominant raised seat back. The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

62 bounded convex pieces. Connected components subdivided by 9 axis-aligned cuts chosen to reduce excess hull volume; then 14 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 48 → 62 (budget 64). Lost through-rays and signed premature hits: 147 → 94. Baseline covered scan area 2.6071729 of 2.6072528 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine1,144,0,0,0,0,0.06414061699999997,147,144,keep
fine1,151,span,48,47,0,0.06414061699999997,144,144,no_gain
fine1,156,span,48,47,0,-0.06414061699999998,144,144,no_gain
fine1,157,span,48,47,0,0.0,144,144,no_gain
fine1,176,1,48,47,0,-0.12828123399999997,144,144,no_gain
fine1,145,0,1,49,2,0.5239135912499998,144,143,keep
fine1,145,1,48,46,2,0.5239135912499998,143,133,keep
fine1,156,span,0,48,2,0.5738101237499998,133,132,keep
fine1,153,span,3,51,0,0.19242185099999992,132,132,no_gain
fine1,173,span,3,51,0,0.12828123399999994,132,132,no_gain
fine1,153,span,50,53,2,0.5488618574999998,132,132,no_gain
fine1,160,span,50,53,2,0.5738101237499998,132,132,no_gain
fine1,167,span,50,53,2,0.5987583899999999,132,132,no_gain
fine1,173,span,50,53,2,0.6237066562499999,132,132,no_gain
fine1,180,span,50,53,2,0.6486549224999999,132,132,no_gain
fine1,187,span,50,53,2,0.6736031887499998,132,132,no_gain
fine1,194,span,50,53,2,0.6985514549999998,132,132,no_gain
fine0,18,span,4,1,1,0.057576694999999976,132,123,keep
fine0,16,span,11,7,1,-0.05757669499999999,123,116,keep
fine1,170,span,1,55,0,-0.06414061699999998,116,116,no_gain
fine1,183,0,1,55,0,-0.12828123399999997,116,116,no_gain
fine1,185,span,1,55,0,0.0,116,116,no_gain
fine0,17,0,12,59,1,0.0,116,109,keep
fine0,114,span,16,10,1,-0.05757669499999999,109,106,keep
fine0,115,0,17,63,1,0.0,106,106,no_gain
fine0,116,span,17,63,1,0.057576694999999976,106,103,keep
fine1,20,span,4,56,0,0.19242185099999992,103,100,keep
fine0,106,0,45,36,1,-0.11515338999999998,100,98,keep
fine1,66,0,20,11,2,0.24948266249999992,98,96,keep
fine0,147,1,8,3,1,-0.17273008499999995,96,95,keep
fine0,115,0,19,64,1,0.0,95,95,no_gain
fine0,153,1,9,73,1,0.17273008499999995,95,94,keep
fine1,195,span,27,15,0,0.19242185099999992,94,94,no_gain
fine1,195,span,26,14,0,0.19242185099999992,94,94,no_gain
```

The scan retains its native metric scale. Proxy geometry is approximate; local detail and openings may differ.
