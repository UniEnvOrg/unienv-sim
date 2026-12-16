# ABO B07HK3PNSK: blue pineapple outline table lamp

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

7 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 3 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Guided split log

Bounded convex hulls: 4 → 7 (budget 64). Lost through-rays and signed premature hits: 360 → 346. Baseline covered scan area 0.0854124 of 0.0854173 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
fine1,36,0,0,0,2,0.047514828,360,356,keep
fine1,50,1,1,5,2,0.063353104,356,356,no_gain
fine1,57,1,1,5,2,0.071272242,356,356,no_gain
fine1,63,1,1,5,2,0.07919137999999999,356,356,no_gain
fine1,70,1,1,5,2,0.087110518,356,356,no_gain
fine1,77,1,1,5,2,0.095029656,356,358,no_gain
fine1,84,1,1,5,2,0.10294879400000001,356,358,no_gain
fine1,91,1,1,5,2,0.110867932,356,358,no_gain
fine1,98,1,1,5,2,0.11878707000000001,356,358,no_gain
fine1,105,1,1,5,2,0.126706208,356,358,no_gain
fine1,112,1,1,5,2,0.134625346,356,358,no_gain
fine1,119,1,1,5,2,0.14254448400000003,356,358,no_gain
fine1,126,1,1,5,2,0.150463622,356,358,no_gain
fine1,133,1,1,5,2,0.15838276,356,358,no_gain
fine1,140,1,1,5,2,0.16630189799999998,356,358,no_gain
fine1,147,1,1,5,2,0.174221036,356,358,no_gain
fine1,154,1,1,5,2,0.182140174,356,356,no_gain
fine1,161,1,1,5,2,0.190059312,356,356,no_gain
fine1,168,1,1,5,2,0.19797845000000003,356,356,no_gain
fine1,175,1,1,5,2,0.20589758800000002,356,358,no_gain
fine1,183,1,1,5,2,0.21381672599999998,356,358,no_gain
fine1,190,1,1,5,2,0.221735864,356,358,no_gain
fine1,196,1,1,5,2,0.229655002,356,358,no_gain
fine1,203,1,1,5,2,0.23757414000000002,356,358,no_gain
fine1,212,1,1,5,2,0.24549327799999998,356,358,no_gain
fine1,217,1,1,5,2,0.253412416,356,358,no_gain
fine1,225,1,1,5,2,0.261331554,356,358,no_gain
fine1,234,1,1,5,2,0.269250692,356,358,no_gain
fine1,239,1,1,5,2,0.27716983,356,356,no_gain
fine1,246,1,1,5,2,0.285088968,356,354,keep
fine1,50,0,4,2,2,0.063353104,354,354,no_gain
fine1,57,0,4,2,2,0.071272242,354,354,no_gain
fine1,63,0,4,2,2,0.07919137999999999,354,354,no_gain
fine1,70,0,4,2,2,0.087110518,354,354,no_gain
fine1,77,0,4,2,2,0.095029656,354,354,no_gain
fine1,84,0,4,2,2,0.10294879400000001,354,354,no_gain
fine1,91,0,4,2,2,0.110867932,354,354,no_gain
fine1,98,0,4,2,2,0.11878707000000001,354,354,no_gain
fine1,105,0,4,2,2,0.126706208,354,354,no_gain
fine1,112,0,4,2,2,0.134625346,354,354,no_gain
fine1,119,0,4,2,2,0.14254448400000003,354,354,no_gain
fine1,126,0,4,2,2,0.150463622,354,354,no_gain
fine1,133,0,4,2,2,0.15838276,354,354,no_gain
fine1,140,0,4,2,2,0.16630189799999998,354,354,no_gain
fine1,147,0,4,2,2,0.174221036,354,354,no_gain
fine1,154,0,4,2,2,0.182140174,354,354,no_gain
fine1,161,0,4,2,2,0.190059312,354,354,no_gain
fine1,168,0,4,2,2,0.19797845000000003,354,354,no_gain
fine1,175,0,4,2,2,0.20589758800000002,354,354,no_gain
fine1,183,0,4,2,2,0.21381672599999998,354,354,no_gain
fine1,190,0,4,2,2,0.221735864,354,354,no_gain
fine1,196,0,4,2,2,0.229655002,354,354,no_gain
fine1,203,0,4,2,2,0.23757414000000002,354,354,no_gain
fine1,212,0,4,2,2,0.24549327799999998,354,354,no_gain
fine1,217,0,4,2,2,0.253412416,354,354,no_gain
fine1,225,0,4,2,2,0.261331554,354,354,no_gain
fine1,234,0,4,2,2,0.269250692,354,354,no_gain
fine1,239,0,4,2,2,0.27716983,354,356,no_gain
fine1,246,0,4,2,2,0.285088968,354,346,keep
fine1,50,1,1,6,2,0.063353104,346,346,no_gain
fine1,57,1,1,6,2,0.071272242,346,346,no_gain
fine1,63,1,1,6,2,0.07919137999999999,346,346,no_gain
fine1,70,1,1,6,2,0.087110518,346,346,no_gain
fine1,77,1,1,6,2,0.095029656,346,346,no_gain
fine1,84,1,1,6,2,0.10294879400000001,346,346,no_gain
fine1,91,1,1,6,2,0.110867932,346,346,no_gain
fine1,98,1,1,6,2,0.11878707000000001,346,346,no_gain
fine1,105,1,1,6,2,0.126706208,346,346,no_gain
fine1,112,1,1,6,2,0.134625346,346,346,no_gain
fine1,119,1,1,6,2,0.14254448400000003,346,346,no_gain
fine1,126,1,1,6,2,0.150463622,346,346,no_gain
fine1,133,1,1,6,2,0.15838276,346,346,no_gain
fine1,140,1,1,6,2,0.16630189799999998,346,346,no_gain
fine1,147,1,1,6,2,0.174221036,346,346,no_gain
fine1,154,1,1,6,2,0.182140174,346,346,no_gain
fine1,161,1,1,6,2,0.190059312,346,346,no_gain
fine1,168,1,1,6,2,0.19797845000000003,346,346,no_gain
fine1,175,1,1,6,2,0.20589758800000002,346,346,no_gain
fine1,183,1,1,6,2,0.21381672599999998,346,346,no_gain
fine1,190,1,1,6,2,0.221735864,346,346,no_gain
fine1,196,1,1,6,2,0.229655002,346,346,no_gain
fine1,203,1,1,6,2,0.23757414000000002,346,346,no_gain
fine1,212,1,1,6,2,0.24549327799999998,346,346,no_gain
fine1,217,1,1,6,2,0.253412416,346,346,no_gain
fine1,225,1,1,6,2,0.261331554,346,346,no_gain
fine1,234,1,1,6,2,0.269250692,346,346,no_gain
fine1,239,1,1,6,2,0.27716983,346,346,no_gain
fine1,50,0,4,8,2,0.063353104,346,346,no_gain
fine1,57,0,4,8,2,0.071272242,346,346,no_gain
fine1,63,0,4,8,2,0.07919137999999999,346,346,no_gain
fine1,70,0,4,8,2,0.087110518,346,346,no_gain
fine1,77,0,4,8,2,0.095029656,346,346,no_gain
fine1,84,0,4,8,2,0.10294879400000001,346,346,no_gain
fine1,91,0,4,8,2,0.110867932,346,346,no_gain
fine1,98,0,4,8,2,0.11878707000000001,346,346,no_gain
fine1,105,0,4,8,2,0.126706208,346,346,no_gain
fine1,112,0,4,8,2,0.134625346,346,346,no_gain
fine1,119,0,4,8,2,0.14254448400000003,346,346,no_gain
fine1,126,0,4,8,2,0.150463622,346,346,no_gain
fine1,133,0,4,8,2,0.15838276,346,346,no_gain
fine1,140,0,4,8,2,0.16630189799999998,346,346,no_gain
fine1,147,0,4,8,2,0.174221036,346,346,no_gain
fine1,154,0,4,8,2,0.182140174,346,346,no_gain
fine1,161,0,4,8,2,0.190059312,346,346,no_gain
fine1,168,0,4,8,2,0.19797845000000003,346,346,no_gain
fine1,175,0,4,8,2,0.20589758800000002,346,346,no_gain
fine1,183,0,4,8,2,0.21381672599999998,346,346,no_gain
fine1,190,0,4,8,2,0.221735864,346,346,no_gain
fine1,196,0,4,8,2,0.229655002,346,346,no_gain
fine1,203,0,4,8,2,0.23757414000000002,346,346,no_gain
fine1,212,0,4,8,2,0.24549327799999998,346,346,no_gain
fine1,217,0,4,8,2,0.253412416,346,346,no_gain
fine1,225,0,4,8,2,0.261331554,346,346,no_gain
fine1,234,0,4,8,2,0.269250692,346,346,no_gain
fine1,239,0,4,8,2,0.27716983,346,346,no_gain
fine1,248,1,2,7,0,0.0,346,346,no_gain
fine1,248,0,5,9,0,0.0,346,346,no_gain
```

Listing size disregarded: 0.09525 × 0.09525 × 0.29845 m vs scan 0.16748 × 0.088471 × 0.31677 m (category-size check).

Proxy geometry is approximate; local detail and openings may differ.
