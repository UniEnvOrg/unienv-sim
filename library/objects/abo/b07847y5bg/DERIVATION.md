# ABO B07847Y5BG: amazon brand - movian constance - 3-door shoe cabinet/cupboard/organizer, black & white london print

Initially keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

64 bounded convex pieces. Connected components subdivided by 12 axis-aligned cuts chosen to reduce excess hull volume; then 45 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 19 → 64 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 4.2184246 of 4.2184246 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
depth-z,8742,early,3,3,0,0.001994670691489342,5346,5346,no_gain
depth-z,8741,early,3,3,0,-0.0019946706914893975,5346,5346,no_gain
depth-z,8743,early,3,3,0,0.005984012074468137,5346,5346,no_gain
depth-z,8740,early,3,3,0,-0.005984012074468081,5346,5346,no_gain
depth-z,8744,early,3,3,0,0.00997335345744682,5346,5346,no_gain
depth-z,8739,early,3,3,0,-0.009973353457446765,5346,5346,no_gain
depth-z,8745,early,3,3,0,0.013962694840425505,5346,5346,no_gain
depth-z,8738,early,3,3,0,-0.01396269484042556,5346,5346,no_gain
depth-z,8746,early,3,3,0,0.017952036223404244,5346,5346,no_gain
depth-z,8737,early,3,3,0,-0.017952036223404244,5346,5346,no_gain
depth-z,8747,early,3,3,0,0.021941377606382984,5346,5346,no_gain
depth-z,8736,early,3,3,0,-0.021941377606382984,5346,5346,no_gain
depth-z,8748,early,3,3,0,0.025930718989361723,5346,5346,no_gain
depth-z,8735,early,3,3,0,-0.025930718989361667,5346,5346,no_gain
depth-z,8749,early,3,3,0,0.029920060372340407,5346,5346,no_gain
depth-z,8734,early,3,3,0,-0.029920060372340462,5346,5346,no_gain
depth-z,8750,early,3,3,0,0.033909401755319146,5346,5346,no_gain
depth-z,8733,early,3,3,0,-0.033909401755319146,5346,5346,no_gain
depth-z,8751,early,3,3,0,0.037898743138297886,5346,5346,no_gain
depth-z,8732,early,3,3,0,-0.037898743138297886,5346,5346,no_gain
depth-z,8752,early,3,3,0,0.041888084521276625,5346,5346,no_gain
depth-z,8731,early,3,3,0,-0.041888084521276625,5346,5346,no_gain
depth-z,8753,early,3,3,0,0.04587742590425531,5346,5346,no_gain
depth-z,8730,early,3,3,0,-0.04587742590425531,5346,5346,no_gain
depth-z,8754,early,3,3,0,0.04986676728723405,5346,5346,no_gain
depth-z,8729,early,3,3,0,-0.04986676728723405,5346,5346,no_gain
depth-z,8755,early,3,3,0,0.05385610867021279,5346,5346,no_gain
depth-z,8728,early,3,3,0,-0.05385610867021279,5346,5346,no_gain
depth-z,8756,early,3,3,0,0.05784545005319153,5346,5346,no_gain
depth-z,8727,early,3,3,0,-0.05784545005319147,5346,5346,no_gain
depth-z,8757,early,3,3,0,0.06183479143617021,5346,5346,no_gain
depth-z,8726,early,3,3,0,-0.06183479143617021,5346,5346,no_gain
depth-z,8758,early,3,3,0,0.0658241328191489,5346,5346,no_gain
depth-z,8725,early,3,3,0,-0.0658241328191489,5346,5346,no_gain
depth-z,8759,early,3,3,0,0.06981347420212769,5346,5346,no_gain
depth-z,8724,early,3,3,0,-0.06981347420212769,5346,5346,no_gain
depth-z,8760,early,3,3,0,0.07380281558510643,5346,5346,no_gain
depth-z,8723,early,3,3,0,-0.07380281558510637,5346,5346,no_gain
depth-z,8761,early,3,3,0,0.07779215696808511,5346,5346,no_gain
depth-z,8722,early,3,3,0,-0.07779215696808511,5346,5346,no_gain
depth-z,8762,early,3,3,0,0.0817814983510638,5346,5346,no_gain
depth-z,8721,early,3,3,0,-0.0817814983510638,5346,5346,no_gain
depth-z,8763,early,3,3,0,0.08577083973404254,5346,5346,no_gain
depth-z,8720,early,3,3,0,-0.08577083973404254,5346,5346,no_gain
depth-z,8764,early,3,3,0,0.08976018111702128,5346,5346,no_gain
depth-z,8719,early,3,3,0,-0.08976018111702128,5346,5346,no_gain
depth-z,8765,early,3,3,0,0.09374952250000002,5346,5346,no_gain
depth-z,8718,early,3,3,0,-0.09374952250000002,5346,5346,no_gain
depth-z,8766,early,3,3,0,0.0977388638829787,5346,5346,no_gain
depth-z,8717,early,3,3,0,-0.0977388638829787,5346,5346,no_gain
depth-z,8767,early,3,3,0,0.10172820526595744,5346,5346,no_gain
depth-z,8716,early,3,3,0,-0.10172820526595744,5346,5346,no_gain
depth-z,8768,early,3,3,0,0.10571754664893618,5346,5344,keep
depth-z,813,early,3,19,0,-0.1296535949468085,5344,5326,keep
depth-z,904,early,5,20,0,0.23337647090425534,5326,5274,keep
depth-z,784,early,3,21,0,-0.2453444950531915,5274,5235,keep
depth-z,11341,early,5,22,1,0.064062433375,5235,4133,keep
depth-z,11244,early,8,24,1,0.06093743662500001,4133,3836,keep
depth-z,11400,early,7,23,1,0.064062433375,3836,3209,keep
depth-z,11284,early,3,25,1,0.064062433375,3209,2971,keep
depth-z,11312,early,5,26,1,0.064062433375,2971,2420,keep
depth-z,12310,early,8,28,0,-0.01396269484042556,2420,2420,no_gain
depth-z,12309,early,8,28,0,-0.017952036223404244,2420,2420,no_gain
depth-z,12311,early,8,28,0,-0.009973353457446765,2420,2420,no_gain
depth-z,12312,early,8,28,0,-0.005984012074468081,2420,2420,no_gain
depth-z,12308,early,8,28,0,-0.021941377606382984,2420,2420,no_gain
depth-z,12313,early,8,28,0,-0.0019946706914893975,2420,2420,no_gain
depth-z,12307,early,8,28,0,-0.025930718989361667,2420,2420,no_gain
depth-z,12314,early,8,28,0,0.001994670691489342,2420,2420,no_gain
depth-z,12306,early,8,28,0,-0.029920060372340462,2420,2420,no_gain
depth-z,12305,early,8,28,0,-0.033909401755319146,2420,2420,no_gain
depth-z,12315,early,8,28,0,0.005984012074468137,2420,2420,no_gain
depth-z,12304,early,8,28,0,-0.037898743138297886,2420,2420,no_gain
depth-z,12316,early,8,28,0,0.00997335345744682,2420,2420,no_gain
depth-z,12317,early,8,28,0,0.013962694840425505,2420,2420,no_gain
depth-z,12303,early,8,28,0,-0.041888084521276625,2420,2420,no_gain
depth-z,12302,early,8,28,0,-0.04587742590425531,2420,2420,no_gain
depth-z,12318,early,8,28,0,0.017952036223404244,2420,2420,no_gain
depth-z,12301,early,8,28,0,-0.04986676728723405,2420,2420,no_gain
depth-z,12319,early,8,28,0,0.021941377606382984,2420,2420,no_gain
depth-z,12300,early,8,28,0,-0.05385610867021279,2420,2420,no_gain
depth-z,12320,early,8,28,0,0.025930718989361723,2420,2420,no_gain
depth-z,12299,early,8,28,0,-0.05784545005319147,2420,2420,no_gain
depth-z,12321,early,8,28,0,0.029920060372340407,2420,2420,no_gain
depth-z,12298,early,8,28,0,-0.06183479143617021,2420,2420,no_gain
depth-z,12322,early,8,28,0,0.033909401755319146,2420,2420,no_gain
depth-z,12297,early,8,28,0,-0.0658241328191489,2420,2420,no_gain
depth-z,12323,early,8,28,0,0.037898743138297886,2420,2420,no_gain
depth-z,12296,early,8,28,0,-0.06981347420212769,2420,2420,no_gain
depth-z,12324,early,8,28,0,0.041888084521276625,2420,2420,no_gain
depth-z,12295,early,8,28,0,-0.07380281558510637,2420,2420,no_gain
depth-z,12325,early,8,28,0,0.04587742590425531,2420,2420,no_gain
depth-z,12294,early,8,28,0,-0.07779215696808511,2420,2420,no_gain
depth-z,12326,early,8,28,0,0.04986676728723405,2420,2420,no_gain
depth-z,12293,early,8,28,0,-0.0817814983510638,2420,2420,no_gain
depth-z,12327,early,8,28,0,0.05385610867021279,2420,2420,no_gain
depth-z,12292,early,8,28,0,-0.08577083973404254,2420,2420,no_gain
depth-z,12328,early,8,28,0,0.05784545005319153,2420,2420,no_gain
depth-z,12291,early,8,28,0,-0.08976018111702128,2420,2420,no_gain
depth-z,12329,early,8,28,0,0.06183479143617021,2420,2420,no_gain
depth-z,12330,early,8,28,0,0.0658241328191489,2420,2420,no_gain
depth-z,12290,early,8,28,0,-0.09374952250000002,2420,2420,no_gain
depth-z,12289,early,8,28,0,-0.0977388638829787,2420,2420,no_gain
depth-z,12331,early,8,28,0,0.06981347420212769,2420,2420,no_gain
depth-z,12288,early,8,28,0,-0.10172820526595744,2420,2420,no_gain
depth-z,12332,early,8,28,0,0.07380281558510643,2420,2420,no_gain
depth-z,12287,early,8,28,0,-0.10571754664893618,2420,2420,no_gain
depth-z,12333,early,8,28,0,0.07779215696808511,2420,2420,no_gain
depth-z,12334,early,8,28,0,0.0817814983510638,2420,2420,no_gain
depth-z,12286,early,8,28,0,-0.10970688803191492,2420,2420,no_gain
depth-z,12285,early,8,28,0,-0.1136962294148936,2420,2420,no_gain
depth-z,12335,early,8,28,0,0.08577083973404254,2420,2420,no_gain
depth-z,12284,early,8,28,0,-0.11768557079787234,2420,2420,no_gain
depth-z,12336,early,8,28,0,0.08976018111702128,2420,2420,no_gain
depth-z,12283,early,8,28,0,-0.12167491218085108,2420,2420,no_gain
depth-z,12337,early,8,28,0,0.09374952250000002,2420,2420,no_gain
depth-z,12338,early,8,28,0,0.0977388638829787,2420,2420,no_gain
depth-z,12282,early,8,28,0,-0.1256642535638298,2420,2420,no_gain
depth-z,12281,early,8,28,0,-0.1296535949468085,2420,,degenerate
depth-z,12339,early,8,28,0,0.10172820526595744,2420,2420,no_gain
depth-z,11449,early,12,30,0,0.30119527441489363,2420,2358,keep
depth-z,11297,early,4,34,0,-0.30518461579787237,2358,2304,keep
depth-z,12355,early,11,32,0,0.16555766739361705,2304,2304,no_gain
depth-z,12356,early,11,32,0,0.16954700877659573,2304,2304,no_gain
depth-z,12354,early,11,32,0,0.16156832601063825,2304,2304,no_gain
depth-z,12357,early,11,32,0,0.17353635015957453,2304,2304,no_gain
depth-z,12353,early,11,32,0,0.15757898462765957,2304,2304,no_gain
depth-z,12358,early,11,32,0,0.1775256915425532,2304,2304,no_gain
depth-z,12352,early,11,32,0,0.15358964324468088,2304,2304,no_gain
depth-z,12359,early,11,32,0,0.1815150329255319,2304,2304,no_gain
depth-z,12351,early,11,32,0,0.1496003018617021,2304,2304,no_gain
depth-z,12360,early,11,32,0,0.1855043743085107,2304,2304,no_gain
depth-z,12350,early,11,32,0,0.1456109604787234,2304,2304,no_gain
depth-z,12361,early,11,32,0,0.18949371569148937,2304,2304,no_gain
depth-z,12349,early,11,32,0,0.14162161909574472,2304,2304,no_gain
depth-z,12362,early,11,32,0,0.19348305707446806,2304,2304,no_gain
depth-z,12348,early,11,32,0,0.13763227771276604,2304,2304,no_gain
depth-z,12363,early,11,32,0,0.19747239845744674,2304,2304,no_gain
depth-z,12347,early,11,32,0,0.13364293632978724,2304,2304,no_gain
depth-z,12364,early,11,32,0,0.20146173984042554,2304,2304,no_gain
depth-z,12346,early,11,32,0,0.12965359494680845,2304,2304,no_gain
depth-z,12365,early,11,32,0,0.20545108122340433,2304,2304,no_gain
depth-z,12345,early,11,32,0,0.12566425356382976,2304,2304,no_gain
depth-z,12366,early,11,32,0,0.20944042260638301,2304,2304,no_gain
depth-z,12344,early,11,32,0,0.12167491218085108,2304,2304,no_gain
depth-z,12367,early,11,32,0,0.2134297639893617,2304,2304,no_gain
depth-z,12368,early,11,32,0,0.21741910537234038,2304,2304,no_gain
depth-z,12343,early,11,32,0,0.11768557079787229,2304,2304,no_gain
depth-z,12342,early,11,32,0,0.1136962294148936,2304,2304,no_gain
depth-z,12369,early,11,32,0,0.22140844675531918,2304,2304,no_gain
depth-z,12341,early,11,32,0,0.10970688803191492,2304,,degenerate
depth-z,12370,early,11,32,0,0.22539778813829786,2304,2304,no_gain
depth-z,12340,early,11,32,0,0.10571754664893618,2304,,degenerate
depth-z,12371,early,11,32,0,0.22938712952127654,2304,2304,no_gain
depth-z,12266,early,7,36,0,-0.18949371569148935,2304,2304,no_gain
depth-z,12267,early,7,36,0,-0.18550437430851063,2304,2304,no_gain
depth-z,12265,early,7,36,0,-0.19348305707446808,2304,2304,no_gain
depth-z,12268,early,7,36,0,-0.18151503292553195,2304,2304,no_gain
depth-z,12264,early,7,36,0,-0.1974723984574468,2304,2304,no_gain
depth-z,12269,early,7,36,0,-0.17752569154255318,2304,2304,no_gain
depth-z,12263,early,7,36,0,-0.20146173984042554,2304,2304,no_gain
depth-z,12270,early,7,36,0,-0.1735363501595745,2304,2304,no_gain
depth-z,12262,early,7,36,0,-0.20545108122340427,2304,2304,no_gain
depth-z,12271,early,7,36,0,-0.16954700877659576,2304,2304,no_gain
depth-z,12261,early,7,36,0,-0.209440422606383,2304,2304,no_gain
depth-z,12272,early,7,36,0,-0.16555766739361705,2304,2304,no_gain
depth-z,12260,early,7,36,0,-0.2134297639893617,2304,2304,no_gain
depth-z,12273,early,7,36,0,-0.1615683260106383,2304,2304,no_gain
depth-z,12259,early,7,36,0,-0.21741910537234044,2304,2304,no_gain
depth-z,12274,early,7,36,0,-0.1575789846276596,2304,2304,no_gain
depth-z,12258,early,7,36,0,-0.22140844675531915,2304,2304,no_gain
depth-z,12275,early,7,36,0,-0.15358964324468086,2304,2304,no_gain
depth-z,12257,early,7,36,0,-0.2253977881382979,2304,2304,no_gain
depth-z,12276,early,7,36,0,-0.14960030186170215,2304,2304,no_gain
depth-z,12256,early,7,36,0,-0.2293871295212766,2304,2304,no_gain
depth-z,12277,early,7,36,0,-0.1456109604787234,2304,2304,no_gain
depth-z,12255,early,7,36,0,-0.23337647090425534,2304,2304,no_gain
depth-z,12278,early,7,36,0,-0.1416216190957447,2304,2304,no_gain
depth-z,12254,early,7,36,0,-0.23736581228723405,2304,2304,no_gain
depth-z,12279,early,7,36,0,-0.13763227771276595,2304,2304,no_gain
depth-z,12253,early,7,36,0,-0.2413551536702128,2304,2304,no_gain
depth-z,12280,early,7,36,0,-0.13364293632978724,2304,,degenerate
depth-z,12252,early,7,36,0,-0.2453444950531915,2304,,degenerate
depth-z,11457,early,14,38,0,0.3331100054787233,2304,2276,keep
depth-z,9780,early,3,33,1,0.039062459375,2276,2223,keep
depth-z,12192,early,14,37,0,0.26529120196808503,2208,2208,no_gain
depth-z,12191,early,14,37,0,0.26130186058510635,2208,2208,no_gain
depth-z,12193,early,14,37,0,0.26928054335106383,2208,2208,no_gain
depth-z,12190,early,14,37,0,0.25731251920212767,2208,2208,no_gain
depth-z,12194,early,14,37,0,0.2732698847340426,2208,2208,no_gain
depth-z,12189,early,14,37,0,0.253323177819149,2208,2208,no_gain
depth-z,12195,early,14,37,0,0.2772592261170213,2208,2208,no_gain
depth-z,12188,early,14,37,0,0.2493338364361702,2208,2208,no_gain
depth-z,12196,early,14,37,0,0.2812485675,2208,2208,no_gain
depth-z,12187,early,14,37,0,0.2453444950531915,2208,2208,no_gain
depth-z,12197,early,14,37,0,0.2852379088829788,2208,2208,no_gain
depth-z,12186,early,14,37,0,0.24135515367021282,2208,2208,no_gain
depth-z,12198,early,14,37,0,0.28922725026595747,2208,2208,no_gain
depth-z,12185,early,14,37,0,0.23736581228723402,2208,2208,no_gain
depth-z,12199,early,14,37,0,0.29321659164893615,2208,2208,no_gain
depth-z,12184,early,14,37,0,0.23337647090425534,2208,,degenerate
depth-z,12200,early,14,37,0,0.29720593303191484,2208,2208,no_gain
depth-z,11290,early,5,39,0,-0.3331100054787234,2208,2183,keep
depth-z,10133,early,14,29,1,0.042187456124999995,2183,2149,keep
depth-z,12989,early,7,40,1,0.09218740412499998,2152,2062,keep
depth-z,12657,early,10,36,0,-0.1296535949468085,2062,,degenerate
depth-z,9786,early,4,44,0,-0.3331100054787234,2062,1977,keep
depth-z,13141,early,19,41,1,0.09218740412499998,1977,1921,keep
depth-z,12773,early,21,42,1,0.08593741062499999,1927,1908,keep
depth-z,10140,early,17,48,0,0.32912066409574475,1910,,degenerate
depth-z,10141,early,17,48,0,0.3331100054787233,1910,,degenerate
depth-z,10139,early,17,48,0,0.32513132271276596,1910,,degenerate
depth-z,10142,early,17,48,0,0.3370993468617021,1910,,degenerate
depth-z,10138,early,17,48,0,0.32114198132978716,1910,,degenerate
depth-z,10143,early,17,48,0,0.3410886882446808,1910,,degenerate
depth-z,10137,early,17,48,0,0.3171526399468086,1910,,degenerate
depth-z,10144,early,17,48,0,0.3450780296276596,1910,,degenerate
depth-z,10136,early,17,48,0,0.3131632985638298,1910,,degenerate
depth-z,10145,early,17,48,0,0.3490673710106384,1910,1836,keep
depth-z,12788,early,6,45,1,0.08906240737499999,1836,1809,keep
depth-z,12982,early,8,46,1,0.09218740412499998,1809,1768,keep
depth-z,13372,early,11,50,0,-0.27725922611702125,1768,1767,keep
depth-z,9575,early,19,47,1,0.032812465875,1767,1756,keep
depth-z,12964,early,27,56,0,0.3450780296276596,1760,1755,keep
depth-z,12978,early,7,60,0,-0.3490673710106383,1755,1750,keep
depth-z,11274,early,27,55,0,0.35305671239361697,1750,1724,keep
depth-z,13560,early,13,64,1,0.10156239437499998,1724,1710,keep
depth-z,11285,early,6,59,0,-0.353056712393617,1713,1688,keep
depth-z,13553,early,13,63,1,0.10156239437499998,1688,1671,keep
depth-z,13705,early,29,54,1,0.10156239437499998,1671,1655,keep
depth-z,9216,early,3,43,1,0.029687469125000004,1655,1654,keep
depth-z,9578,early,25,66,0,0.3370993468617021,1662,,degenerate
depth-z,9579,early,25,66,0,0.3410886882446808,1662,,degenerate
depth-z,9577,early,25,66,0,0.3331100054787233,1662,,degenerate
depth-z,9580,early,25,66,0,0.3450780296276596,1662,,degenerate
depth-z,9576,early,25,66,0,0.32912066409574475,1662,,degenerate
depth-z,9581,early,25,66,0,0.3490673710106384,1662,1635,keep
depth-z,13734,early,12,62,1,0.10468739112499997,1635,1614,keep
depth-z,13528,early,37,68,1,0.09843739762499998,1614,,degenerate
depth-z,13716,early,37,68,1,0.10156239437499998,1614,,degenerate
depth-z,13340,early,37,68,1,0.09531240087499998,1614,,degenerate
depth-z,13904,early,37,68,1,0.10468739112499997,1614,,degenerate
depth-z,13153,early,37,68,1,0.09218740412499998,1614,,degenerate
depth-z,14092,early,37,68,1,0.10781238787499997,1614,,degenerate
depth-z,12966,early,37,68,1,0.08906240737499999,1614,,degenerate
depth-z,9781,early,5,51,0,-0.353056712393617,1614,1598,keep
depth-z,13352,early,10,69,1,0.09843739762499998,1560,,degenerate
depth-z,13164,early,10,69,1,0.09531240087499998,1560,,degenerate
depth-z,13540,early,10,69,1,0.10156239437499998,1560,1560,no_gain
depth-z,12976,early,10,69,1,0.09218740412499998,1560,,degenerate
depth-z,13728,early,10,69,1,0.10468739112499997,1560,,degenerate
depth-z,12788,early,10,69,1,0.08906240737499999,1560,,degenerate
depth-z,13916,early,10,69,1,0.10781238787499997,1560,,degenerate
depth-z,13543,early,11,70,1,0.10156239437499998,1560,1551,keep
depth-z,13751,early,20,74,0,-0.2652912019680851,1551,1551,no_gain
depth-z,13752,early,20,74,0,-0.2613018605851064,1551,1551,no_gain
depth-z,13750,early,20,74,0,-0.26928054335106383,1551,1551,no_gain
depth-z,13753,early,20,74,0,-0.25731251920212767,1551,1551,no_gain
depth-z,13749,early,20,74,0,-0.27326988473404257,1551,1551,no_gain
depth-z,13754,early,20,74,0,-0.2533231778191489,1551,1551,no_gain
depth-z,13748,early,20,74,0,-0.27725922611702125,1551,,degenerate
depth-z,13755,early,20,74,0,-0.24933383643617021,1551,1551,no_gain
depth-z,13896,early,35,80,0,0.3131632985638298,1551,1551,no_gain
depth-z,13897,early,35,80,0,0.3171526399468086,1551,1551,no_gain
depth-z,13895,early,35,80,0,0.3091739571808511,1551,1551,no_gain
depth-z,13898,early,35,80,0,0.32114198132978716,1551,1551,no_gain
depth-z,13894,early,35,80,0,0.3051846157978723,1551,1551,no_gain
depth-z,13899,early,35,80,0,0.32513132271276596,1551,1551,no_gain
depth-z,13893,early,35,80,0,0.30119527441489363,1551,,degenerate
depth-z,13900,early,35,80,0,0.32912066409574475,1551,1551,no_gain
depth-z,13713,early,38,67,1,0.10156239437499998,1551,1542,keep
depth-z,13744,early,18,78,0,-0.29321659164893615,1542,1542,no_gain
depth-z,13743,early,18,78,0,-0.2972059330319149,1542,1542,no_gain
depth-z,13745,early,18,78,0,-0.2892272502659574,1542,1542,no_gain
depth-z,13746,early,18,78,0,-0.28523790888297873,1542,1542,no_gain
depth-z,13742,early,18,78,0,-0.30119527441489363,1542,1542,no_gain
depth-z,13747,early,18,78,0,-0.2812485675,1542,1542,no_gain
depth-z,13741,early,18,78,0,-0.30518461579787237,1542,,degenerate
depth-z,9203,early,27,65,1,0.026562472375000007,1542,,degenerate
depth-z,9391,early,27,65,1,0.029687469125000004,1542,1540,keep
depth-z,12027,early,38,72,1,0.073437423625,1542,1542,no_gain
depth-z,11839,early,38,72,1,0.070312426875,1542,1542,no_gain
depth-z,12215,early,38,72,1,0.076562420375,1542,1542,no_gain
depth-z,11651,early,38,72,1,0.067187430125,1542,1542,no_gain
depth-z,12403,early,38,72,1,0.07968741712499999,1542,1542,no_gain
depth-z,11463,early,38,72,1,0.064062433375,1542,1542,no_gain
depth-z,12591,early,38,72,1,0.08281241387499999,1542,1542,no_gain
depth-z,11275,early,38,72,1,0.06093743662500001,1542,,degenerate
depth-z,12779,early,38,72,1,0.08593741062499999,1542,,degenerate
depth-z,11848,early,8,75,1,0.073437423625,1542,1542,no_gain
depth-z,12036,early,8,75,1,0.076562420375,1542,1542,no_gain
depth-z,11660,early,8,75,1,0.070312426875,1542,1542,no_gain
depth-z,12224,early,8,75,1,0.07968741712499999,1542,1542,no_gain
depth-z,11472,early,8,75,1,0.067187430125,1542,1542,no_gain
depth-z,12412,early,8,75,1,0.08281241387499999,1542,1542,no_gain
depth-z,11284,early,8,75,1,0.064062433375,1542,,degenerate
depth-z,12600,early,8,75,1,0.08593741062499999,1542,1542,no_gain
depth-z,13925,early,15,86,0,-0.3211419813297872,1542,1542,no_gain
depth-z,13926,early,15,86,0,-0.31715263994680853,1542,1542,no_gain
depth-z,13924,early,15,86,0,-0.32513132271276596,1542,1542,no_gain
depth-z,13927,early,15,86,0,-0.3131632985638298,1542,1542,no_gain
depth-z,13923,early,15,86,0,-0.3291206640957447,1542,1542,no_gain
depth-z,13922,early,15,86,0,-0.3331100054787234,1542,,degenerate
depth-z,13928,early,15,86,0,-0.30917395718085106,1542,1542,no_gain
depth-z,10532,early,5,87,1,0.05156244637499999,1542,,degenerate
depth-z,10720,early,5,87,1,0.054687443124999985,1542,,degenerate
depth-z,10344,early,5,87,1,0.04843744962499999,1542,,degenerate
depth-z,10908,early,5,87,1,0.05781243987499998,1542,,degenerate
depth-z,10156,early,5,87,1,0.04531245287499999,1542,,degenerate
depth-z,9968,early,5,87,1,0.042187456124999995,1542,,degenerate
depth-z,11096,early,5,87,1,0.06093743662500001,1542,,degenerate
depth-z,9392,early,28,94,0,0.3450780296276596,1542,,degenerate
depth-z,9391,early,28,94,0,0.3410886882446808,1542,,degenerate
depth-z,9393,early,28,94,0,0.3490673710106384,1542,1539,keep
depth-z,12779,early,42,68,1,0.08593741062499999,1539,,degenerate
depth-z,9018,early,27,93,0,0.35305671239361697,1539,1530,keep
depth-z,13901,early,42,92,1,0.10468739112499997,1530,1527,keep
depth-z,13731,early,12,90,1,0.10468739112499997,1527,1520,keep
depth-z,10147,early,35,58,0,0.35704605377659576,1520,1514,keep
depth-z,13918,early,13,102,1,0.10781238787499997,1510,1506,keep
depth-z,14089,early,46,100,1,0.10781238787499997,1477,1474,keep
```

## Depth clearance

Preliminary decomposition screen (ABO-depth6-v2): six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: -z early 666.47 cm² (37.084%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.

Separate variant of `objects/abo/b07gfdzwms`. Built from own scan with independently fitted collider.

## Release ray checks

ABO-horizontal-v2 and ABO-depth6-v3: intersect each convex proxy as closed half-spaces separately and combine the nearest and farthest valid intersections. This includes contacts at shared cuts. Unchanged horizontal grids, 18 mm through-loss and 50 mm early-hit criteria; no exclusion of narrow slits. Six orthographic first-hit depth views, ~4 mm pitch (80–480 cells per axis). For hits >50 mm early or late, independently by sign, hold if any 4-connected component exceeds 470 cm² or 6% of projected visual hits, or if the total exceeds 15.5% in any view.

The object wrapper applies a 90 degree rotation around Z to face +X.

This object has a fixed pose. The contact geometry is an approximation; no free-standing stability is assumed.
