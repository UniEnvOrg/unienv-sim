# ABO B07THCD6ZK: an amazon brand: movian arendsee, set of 2 bar stools

Initially keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

60 bounded convex pieces. Connected components subdivided by 5 axis-aligned cuts chosen to reduce excess hull volume; then 12 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

Original listing sold as a pack of 2. The scan depicts one intact item. No components were extracted; no pack weight is used.

## Guided split log

Bounded convex hulls: 48 → 60 (budget 64). Lost through-rays and signed premature hits: 17 → 9. Baseline covered scan area 1.6620464 of 1.6654634 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
depth-z,1524,early,9,9,0,-0.001987704836065557,12162,12162,no_gain
depth-z,1523,early,9,9,0,-0.005963114508196726,12162,12162,no_gain
depth-z,1525,early,9,9,0,0.001987704836065557,12162,12162,no_gain
depth-z,1522,early,9,9,0,-0.009938524180327868,12162,12162,no_gain
depth-z,1526,early,9,9,0,0.005963114508196726,12162,12162,no_gain
depth-z,1521,early,9,9,0,-0.01391393385245901,12162,12162,no_gain
depth-z,1527,early,9,9,0,0.009938524180327868,12162,12162,no_gain
depth-z,1520,early,9,9,0,-0.01788934352459018,12162,12162,no_gain
depth-z,1528,early,9,9,0,0.013913933852458982,12162,12162,no_gain
depth-z,1519,early,9,9,0,-0.021864753196721293,12162,12162,no_gain
depth-z,1529,early,9,9,0,0.01788934352459015,12162,12162,no_gain
depth-z,1518,early,9,9,0,-0.025840162868852462,12162,12162,no_gain
depth-z,1530,early,9,9,0,0.02186475319672132,12162,12162,no_gain
depth-z,1517,early,9,9,0,-0.02981557254098363,12162,12162,no_gain
depth-z,1531,early,9,9,0,0.025840162868852434,12162,12162,no_gain
depth-z,1516,early,9,9,0,-0.033790982213114745,12162,12162,no_gain
depth-z,1532,early,9,9,0,0.029815572540983604,12162,12162,no_gain
depth-z,1515,early,9,9,0,-0.037766391885245915,12162,12162,no_gain
depth-z,1533,early,9,9,0,0.03379098221311477,12162,12162,no_gain
depth-z,1636,early,9,9,0,-0.04174180155737703,12162,12162,no_gain
depth-z,1656,early,9,9,0,0.03776639188524589,12162,12162,no_gain
depth-z,1635,early,9,9,0,-0.0457172112295082,12162,12162,no_gain
depth-z,1657,early,9,9,0,0.041741801557377056,12162,12162,no_gain
depth-z,1634,early,9,9,0,-0.04969262090163934,12162,12162,no_gain
depth-z,1658,early,9,9,0,0.045717211229508226,12162,12162,no_gain
depth-z,1633,early,9,9,0,-0.05366803057377048,12162,12162,no_gain
depth-z,1659,early,9,9,0,0.04969262090163934,12162,12162,no_gain
depth-z,1632,early,9,9,0,-0.05764344024590165,12162,12162,no_gain
depth-z,1782,early,9,9,0,0.05366803057377045,12162,12162,no_gain
depth-z,1753,early,9,9,0,-0.06161884991803279,12162,12162,no_gain
depth-z,1783,early,9,9,0,0.05764344024590168,12162,12162,no_gain
depth-z,1752,early,9,9,0,-0.06559425959016393,12162,12162,no_gain
depth-z,1784,early,9,9,0,0.06161884991803279,12162,12162,no_gain
depth-z,1751,early,9,9,0,-0.06956966926229508,12162,12162,no_gain
depth-z,1907,early,9,9,0,0.0655942595901639,12162,12162,no_gain
depth-z,1872,early,9,9,0,-0.07354507893442622,12162,12162,no_gain
depth-z,1908,early,9,9,0,0.06956966926229513,12162,12162,no_gain
depth-z,1871,early,9,9,0,-0.07752048860655739,12162,12162,no_gain
depth-z,2031,early,9,9,0,0.07354507893442624,12162,12162,no_gain
depth-z,1992,early,9,9,0,-0.08149589827868853,12162,12162,no_gain
depth-z,2032,early,9,9,0,0.07752048860655736,12162,12162,no_gain
depth-z,1991,early,9,9,0,-0.08547130795081967,12162,12162,no_gain
depth-z,2033,early,9,9,0,0.08149589827868847,12162,12162,no_gain
depth-z,2112,early,9,9,0,-0.08944671762295081,12162,12162,no_gain
depth-z,2156,early,9,9,0,0.0854713079508197,12162,12162,no_gain
depth-z,2111,early,9,9,0,-0.09342212729508198,12162,12162,no_gain
depth-z,2157,early,9,9,0,0.08944671762295081,12162,12162,no_gain
depth-z,2232,early,9,9,0,-0.09739753696721312,12162,12162,no_gain
depth-z,2280,early,9,9,0,0.09342212729508192,12162,12162,no_gain
depth-z,2231,early,9,9,0,-0.10137294663934426,12162,12162,no_gain
depth-z,2403,early,9,9,0,0.09739753696721315,12162,12162,no_gain
depth-z,2352,early,9,9,0,-0.1053483563114754,12162,12162,no_gain
depth-z,2404,early,9,9,0,0.10137294663934426,12162,12162,no_gain
depth-z,2351,early,9,9,0,-0.10932376598360655,12162,12162,no_gain
depth-z,2527,early,9,9,0,0.10534835631147538,12162,12162,no_gain
depth-z,2472,early,9,9,0,-0.11329917565573769,12162,12162,no_gain
depth-z,2528,early,9,9,0,0.1093237659836066,12162,12162,no_gain
depth-z,2593,early,9,9,0,-0.11727458532786886,12162,12162,no_gain
depth-z,2651,early,9,9,0,0.11329917565573772,12162,12162,no_gain
depth-z,2592,early,9,9,0,-0.121249995,12162,12162,no_gain
depth-z,2774,early,9,9,0,0.11727458532786883,12162,12162,no_gain
depth-z,2713,early,9,9,0,-0.12522540467213114,12162,12162,no_gain
depth-z,2897,early,9,9,0,0.121249995,12162,12162,no_gain
depth-z,2834,early,9,9,0,-0.12920081434426228,12162,12162,no_gain
depth-z,2898,early,9,9,0,0.12522540467213117,12162,12162,no_gain
depth-z,2955,early,9,9,0,-0.13317622401639345,12162,12162,no_gain
depth-z,3021,early,9,9,0,0.12920081434426228,12162,12162,no_gain
depth-z,4540,early,9,9,0,-0.1371516336885246,12162,12162,no_gain
depth-z,4486,early,9,9,0,0.13317622401639345,12162,12162,no_gain
depth-z,4417,early,9,9,0,-0.14112704336065574,12162,12162,no_gain
depth-z,4487,early,9,9,0,0.13715163368852462,12162,12162,no_gain
depth-z,4294,early,9,9,0,-0.14510245303278688,12162,12162,no_gain
depth-z,4366,early,9,9,0,0.14112704336065574,12162,12162,no_gain
depth-z,4171,early,9,9,0,-0.14907786270491802,12162,12162,no_gain
depth-z,4245,early,9,9,0,0.14510245303278685,12162,12162,no_gain
depth-z,4048,early,9,9,0,-0.1530532723770492,12162,12162,no_gain
depth-z,4124,early,9,9,0,0.14907786270491802,12162,12162,no_gain
depth-z,3925,early,9,9,0,-0.15702868204918033,12162,12162,no_gain
depth-z,4003,early,9,9,0,0.1530532723770492,12162,12162,no_gain
depth-z,3802,early,9,9,0,-0.16100409172131147,12162,12162,no_gain
depth-z,3882,early,9,9,0,0.1570286820491803,12162,12162,no_gain
depth-z,3923,early,9,9,0,-0.16497950139344264,12162,12162,no_gain
depth-z,4127,early,9,9,0,0.16100409172131147,12162,12162,no_gain
depth-z,4044,early,9,9,0,-0.16895491106557375,12162,12162,no_gain
depth-z,4250,early,9,9,0,0.16497950139344264,12162,12162,no_gain
depth-z,4287,early,9,9,0,-0.17293032073770492,12162,12162,no_gain
depth-z,4373,early,9,9,0,0.16895491106557375,12162,12162,no_gain
depth-z,4408,early,9,9,0,-0.17690573040983607,12162,12162,no_gain
depth-z,4618,early,9,9,0,0.17293032073770492,12162,12162,no_gain
depth-z,4651,early,9,9,0,-0.1808811400819672,12162,12162,no_gain
depth-z,4741,early,9,9,0,0.1769057304098361,12162,12162,no_gain
depth-z,4894,early,9,9,0,-0.18485654975409838,12162,12162,no_gain
depth-z,4986,early,9,9,0,0.1808811400819672,12162,12162,no_gain
depth-z,5137,early,9,9,0,-0.1888319594262295,12162,12162,no_gain
depth-z,5231,early,9,9,0,0.18485654975409838,12162,12162,no_gain
depth-z,5380,early,9,9,0,-0.19280736909836066,12162,12162,no_gain
depth-z,5476,early,9,9,0,0.1888319594262295,12162,12162,no_gain
depth-z,5623,early,9,9,0,-0.1967827787704918,12162,12162,no_gain
depth-z,5721,early,9,9,0,0.19280736909836066,12162,12162,no_gain
depth-z,5988,early,9,9,0,-0.20075818844262294,12162,12162,no_gain
depth-z,6088,early,9,9,0,0.19678277877049183,12162,12162,no_gain
depth-z,6475,early,9,9,0,-0.2047335981147541,12162,12162,no_gain
depth-z,6577,early,9,9,0,0.20075818844262294,12162,12162,no_gain
depth-z,7206,early,9,9,0,-0.20870900778688525,12162,12162,no_gain
depth-z,7188,early,9,9,0,0.2047335981147541,12162,12162,no_gain
depth-z,12457,early,1,1,0,-0.1888319594262295,12162,11932,keep
depth+z,11147,early,2,49,0,-0.06161884991803279,11941,11500,keep
depth-z,14835,early,49,47,1,0.20923908478260872,10783,10151,keep
depth-z,15055,early,5,3,0,-0.0457172112295082,9836,9658,keep
depth+z,12489,early,3,51,1,0.13351446362318842,9677,9261,keep
depth-z,14920,early,6,54,0,-0.09739753696721312,8459,8458,keep
depth-z,15665,early,8,55,1,0.23713762942028987,8481,8293,keep
depth-z,15408,early,7,59,1,0.22916661666666666,8293,8182,keep
depth-z,15029,early,6,58,1,0.21721009753623183,8182,8082,keep
depth-z,13398,early,55,52,0,0.1570286820491803,8082,8055,keep
depth-z,13765,early,56,67,1,0.17336952739130435,8055,8045,keep
depth-z,11967,early,1,48,1,0.11757243811594204,8045,8039,keep
depth-z,11844,early,1,70,1,0.11358693173913043,8039,8039,no_gain
depth-z,11722,early,1,70,1,0.10960142536231882,8039,8039,no_gain
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: -z early 1402.20 cm² (61.191%), +z early 255.72 cm² (11.160%), -y early 181.28 cm² (7.285%), +x early 86.01 cm² (6.710%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.

The object wrapper applies a 90 degree rotation around Z to face +X.

This object has a fixed pose. The contact geometry is an approximation; no free-standing stability is assumed.

Product line: variant of `objects/abo/b07qtd914n`. The render and geometry use this listing’s own scan.
