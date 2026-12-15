# ABO B07THRFVKJ: an amazon brand: movian arendsee, set of 2 bar stools

Initially keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

55 bounded convex pieces. Connected components subdivided by 7 axis-aligned cuts chosen to reduce excess hull volume; then 7 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

Original listing sold as a pack of 2. The scan depicts one intact item. No components were extracted; no pack weight is used.

## Guided split log

Bounded convex hulls: 48 → 55 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 1.6370412 of 1.6388749 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
depth-z,1280,early,11,11,0,-0.001987704836065557,8331,8331,no_gain
depth-z,1279,early,11,11,0,-0.005963114508196726,8331,8331,no_gain
depth-z,1281,early,11,11,0,0.001987704836065557,8331,8331,no_gain
depth-z,1278,early,11,11,0,-0.009938524180327868,8331,8331,no_gain
depth-z,1282,early,11,11,0,0.005963114508196726,8331,8331,no_gain
depth-z,1277,early,11,11,0,-0.01391393385245901,8331,8331,no_gain
depth-z,1283,early,11,11,0,0.009938524180327868,8331,8331,no_gain
depth-z,1276,early,11,11,0,-0.01788934352459018,8331,8331,no_gain
depth-z,1284,early,11,11,0,0.013913933852458982,8331,8331,no_gain
depth-z,1275,early,11,11,0,-0.021864753196721293,8331,8331,no_gain
depth-z,1285,early,11,11,0,0.01788934352459015,8331,8331,no_gain
depth-z,1274,early,11,11,0,-0.025840162868852462,8331,8331,no_gain
depth-z,1408,early,11,11,0,0.02186475319672132,8331,8331,no_gain
depth-z,1395,early,11,11,0,-0.02981557254098363,8331,8331,no_gain
depth-z,1409,early,11,11,0,0.025840162868852434,8331,8331,no_gain
depth-z,1394,early,11,11,0,-0.033790982213114745,8331,8331,no_gain
depth-z,1410,early,11,11,0,0.029815572540983604,8331,8331,no_gain
depth-z,1393,early,11,11,0,-0.037766391885245915,8331,8331,no_gain
depth-z,1411,early,11,11,0,0.03379098221311477,8331,8331,no_gain
depth-z,1392,early,11,11,0,-0.04174180155737703,8331,8331,no_gain
depth-z,1412,early,11,11,0,0.03776639188524589,8331,8331,no_gain
depth-z,1391,early,11,11,0,-0.0457172112295082,8331,8331,no_gain
depth-z,1413,early,11,11,0,0.041741801557377056,8331,8331,no_gain
depth-z,1390,early,11,11,0,-0.04969262090163934,8331,8331,no_gain
depth-z,1536,early,11,11,0,0.045717211229508226,8331,8331,no_gain
depth-z,1511,early,11,11,0,-0.05366803057377048,8331,8331,no_gain
depth-z,1537,early,11,11,0,0.04969262090163934,8331,8331,no_gain
depth-z,1510,early,11,11,0,-0.05764344024590165,8331,8331,no_gain
depth-z,1538,early,11,11,0,0.05366803057377045,8331,8331,no_gain
depth-z,1509,early,11,11,0,-0.06161884991803279,8331,8331,no_gain
depth-z,1539,early,11,11,0,0.05764344024590168,8331,8331,no_gain
depth-z,1630,early,11,11,0,-0.06559425959016393,8331,8331,no_gain
depth-z,1662,early,11,11,0,0.06161884991803279,8331,8331,no_gain
depth-z,1629,early,11,11,0,-0.06956966926229508,8331,8331,no_gain
depth-z,1663,early,11,11,0,0.0655942595901639,8331,8331,no_gain
depth-z,1628,early,11,11,0,-0.07354507893442622,8331,8331,no_gain
depth-z,1664,early,11,11,0,0.06956966926229513,8331,8331,no_gain
depth-z,1749,early,11,11,0,-0.07752048860655739,8331,8331,no_gain
depth-z,1787,early,11,11,0,0.07354507893442624,8331,8331,no_gain
depth-z,1748,early,11,11,0,-0.08149589827868853,8331,8331,no_gain
depth-z,1788,early,11,11,0,0.07752048860655736,8331,8331,no_gain
depth-z,1747,early,11,11,0,-0.08547130795081967,8331,8331,no_gain
depth-z,1911,early,11,11,0,0.08149589827868847,8331,8331,no_gain
depth-z,1868,early,11,11,0,-0.08944671762295081,8331,8331,no_gain
depth-z,1912,early,11,11,0,0.0854713079508197,8331,8331,no_gain
depth-z,1867,early,11,11,0,-0.09342212729508198,8331,8331,no_gain
depth-z,2035,early,11,11,0,0.08944671762295081,8331,8331,no_gain
depth-z,1988,early,11,11,0,-0.09739753696721312,8331,8331,no_gain
depth-z,2036,early,11,11,0,0.09342212729508192,8331,8331,no_gain
depth-z,1987,early,11,11,0,-0.10137294663934426,8331,8331,no_gain
depth-z,2159,early,11,11,0,0.09739753696721315,8331,8331,no_gain
depth-z,2108,early,11,11,0,-0.1053483563114754,8331,8331,no_gain
depth-z,2160,early,11,11,0,0.10137294663934426,8331,8331,no_gain
depth-z,2107,early,11,11,0,-0.10932376598360655,8331,8331,no_gain
depth-z,2283,early,11,11,0,0.10534835631147538,8331,8331,no_gain
depth-z,2228,early,11,11,0,-0.11329917565573769,8331,8331,no_gain
depth-z,2284,early,11,11,0,0.1093237659836066,8331,8331,no_gain
depth-z,2349,early,11,11,0,-0.11727458532786886,8331,8331,no_gain
depth-z,2407,early,11,11,0,0.11329917565573772,8331,8331,no_gain
depth-z,2348,early,11,11,0,-0.121249995,8331,8331,no_gain
depth-z,2530,early,11,11,0,0.11727458532786883,8331,8331,no_gain
depth-z,2469,early,11,11,0,-0.12522540467213114,8331,8331,no_gain
depth-z,2531,early,11,11,0,0.121249995,8331,8331,no_gain
depth-z,2590,early,11,11,0,-0.12920081434426228,8331,8331,no_gain
depth-z,2654,early,11,11,0,0.12522540467213117,8331,8331,no_gain
depth-z,2589,early,11,11,0,-0.13317622401639345,8331,8331,no_gain
depth-z,2777,early,11,11,0,0.12920081434426228,8331,8331,no_gain
depth-z,2710,early,11,11,0,-0.1371516336885246,8331,8331,no_gain
depth-z,4364,early,11,11,0,0.13317622401639345,8331,8331,no_gain
depth-z,4295,early,11,11,0,-0.14112704336065574,8331,8331,no_gain
depth-z,4243,early,11,11,0,0.13715163368852462,8331,8331,no_gain
depth-z,4172,early,11,11,0,-0.14510245303278688,8331,8331,no_gain
depth-z,4244,early,11,11,0,0.14112704336065574,8331,8331,no_gain
depth-z,4049,early,11,11,0,-0.14907786270491802,8331,8331,no_gain
depth-z,4123,early,11,11,0,0.14510245303278685,8331,8331,no_gain
depth-z,3926,early,11,11,0,-0.1530532723770492,8331,8331,no_gain
depth-z,4002,early,11,11,0,0.14907786270491802,8331,8331,no_gain
depth-z,3803,early,11,11,0,-0.15702868204918033,8331,8331,no_gain
depth-z,3881,early,11,11,0,0.1530532723770492,8331,8331,no_gain
depth-z,3680,early,11,11,0,-0.16100409172131147,8331,8331,no_gain
depth-z,3760,early,11,11,0,0.1570286820491803,8331,8331,no_gain
depth-z,3557,early,11,11,0,-0.16497950139344264,8331,8331,no_gain
depth-z,3761,early,11,11,0,0.16100409172131147,8331,8331,no_gain
depth-z,3800,early,11,11,0,-0.16895491106557375,8331,8331,no_gain
depth-z,3884,early,11,11,0,0.16497950139344264,8331,8331,no_gain
depth-z,3921,early,11,11,0,-0.17293032073770492,8331,8331,no_gain
depth-z,4007,early,11,11,0,0.16895491106557375,8331,8331,no_gain
depth-z,4042,early,11,11,0,-0.17690573040983607,8331,8331,no_gain
depth-z,4252,early,11,11,0,0.17293032073770492,8331,8331,no_gain
depth-z,4285,early,11,11,0,-0.1808811400819672,8331,8331,no_gain
depth-z,4375,early,11,11,0,0.1769057304098361,8331,8331,no_gain
depth-z,4528,early,11,11,0,-0.18485654975409838,8331,8331,no_gain
depth-z,4620,early,11,11,0,0.1808811400819672,8331,8331,no_gain
depth-z,4649,early,11,11,0,-0.1888319594262295,8331,8331,no_gain
depth-z,4865,early,11,11,0,0.18485654975409838,8331,8331,no_gain
depth-z,4892,early,11,11,0,-0.19280736909836066,8331,8331,no_gain
depth-z,5110,early,11,11,0,0.1888319594262295,8331,8331,no_gain
depth-z,5257,early,11,11,0,-0.1967827787704918,8331,8331,no_gain
depth-z,5355,early,11,11,0,0.19280736909836066,8331,8331,no_gain
depth-z,5500,early,11,11,0,-0.20075818844262294,8331,8331,no_gain
depth-z,5600,early,11,11,0,0.19678277877049183,8331,8331,no_gain
depth-z,5987,early,11,11,0,-0.2047335981147541,8331,8331,no_gain
depth-z,6089,early,11,11,0,0.20075818844262294,8331,8331,no_gain
depth-z,6474,early,11,11,0,-0.20870900778688525,8331,8331,no_gain
depth-z,6456,early,11,11,0,0.2047335981147541,8331,8331,no_gain
depth-z,7433,early,11,11,0,0.20870900778688523,8331,8331,no_gain
depth-z,14575,early,0,0,0,-0.01391393385245901,8331,8288,keep
depth-z,14942,early,1,49,1,0.2132246299275362,8292,8230,keep
depth-z,14445,early,0,48,1,0.19728260152173915,8230,8209,keep
depth-z,11825,early,8,5,1,0.1096014452898551,8210,8206,keep
depth-z,12210,early,0,52,0,-0.20075818844262294,8206,8203,keep
depth-z,13523,early,15,10,0,0.16895491106557375,8203,8202,keep
depth-z,13924,early,1,57,0,-0.17690573040983607,8202,8201,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: -z early 1319.97 cm² (57.344%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.

The object wrapper applies a 90 degree rotation around Z to face +X.

This object has a fixed pose. The contact geometry is an approximation; no free-standing stability is assumed.

Product line: variant of `objects/abo/b07qtd914n`. The render and geometry use this listing’s own scan.
