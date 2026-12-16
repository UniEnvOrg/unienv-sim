# ABO B07HSKSN5C: brown ladder frame desk with an upper cabinet

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

32 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 0 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 32 → 32 (budget 64). Lost through-rays and signed premature hits: 417 → 417. Baseline covered scan area 7.0042673 of 7.0138904 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
coarse0,3,span,0,0,2,0.2351776427,417,417,no_gain
coarse0,17,span,0,0,2,0.5788988128,417,417,no_gain
coarse0,31,span,0,0,2,0.9588011587,417,417,no_gain
fine0,1,span,0,0,2,0.04522646975,417,417,no_gain
fine0,8,span,0,0,2,0.0904529395,417,417,no_gain
fine0,15,span,0,0,2,0.13567940925,417,417,no_gain
fine0,22,span,0,0,2,0.180905879,417,417,no_gain
fine0,29,span,0,0,2,0.22613234875,417,417,no_gain
fine0,36,span,0,0,2,0.2713588185,417,417,no_gain
fine0,43,span,0,0,2,0.31658528825,417,417,no_gain
fine0,50,span,0,0,2,0.36181175799999993,417,417,no_gain
fine0,58,span,0,0,2,0.4070382277499999,417,417,no_gain
fine0,65,span,0,0,2,0.4522646974999999,417,417,no_gain
fine0,72,span,0,0,2,0.4974911672499999,417,417,no_gain
fine0,79,span,0,0,2,0.542717637,417,417,no_gain
fine0,86,span,0,0,2,0.58794410675,417,417,no_gain
fine0,114,span,0,0,2,0.76884998575,417,417,no_gain
fine0,121,span,0,0,2,0.8140764555,417,417,no_gain
fine0,128,span,0,0,2,0.85930292525,417,417,no_gain
fine0,136,span,0,0,2,0.904529395,417,417,no_gain
fine0,143,span,0,0,2,0.9497558647499998,417,417,no_gain
fine0,150,span,0,0,2,0.9949823344999998,417,417,no_gain
fine0,157,span,0,0,2,1.04020880425,417,417,no_gain
fine0,164,span,0,0,2,1.085435274,417,417,no_gain
fine0,171,span,0,0,2,1.13066174375,417,417,no_gain
fine0,235,span,0,0,2,1.5376999715,417,417,no_gain
fine0,242,span,0,0,2,1.58292644125,417,417,no_gain
fine0,249,span,0,0,2,1.6281529109999997,417,417,no_gain
fine0,256,span,0,0,2,1.6733793807499997,417,417,no_gain
fine0,263,span,0,0,2,1.7186058505,417,417,no_gain
fine0,270,span,0,0,2,1.76383232025,417,417,no_gain
coarse0,3,span,1,1,2,0.2351776427,417,417,no_gain
coarse0,17,span,1,1,2,0.5788988128,417,417,no_gain
coarse0,31,span,1,1,2,0.9588011587,417,417,no_gain
fine0,1,span,1,1,2,0.04522646975,417,417,no_gain
fine0,8,span,1,1,2,0.0904529395,417,417,no_gain
fine0,15,span,1,1,2,0.13567940925,417,417,no_gain
fine0,22,span,1,1,2,0.180905879,417,417,no_gain
fine0,29,span,1,1,2,0.22613234875,417,417,no_gain
fine0,36,span,1,1,2,0.2713588185,417,417,no_gain
fine0,43,span,1,1,2,0.31658528825,417,417,no_gain
fine0,50,span,1,1,2,0.36181175799999993,417,417,no_gain
fine0,58,span,1,1,2,0.4070382277499999,417,417,no_gain
fine0,65,span,1,1,2,0.4522646974999999,417,417,no_gain
fine0,72,span,1,1,2,0.4974911672499999,417,417,no_gain
fine0,79,span,1,1,2,0.542717637,417,417,no_gain
fine0,86,span,1,1,2,0.58794410675,417,417,no_gain
fine0,114,span,1,1,2,0.76884998575,417,417,no_gain
fine0,121,span,1,1,2,0.8140764555,417,417,no_gain
fine0,128,span,1,1,2,0.85930292525,417,417,no_gain
fine0,136,span,1,1,2,0.904529395,417,417,no_gain
fine0,143,span,1,1,2,0.9497558647499998,417,417,no_gain
fine0,150,span,1,1,2,0.9949823344999998,417,417,no_gain
fine0,157,span,1,1,2,1.04020880425,417,417,no_gain
fine0,164,span,1,1,2,1.085435274,417,417,no_gain
fine0,171,span,1,1,2,1.13066174375,417,417,no_gain
fine0,235,span,1,1,2,1.5376999715,417,417,no_gain
fine0,242,span,1,1,2,1.58292644125,417,417,no_gain
fine0,249,span,1,1,2,1.6281529109999997,417,417,no_gain
fine0,256,span,1,1,2,1.6733793807499997,417,417,no_gain
fine0,263,span,1,1,2,1.7186058505,417,417,no_gain
fine0,270,span,1,1,2,1.76383232025,417,417,no_gain
```

### Joint ray moves (ABO-joint-v1)

After single-hull moves stalled, before any six-view depth cuts, split all blockers of one seed ray together. Include hulls with more than 18 mm of chord outside the visual first-to-last span (all chord on a clear ray), or an individual first hit over 50 mm early on the offending side. Per hull try both transverse axes through the ray and the ray axis at chord midpoint; prefer no intersection, then minimum combined child chord. Keep only strict loss-count improvements with at most 64 hulls and at least 98% of initially covered area. Omit fragments below 8 mm in every dimension. Trial rows below are atomic; only keep changes the proxy. Planes and distances in metres.

```jsonl
{"after": 417, "before": 417, "block": [0, 1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.023986554269571414, "k": 0, "miss": 0.0, "plane": 0.2351776427, "residual": 0.023970572, "u": 0}, {"axis": 2, "direction": "long", "hit": true, "initial": 0.023986554269616663, "k": 1, "miss": 0.0, "plane": 0.2351776427, "residual": 0.023971122, "u": 1}], "decision": "no_gain", "n": 32, "ray": ["coarse0", 3, "span"], "size": 34}
{"after": 417, "before": 417, "block": [0, 1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.02398084206810558, "k": 0, "miss": 0.0, "plane": 0.2351776427, "residual": 0.023967213, "u": 0}, {"axis": 1, "direction": "short", "hit": true, "initial": 0.023980842068106814, "k": 1, "miss": 0.0, "plane": 0.03607963799999997, "residual": 0.023970825, "u": 1}], "decision": "no_gain", "n": 32, "ray": ["coarse0", 7, "span"], "size": 34}
{"after": 417, "before": 417, "block": [0, 1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.02397926525541405, "k": 0, "miss": 0.0, "plane": 0.2351776427, "residual": 0.023966373, "u": 0}, {"axis": 1, "direction": "short", "hit": true, "initial": 0.023979265255414918, "k": 1, "miss": 0.0, "plane": 0.072159276, "residual": 0.023970511, "u": 1}], "decision": "no_gain", "n": 32, "ray": ["coarse0", 8, "span"], "size": 34}
{"after": 417, "before": 417, "block": [0, 1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.023977688442722522, "k": 0, "miss": 0.0, "plane": 0.2351776427, "residual": 0.023965533, "u": 0}, {"axis": 1, "direction": "short", "hit": true, "initial": 0.02397768844272323, "k": 1, "miss": 0.0, "plane": 0.10823891400000002, "residual": 0.023970523, "u": 1}], "decision": "no_gain", "n": 32, "ray": ["coarse0", 9, "span"], "size": 34}
{"after": 417, "before": 417, "block": [0, 1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.023974534817339244, "k": 0, "miss": 0.0, "plane": 0.2351776427, "residual": 0.023963854, "u": 0}, {"axis": 1, "direction": "short", "hit": true, "initial": 0.023974534817339646, "k": 1, "miss": 0.0, "plane": 0.18039818999999996, "residual": 0.023970548, "u": 1}], "decision": "no_gain", "n": 32, "ray": ["coarse0", 11, "span"], "size": 34}
{"after": 417, "before": 417, "block": [0, 1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.023972958004647715, "k": 0, "miss": 0.0, "plane": 0.2351776427, "residual": 0.023963014, "u": 0}, {"axis": 1, "direction": "short", "hit": true, "initial": 0.023972958004647958, "k": 1, "miss": 0.0, "plane": 0.21647782799999998, "residual": 0.023970561, "u": 1}], "decision": "no_gain", "n": 32, "ray": ["coarse0", 12, "span"], "size": 34}
{"after": 417, "before": 417, "block": [0, 1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.02398306795228211, "k": 0, "miss": 0.0, "plane": 0.5788988128, "residual": 0.023970349, "u": 0}, {"axis": 2, "direction": "long", "hit": true, "initial": 0.023983067952317215, "k": 1, "miss": 0.0, "plane": 0.5788988128, "residual": 0.02397032, "u": 1}], "decision": "no_gain", "n": 32, "ray": ["coarse0", 17, "span"], "size": 34}
{"after": 417, "before": 417, "block": [0, 1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.02397920562425404, "k": 0, "miss": 0.0, "plane": 0.9588011587, "residual": 0.0239702, "u": 0}, {"axis": 2, "direction": "long", "hit": true, "initial": 0.023979205624278313, "k": 1, "miss": 0.0, "plane": 0.9588011587, "residual": 0.023970552, "u": 1}], "decision": "no_gain", "n": 32, "ray": ["coarse0", 31, "span"], "size": 34}
{"after": 417, "before": 417, "block": [0, 1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.023986965411933348, "k": 0, "miss": 0.0, "plane": 0.04522646975, "residual": 0.023970133, "u": 0}, {"axis": 2, "direction": "long", "hit": true, "initial": 0.023986965411935245, "k": 1, "miss": 0.0, "plane": 0.04522646975, "residual": 0.02396998, "u": 1}], "decision": "no_gain", "n": 32, "ray": ["fine0", 1, "span"], "size": 34}
{"after": 417, "before": 417, "block": [0, 1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.023986955566214885, "k": 0, "miss": 0.0, "plane": 0.0904529395, "residual": 0.023970206, "u": 0}, {"axis": 2, "direction": "long", "hit": true, "initial": 0.023986955566216783, "k": 1, "miss": 0.0, "plane": 0.0904529395, "residual": 0.023970062, "u": 1}], "decision": "no_gain", "n": 32, "ray": ["fine0", 8, "span"], "size": 34}
{"after": 417, "before": 417, "block": [0, 1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.02398694572049631, "k": 0, "miss": 0.0, "plane": 0.13567940925, "residual": 0.023970279, "u": 0}, {"axis": 2, "direction": "long", "hit": true, "initial": 0.023986945720498313, "k": 1, "miss": 0.0, "plane": 0.13567940925, "residual": 0.023970145, "u": 1}], "decision": "no_gain", "n": 32, "ray": ["fine0", 15, "span"], "size": 34}
{"after": 417, "before": 417, "block": [0, 1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.02398693587477785, "k": 0, "miss": 0.0, "plane": 0.180905879, "residual": 0.023970357, "u": 0}, {"axis": 2, "direction": "long", "hit": true, "initial": 0.02398693587477985, "k": 1, "miss": 0.0, "plane": 0.180905879, "residual": 0.023970232, "u": 1}], "decision": "no_gain", "n": 32, "ray": ["fine0", 22, "span"], "size": 34}
{"after": 417, "before": 417, "block": [0, 1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.023986660527217096, "k": 0, "miss": 0.0, "plane": 0.22613234875, "residual": 0.023970435, "u": 0}, {"axis": 2, "direction": "long", "hit": true, "initial": 0.023986660527262473, "k": 1, "miss": 0.0, "plane": 0.22613234875, "residual": 0.02397032, "u": 1}], "decision": "no_gain", "n": 32, "ray": ["fine0", 29, "span"], "size": 34}
{"after": 417, "before": 417, "block": [0, 1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.023986190513793804, "k": 0, "miss": 0.0, "plane": 0.2713588185, "residual": 0.023970517, "u": 0}, {"axis": 2, "direction": "long", "hit": true, "initial": 0.02398619051383795, "k": 1, "miss": 0.0, "plane": 0.2713588185, "residual": 0.023977762, "u": 1}], "decision": "no_gain", "n": 32, "ray": ["fine0", 36, "span"], "size": 34}
{"after": 417, "before": 417, "block": [0, 1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.023980158414663277, "k": 0, "miss": 0.0, "plane": 0.2713588185, "residual": 0.023966886, "u": 0}, {"axis": 1, "direction": "short", "hit": true, "initial": 0.023980158414664107, "k": 1, "miss": 0.0, "plane": 0.051542339999999985, "residual": 0.023970514, "u": 1}], "decision": "no_gain", "n": 32, "ray": ["fine0", 39, "span"], "size": 34}
{"after": 417, "before": 417, "block": [0, 1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.02398572050037051, "k": 0, "miss": 0.0, "plane": 0.31658528825, "residual": 0.0239706, "u": 0}, {"axis": 2, "direction": "long", "hit": true, "initial": 0.023985720500413428, "k": 1, "miss": 0.0, "plane": 0.31658528825, "residual": 0.023970504, "u": 1}], "decision": "no_gain", "n": 32, "ray": ["fine0", 43, "span"], "size": 34}
{"after": 417, "before": 417, "block": [0, 1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.02398525048694744, "k": 0, "miss": 0.0, "plane": 0.36181175799999993, "residual": 0.023970686, "u": 0}, {"axis": 2, "direction": "long", "hit": true, "initial": 0.023985250486988904, "k": 1, "miss": 0.0, "plane": 0.36181175799999993, "residual": 0.0239706, "u": 1}], "decision": "no_gain", "n": 32, "ray": ["fine0", 50, "span"], "size": 34}
{"after": 417, "before": 417, "block": [0, 1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.02398463405662632, "k": 0, "miss": 0.0, "plane": 0.4070382277499999, "residual": 0.023969522, "u": 0}, {"axis": 2, "direction": "long", "hit": true, "initial": 0.023984634056628103, "k": 1, "miss": 0.0, "plane": 0.4070382277499999, "residual": 0.023969458, "u": 1}], "decision": "no_gain", "n": 32, "ray": ["fine0", 58, "span"], "size": 34}
{"after": 417, "before": 417, "block": [0, 1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.023984433009711315, "k": 0, "miss": 0.0, "plane": 0.4522646974999999, "residual": 0.023969599, "u": 0}, {"axis": 2, "direction": "long", "hit": true, "initial": 0.023984433009749992, "k": 1, "miss": 0.0, "plane": 0.4522646974999999, "residual": 0.023969544, "u": 1}], "decision": "no_gain", "n": 32, "ray": ["fine0", 65, "span"], "size": 34}
{"after": 417, "before": 417, "block": [0, 1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.023983962996288022, "k": 0, "miss": 0.0, "plane": 0.4974911672499999, "residual": 0.023969677, "u": 0}, {"axis": 2, "direction": "long", "hit": true, "initial": 0.023983962996325475, "k": 1, "miss": 0.0, "plane": 0.4974911672499999, "residual": 0.023971047, "u": 1}], "decision": "no_gain", "n": 32, "ray": ["fine0", 72, "span"], "size": 34}
{"after": 417, "before": 417, "block": [0, 1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.023980109186071075, "k": 0, "miss": 0.0, "plane": 0.4974911672499999, "residual": 0.023967114, "u": 0}, {"axis": 1, "direction": "short", "hit": true, "initial": 0.023980109186072, "k": 1, "miss": 0.0, "plane": 0.051542339999999985, "residual": 0.023970575, "u": 1}], "decision": "no_gain", "n": 32, "ray": ["fine0", 74, "span"], "size": 34}
{"after": 417, "before": 417, "block": [0, 1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.02397785659651175, "k": 0, "miss": 0.0, "plane": 0.4974911672499999, "residual": 0.023965832, "u": 0}, {"axis": 1, "direction": "short", "hit": true, "initial": 0.023977856596512356, "k": 1, "miss": 0.0, "plane": 0.10308467999999997, "residual": 0.023970608, "u": 1}], "decision": "no_gain", "n": 32, "ray": ["fine0", 75, "span"], "size": 34}
{"after": 417, "before": 417, "block": [0, 1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.02397560400695231, "k": 0, "miss": 0.0, "plane": 0.4974911672499999, "residual": 0.02396455, "u": 0}, {"axis": 1, "direction": "short", "hit": true, "initial": 0.02397560400695272, "k": 1, "miss": 0.0, "plane": 0.15462701999999998, "residual": 0.023970641, "u": 1}], "decision": "no_gain", "n": 32, "ray": ["fine0", 76, "span"], "size": 34}
{"after": 417, "before": 417, "block": [0, 1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.02398349298286473, "k": 0, "miss": 0.0, "plane": 0.542717637, "residual": 0.023969758, "u": 0}, {"axis": 2, "direction": "long", "hit": true, "initial": 0.02398349298290095, "k": 1, "miss": 0.0, "plane": 0.542717637, "residual": 0.023969723, "u": 1}], "decision": "no_gain", "n": 32, "ray": ["fine0", 79, "span"], "size": 34}
{"after": 417, "before": 417, "block": [0, 1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.023983022969441437, "k": 0, "miss": 0.0, "plane": 0.58794410675, "residual": 0.023969842, "u": 0}, {"axis": 2, "direction": "long", "hit": true, "initial": 0.02398302296947643, "k": 1, "miss": 0.0, "plane": 0.58794410675, "residual": 0.023969817, "u": 1}], "decision": "no_gain", "n": 32, "ray": ["fine0", 86, "span"], "size": 34}
{"after": 417, "before": 417, "block": [0, 1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.02398114291574871, "k": 0, "miss": 0.0, "plane": 0.76884998575, "residual": 0.023970204, "u": 0}, {"axis": 2, "direction": "long", "hit": true, "initial": 0.023981142915778235, "k": 1, "miss": 0.0, "plane": 0.76884998575, "residual": 0.023970221, "u": 1}], "decision": "no_gain", "n": 32, "ray": ["fine0", 114, "span"], "size": 34}
{"after": 417, "before": 417, "block": [0, 1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.023980672902325417, "k": 0, "miss": 0.0, "plane": 0.8140764555, "residual": 0.023965915, "u": 0}, {"axis": 2, "direction": "long", "hit": true, "initial": 0.023980672902353718, "k": 1, "miss": 0.0, "plane": 0.8140764555, "residual": 0.023966956, "u": 1}], "decision": "no_gain", "n": 32, "ray": ["fine0", 121, "span"], "size": 34}
{"after": 417, "before": 417, "block": [0, 1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.023980202888902125, "k": 0, "miss": 0.0, "plane": 0.85930292525, "residual": 0.023970404, "u": 0}, {"axis": 2, "direction": "long", "hit": true, "initial": 0.023980202888929082, "k": 1, "miss": 0.0, "plane": 0.85930292525, "residual": 0.023970444, "u": 1}], "decision": "no_gain", "n": 32, "ray": ["fine0", 128, "span"], "size": 34}
{"after": 417, "before": 417, "block": [0, 1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.02397985542508918, "k": 0, "miss": 0.0, "plane": 0.904529395, "residual": 0.02396907, "u": 0}, {"axis": 2, "direction": "long", "hit": true, "initial": 0.023979855425114913, "k": 1, "miss": 0.0, "plane": 0.904529395, "residual": 0.023972449, "u": 1}], "decision": "no_gain", "n": 32, "ray": ["fine0", 136, "span"], "size": 34}
{"after": 417, "before": 417, "block": [0, 1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.02397997797469964, "k": 0, "miss": 0.0, "plane": 0.904529395, "residual": 0.023967632, "u": 0}, {"axis": 1, "direction": "short", "hit": true, "initial": 0.023979977974725265, "k": 1, "miss": 0.0, "plane": 0.051542339999999985, "residual": 0.023970685, "u": 1}], "decision": "no_gain", "n": 32, "ray": ["fine0", 137, "span"], "size": 34}
{"after": 417, "before": 417, "block": [0, 1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.023977767985045806, "k": 0, "miss": 0.0, "plane": 0.904529395, "residual": 0.023966193, "u": 0}, {"axis": 1, "direction": "short", "hit": true, "initial": 0.023977767985046392, "k": 1, "miss": 0.0, "plane": 0.10308467999999997, "residual": 0.023970741, "u": 1}], "decision": "no_gain", "n": 32, "ray": ["fine0", 138, "span"], "size": 34}
{"after": 417, "before": 417, "block": [0, 1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.02397551539548637, "k": 0, "miss": 0.0, "plane": 0.904529395, "residual": 0.023964755, "u": 0}, {"axis": 1, "direction": "short", "hit": true, "initial": 0.023975515395486757, "k": 1, "miss": 0.0, "plane": 0.15462701999999998, "residual": 0.023970797, "u": 1}], "decision": "no_gain", "n": 32, "ray": ["fine0", 139, "span"], "size": 34}
{"after": 417, "before": 417, "block": [0, 1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.02397938541166611, "k": 0, "miss": 0.0, "plane": 0.9497558647499998, "residual": 0.023969159, "u": 0}, {"axis": 2, "direction": "long", "hit": true, "initial": 0.0239793854116905, "k": 1, "miss": 0.0, "plane": 0.9497558647499998, "residual": 0.023964136, "u": 1}], "decision": "no_gain", "n": 32, "ray": ["fine0", 143, "span"], "size": 34}
{"after": 417, "before": 417, "block": [0, 1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.023978915398242817, "k": 0, "miss": 0.0, "plane": 0.9949823344999998, "residual": 0.023963952, "u": 0}, {"axis": 2, "direction": "long", "hit": true, "initial": 0.02397891539826587, "k": 1, "miss": 0.0, "plane": 0.9949823344999998, "residual": 0.02396404, "u": 1}], "decision": "no_gain", "n": 32, "ray": ["fine0", 150, "span"], "size": 34}
{"after": 417, "before": 417, "block": [0, 1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.023978445384819524, "k": 0, "miss": 0.0, "plane": 1.04020880425, "residual": 0.023963862, "u": 0}, {"axis": 2, "direction": "long", "hit": true, "initial": 0.023978445384841354, "k": 1, "miss": 0.0, "plane": 1.04020880425, "residual": 0.023970537, "u": 1}], "decision": "no_gain", "n": 32, "ray": ["fine0", 157, "span"], "size": 34}
{"after": 417, "before": 417, "block": [0, 1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.023977975371396232, "k": 0, "miss": 0.0, "plane": 1.085435274, "residual": 0.023963769, "u": 0}, {"axis": 2, "direction": "long", "hit": true, "initial": 0.02397797537141672, "k": 1, "miss": 0.0, "plane": 1.085435274, "residual": 0.023970523, "u": 1}], "decision": "no_gain", "n": 32, "ray": ["fine0", 164, "span"], "size": 34}
{"after": 417, "before": 417, "block": [0, 1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.02397750535797294, "k": 0, "miss": 0.0, "plane": 1.13066174375, "residual": 0.023963673, "u": 0}, {"axis": 2, "direction": "long", "hit": true, "initial": 0.023977505357992313, "k": 1, "miss": 0.0, "plane": 1.13066174375, "residual": 0.02397051, "u": 1}], "decision": "no_gain", "n": 32, "ray": ["fine0", 171, "span"], "size": 34}
{"after": 417, "before": 417, "block": [0, 1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.02397339778677443, "k": 0, "miss": 0.0, "plane": 1.5376999715, "residual": 0.023964303, "u": 0}, {"axis": 2, "direction": "long", "hit": true, "initial": 0.023973397786781755, "k": 1, "miss": 0.0, "plane": 1.5376999715, "residual": 0.023970404, "u": 1}], "decision": "no_gain", "n": 32, "ray": ["fine0", 235, "span"], "size": 34}
{"after": 417, "before": 417, "block": [0, 1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.023972927773351138, "k": 0, "miss": 0.0, "plane": 1.58292644125, "residual": 0.023964196, "u": 0}, {"axis": 2, "direction": "long", "hit": true, "initial": 0.02397292777335723, "k": 1, "miss": 0.0, "plane": 1.58292644125, "residual": 0.023970389, "u": 1}], "decision": "no_gain", "n": 32, "ray": ["fine0", 242, "span"], "size": 34}
{"after": 417, "before": 417, "block": [0, 1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.023972457759927845, "k": 0, "miss": 0.0, "plane": 1.6281529109999997, "residual": 0.023964084, "u": 0}, {"axis": 2, "direction": "long", "hit": true, "initial": 0.02397245775993271, "k": 1, "miss": 0.0, "plane": 1.6281529109999997, "residual": 0.023970373, "u": 1}], "decision": "no_gain", "n": 32, "ray": ["fine0", 249, "span"], "size": 34}
{"after": 417, "before": 417, "block": [0, 1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.023971987746504553, "k": 0, "miss": 0.0, "plane": 1.6733793807499997, "residual": 0.023963969, "u": 0}, {"axis": 2, "direction": "long", "hit": true, "initial": 0.023971987746508074, "k": 1, "miss": 0.0, "plane": 1.6733793807499997, "residual": 0.023970357, "u": 1}], "decision": "no_gain", "n": 32, "ray": ["fine0", 256, "span"], "size": 34}
{"after": 417, "before": 417, "block": [0, 1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.023971517733081482, "k": 0, "miss": 0.0, "plane": 1.7186058505, "residual": 0.023963849, "u": 0}, {"axis": 2, "direction": "long", "hit": true, "initial": 0.023971517733083557, "k": 1, "miss": 0.0, "plane": 1.7186058505, "residual": 0.023970341, "u": 1}], "decision": "no_gain", "n": 32, "ray": ["fine0", 263, "span"], "size": 34}
{"after": 417, "before": 417, "block": [0, 1], "coverage": 1.0, "cuts": [{"axis": 2, "direction": "long", "hit": true, "initial": 0.02397104771965819, "k": 0, "miss": 0.0, "plane": 1.76383232025, "residual": 0.023963725, "u": 0}, {"axis": 2, "direction": "long", "hit": true, "initial": 0.02397104771965904, "k": 1, "miss": 0.0, "plane": 1.76383232025, "residual": 0.023970326, "u": 1}], "decision": "no_gain", "n": 32, "ray": ["fine0", 270, "span"], "size": 34}
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

## Release ray checks

ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

Scale evaluated against the category prior; listing and scan inconsistent. Choice S, multiplier ×1; desk, n=119. Log distances S 0.50181014, L 0.12018541, P dropped. Visual review: native size kept. Desk includes a tall upper cabinet; the listing omits its assembled height.

Proxy geometry is approximate; local detail and openings may differ.
