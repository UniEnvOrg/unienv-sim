# ABO B077PR596W: amazon brand - movian constance - 3-door shoe cabinet/cupboard/organizer, black & white new york print

Initially keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

46 bounded convex pieces. Connected components subdivided by 0 axis-aligned cuts chosen to reduce excess hull volume; then 39 additional lost opening / premature-hit guided plane cuts on assigned source faces. Retained 100.000% of the baseline covered scan area. Small trims omitted; very thin surfaces thickened up to 0.3 mm per side, and near-floor vertices within 0.65 mm snapped to the scan floor. Support height and openings checked against the scan. No joint motion.

Fixed object: no free joint, mass or inertia is authored. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

## Support and clearance

ABO-visual-sweep-v1: sweep a 12 mm radius sphere vertically onto the visual triangles at the support XY, release 20 mm above first tangency after checking for initial proxy contacts, and compare the settled bottom with the visual target (absolute error <15 mm). At an obstructed release, use the nearest clear support within two grid steps or fail.

## Guided split log

Bounded convex hulls: 7 → 46 (budget 64). Lost through-rays and signed premature hits: 0 → 0. Baseline covered scan area 4.2909514 of 4.2909514 m²; 100.00000% of that coverage retained.

Cuts perpendicular to a transverse axis through the offending ray, re-hulling each side on assigned scan faces. Each row lists a trial; only `keep` changes the proxy. Placed frame, axes 0=X, 1=Y, 2=Z; span=through loss, 0/1=low/high side early hit.

```csv
grid,row,loss,hull_index,hull_uid,axis,plane_m,lost_before,lost_trial,decision
depth-z,8742,early,0,0,0,0.001994670691489342,5346,5346,no_gain
depth-z,8741,early,0,0,0,-0.0019946706914893975,5346,5346,no_gain
depth-z,8743,early,0,0,0,0.005984012074468137,5346,5346,no_gain
depth-z,8740,early,0,0,0,-0.005984012074468081,5346,5346,no_gain
depth-z,8744,early,0,0,0,0.00997335345744682,5346,5346,no_gain
depth-z,8739,early,0,0,0,-0.009973353457446765,5346,5346,no_gain
depth-z,8745,early,0,0,0,0.013962694840425505,5346,5346,no_gain
depth-z,8738,early,0,0,0,-0.01396269484042556,5346,5346,no_gain
depth-z,8746,early,0,0,0,0.017952036223404244,5346,5346,no_gain
depth-z,8737,early,0,0,0,-0.017952036223404244,5346,5346,no_gain
depth-z,8747,early,0,0,0,0.021941377606382984,5346,5346,no_gain
depth-z,8736,early,0,0,0,-0.021941377606382984,5346,5346,no_gain
depth-z,8748,early,0,0,0,0.025930718989361723,5346,5346,no_gain
depth-z,8735,early,0,0,0,-0.025930718989361667,5346,5346,no_gain
depth-z,8749,early,0,0,0,0.029920060372340407,5346,5346,no_gain
depth-z,8734,early,0,0,0,-0.029920060372340462,5346,5346,no_gain
depth-z,8750,early,0,0,0,0.033909401755319146,5346,5346,no_gain
depth-z,8733,early,0,0,0,-0.033909401755319146,5346,5346,no_gain
depth-z,8751,early,0,0,0,0.037898743138297886,5346,5346,no_gain
depth-z,8732,early,0,0,0,-0.037898743138297886,5346,5346,no_gain
depth-z,8752,early,0,0,0,0.041888084521276625,5346,5346,no_gain
depth-z,8731,early,0,0,0,-0.041888084521276625,5346,5346,no_gain
depth-z,8753,early,0,0,0,0.04587742590425531,5346,5346,no_gain
depth-z,8730,early,0,0,0,-0.04587742590425531,5346,5346,no_gain
depth-z,8754,early,0,0,0,0.04986676728723405,5346,5346,no_gain
depth-z,8729,early,0,0,0,-0.04986676728723405,5346,5346,no_gain
depth-z,8755,early,0,0,0,0.05385610867021279,5346,5346,no_gain
depth-z,8728,early,0,0,0,-0.05385610867021279,5346,5346,no_gain
depth-z,8756,early,0,0,0,0.05784545005319153,5346,5346,no_gain
depth-z,8727,early,0,0,0,-0.05784545005319147,5346,5346,no_gain
depth-z,8757,early,0,0,0,0.06183479143617021,5346,5346,no_gain
depth-z,8726,early,0,0,0,-0.06183479143617021,5346,5346,no_gain
depth-z,8758,early,0,0,0,0.0658241328191489,5346,5346,no_gain
depth-z,8725,early,0,0,0,-0.0658241328191489,5346,5346,no_gain
depth-z,8759,early,0,0,0,0.06981347420212769,5346,5346,no_gain
depth-z,8724,early,0,0,0,-0.06981347420212769,5346,5346,no_gain
depth-z,8760,early,0,0,0,0.07380281558510643,5346,5346,no_gain
depth-z,8723,early,0,0,0,-0.07380281558510637,5346,5346,no_gain
depth-z,8761,early,0,0,0,0.07779215696808511,5346,5346,no_gain
depth-z,8722,early,0,0,0,-0.07779215696808511,5346,5346,no_gain
depth-z,8762,early,0,0,0,0.0817814983510638,5346,5346,no_gain
depth-z,8721,early,0,0,0,-0.0817814983510638,5346,5346,no_gain
depth-z,8763,early,0,0,0,0.08577083973404254,5346,5346,no_gain
depth-z,8720,early,0,0,0,-0.08577083973404254,5346,5346,no_gain
depth-z,8764,early,0,0,0,0.08976018111702128,5346,5346,no_gain
depth-z,8719,early,0,0,0,-0.08976018111702128,5346,5346,no_gain
depth-z,8765,early,0,0,0,0.09374952250000002,5346,5346,no_gain
depth-z,8718,early,0,0,0,-0.09374952250000002,5346,5346,no_gain
depth-z,8766,early,0,0,0,0.0977388638829787,5346,5346,no_gain
depth-z,8717,early,0,0,0,-0.0977388638829787,5346,5346,no_gain
depth-z,8767,early,0,0,0,0.10172820526595744,5346,5346,no_gain
depth-z,8716,early,0,0,0,-0.10172820526595744,5346,5346,no_gain
depth-z,8768,early,0,0,0,0.10571754664893618,5346,5344,keep
depth-z,813,early,0,7,0,-0.1296535949468085,5344,5326,keep
depth-z,904,early,2,8,0,0.23337647090425534,5326,5276,keep
depth-z,11341,early,1,10,1,0.06406243081249999,5276,4155,keep
depth-z,784,early,0,9,0,-0.2453444950531915,4155,4116,keep
depth-z,11244,early,5,12,1,0.06093743418749997,4116,3819,keep
depth-z,11400,early,4,11,1,0.06406243081249999,3819,,degenerate
depth-z,11588,early,4,11,1,0.0671874274375,3819,,degenerate
depth-z,11212,early,4,11,1,0.06093743418749997,3819,3243,keep
depth-z,11312,early,1,16,1,0.06406243081249999,3243,2692,keep
depth-z,11284,early,0,15,1,0.06406243081249999,2692,2433,keep
depth-z,12310,early,5,14,0,-0.01396269484042556,2433,2433,no_gain
depth-z,12309,early,5,14,0,-0.017952036223404244,2433,2433,no_gain
depth-z,12311,early,5,14,0,-0.009973353457446765,2433,2433,no_gain
depth-z,12312,early,5,14,0,-0.005984012074468081,2433,2433,no_gain
depth-z,12308,early,5,14,0,-0.021941377606382984,2433,,degenerate
depth-z,12313,early,5,14,0,-0.0019946706914893975,2433,2433,no_gain
depth-z,12307,early,5,14,0,-0.025930718989361667,2433,2433,no_gain
depth-z,12314,early,5,14,0,0.001994670691489342,2433,2433,no_gain
depth-z,12306,early,5,14,0,-0.029920060372340462,2433,2433,no_gain
depth-z,12305,early,5,14,0,-0.033909401755319146,2433,2433,no_gain
depth-z,12315,early,5,14,0,0.005984012074468137,2433,2433,no_gain
depth-z,12304,early,5,14,0,-0.037898743138297886,2433,2433,no_gain
depth-z,12316,early,5,14,0,0.00997335345744682,2433,2433,no_gain
depth-z,12317,early,5,14,0,0.013962694840425505,2433,,degenerate
depth-z,12303,early,5,14,0,-0.041888084521276625,2433,2433,no_gain
depth-z,12302,early,5,14,0,-0.04587742590425531,2433,2433,no_gain
depth-z,12318,early,5,14,0,0.017952036223404244,2433,,degenerate
depth-z,12301,early,5,14,0,-0.04986676728723405,2433,2433,no_gain
depth-z,12319,early,5,14,0,0.021941377606382984,2433,,degenerate
depth-z,12300,early,5,14,0,-0.05385610867021279,2433,2433,no_gain
depth-z,12320,early,5,14,0,0.025930718989361723,2433,,degenerate
depth-z,12299,early,5,14,0,-0.05784545005319147,2433,2433,no_gain
depth-z,12321,early,5,14,0,0.029920060372340407,2433,2433,no_gain
depth-z,12298,early,5,14,0,-0.06183479143617021,2433,2433,no_gain
depth-z,12322,early,5,14,0,0.033909401755319146,2433,2433,no_gain
depth-z,12297,early,5,14,0,-0.0658241328191489,2433,2433,no_gain
depth-z,12323,early,5,14,0,0.037898743138297886,2433,2433,no_gain
depth-z,12296,early,5,14,0,-0.06981347420212769,2433,2433,no_gain
depth-z,12324,early,5,14,0,0.041888084521276625,2433,2433,no_gain
depth-z,12295,early,5,14,0,-0.07380281558510637,2433,2433,no_gain
depth-z,12325,early,5,14,0,0.04587742590425531,2433,2433,no_gain
depth-z,12294,early,5,14,0,-0.07779215696808511,2433,2433,no_gain
depth-z,12326,early,5,14,0,0.04986676728723405,2433,,degenerate
depth-z,12293,early,5,14,0,-0.0817814983510638,2433,2433,no_gain
depth-z,12327,early,5,14,0,0.05385610867021279,2433,,degenerate
depth-z,12292,early,5,14,0,-0.08577083973404254,2433,2433,no_gain
depth-z,12328,early,5,14,0,0.05784545005319153,2433,2433,no_gain
depth-z,12291,early,5,14,0,-0.08976018111702128,2433,2433,no_gain
depth-z,12329,early,5,14,0,0.06183479143617021,2433,2433,no_gain
depth-z,12330,early,5,14,0,0.0658241328191489,2433,2433,no_gain
depth-z,12290,early,5,14,0,-0.09374952250000002,2433,2433,no_gain
depth-z,12289,early,5,14,0,-0.0977388638829787,2433,2433,no_gain
depth-z,12331,early,5,14,0,0.06981347420212769,2433,2433,no_gain
depth-z,12288,early,5,14,0,-0.10172820526595744,2433,2433,no_gain
depth-z,12332,early,5,14,0,0.07380281558510643,2433,2433,no_gain
depth-z,12287,early,5,14,0,-0.10571754664893618,2433,2433,no_gain
depth-z,12333,early,5,14,0,0.07779215696808511,2433,2433,no_gain
depth-z,12334,early,5,14,0,0.0817814983510638,2433,2433,no_gain
depth-z,12286,early,5,14,0,-0.10970688803191492,2433,2433,no_gain
depth-z,12285,early,5,14,0,-0.1136962294148936,2433,2433,no_gain
depth-z,12335,early,5,14,0,0.08577083973404254,2433,2433,no_gain
depth-z,12284,early,5,14,0,-0.11768557079787234,2433,2433,no_gain
depth-z,12336,early,5,14,0,0.08976018111702128,2433,2433,no_gain
depth-z,12283,early,5,14,0,-0.12167491218085108,2433,2433,no_gain
depth-z,12337,early,5,14,0,0.09374952250000002,2433,2433,no_gain
depth-z,12338,early,5,14,0,0.0977388638829787,2433,2433,no_gain
depth-z,12282,early,5,14,0,-0.1256642535638298,2433,2433,no_gain
depth-z,12281,early,5,14,0,-0.1296535949468085,2433,,degenerate
depth-z,12339,early,5,14,0,0.10172820526595744,2433,2433,no_gain
depth-z,11261,early,9,18,0,0.30119527441489363,2433,,degenerate
depth-z,11448,early,9,18,0,0.29720593303191484,2433,,degenerate
depth-z,11262,early,9,18,0,0.3051846157978723,2433,,degenerate
depth-z,11447,early,9,18,0,0.29321659164893615,2433,,degenerate
depth-z,11263,early,9,18,0,0.3091739571808511,2433,,degenerate
depth-z,11446,early,9,18,0,0.28922725026595747,2433,2382,keep
depth-z,11297,early,1,24,0,-0.30518461579787237,2382,2328,keep
depth-z,12167,early,8,20,0,0.16555766739361705,2328,,degenerate
depth-z,12168,early,8,20,0,0.16954700877659573,2328,,degenerate
depth-z,12166,early,8,20,0,0.16156832601063825,2328,,degenerate
depth-z,12169,early,8,20,0,0.17353635015957453,2328,,degenerate
depth-z,12165,early,8,20,0,0.15757898462765957,2328,,degenerate
depth-z,12170,early,8,20,0,0.1775256915425532,2328,,degenerate
depth-z,12164,early,8,20,0,0.15358964324468088,2328,,degenerate
depth-z,12171,early,8,20,0,0.1815150329255319,2328,,degenerate
depth-z,12163,early,8,20,0,0.1496003018617021,2328,,degenerate
depth-z,12172,early,8,20,0,0.1855043743085107,2328,,degenerate
depth-z,12162,early,8,20,0,0.1456109604787234,2328,,degenerate
depth-z,12173,early,8,20,0,0.18949371569148937,2328,,degenerate
depth-z,12161,early,8,20,0,0.14162161909574472,2328,,degenerate
depth-z,12174,early,8,20,0,0.19348305707446806,2328,,degenerate
depth-z,12160,early,8,20,0,0.13763227771276604,2328,,degenerate
depth-z,12175,early,8,20,0,0.19747239845744674,2328,,degenerate
depth-z,12159,early,8,20,0,0.13364293632978724,2328,,degenerate
depth-z,12176,early,8,20,0,0.20146173984042554,2328,,degenerate
depth-z,12158,early,8,20,0,0.12965359494680845,2328,,degenerate
depth-z,12177,early,8,20,0,0.20545108122340433,2328,,degenerate
depth-z,12157,early,8,20,0,0.12566425356382976,2328,,degenerate
depth-z,12178,early,8,20,0,0.20944042260638301,2328,,degenerate
depth-z,12156,early,8,20,0,0.12167491218085108,2328,,degenerate
depth-z,12179,early,8,20,0,0.2134297639893617,2328,,degenerate
depth-z,12180,early,8,20,0,0.21741910537234038,2328,,degenerate
depth-z,12155,early,8,20,0,0.11768557079787229,2328,,degenerate
depth-z,12154,early,8,20,0,0.1136962294148936,2328,,degenerate
depth-z,12181,early,8,20,0,0.22140844675531918,2328,,degenerate
depth-z,12153,early,8,20,0,0.10970688803191492,2328,,degenerate
depth-z,12182,early,8,20,0,0.22539778813829786,2328,,degenerate
depth-z,12183,early,8,20,0,0.22938712952127654,2328,,degenerate
depth-z,12152,early,8,20,0,0.10571754664893618,2328,,degenerate
depth-z,12266,early,4,22,0,-0.18949371569148935,2328,2328,no_gain
depth-z,12265,early,4,22,0,-0.19348305707446808,2328,2328,no_gain
depth-z,12267,early,4,22,0,-0.18550437430851063,2328,2328,no_gain
depth-z,12264,early,4,22,0,-0.1974723984574468,2328,2328,no_gain
depth-z,12268,early,4,22,0,-0.18151503292553195,2328,2328,no_gain
depth-z,12263,early,4,22,0,-0.20146173984042554,2328,2328,no_gain
depth-z,12269,early,4,22,0,-0.17752569154255318,2328,2328,no_gain
depth-z,12270,early,4,22,0,-0.1735363501595745,2328,2328,no_gain
depth-z,12262,early,4,22,0,-0.20545108122340427,2328,2328,no_gain
depth-z,12261,early,4,22,0,-0.209440422606383,2328,,degenerate
depth-z,12271,early,4,22,0,-0.16954700877659576,2328,2328,no_gain
depth-z,12260,early,4,22,0,-0.2134297639893617,2328,,degenerate
depth-z,12272,early,4,22,0,-0.16555766739361705,2328,2328,no_gain
depth-z,12259,early,4,22,0,-0.21741910537234044,2328,,degenerate
depth-z,12273,early,4,22,0,-0.1615683260106383,2328,2328,no_gain
depth-z,12258,early,4,22,0,-0.22140844675531915,2328,,degenerate
depth-z,12274,early,4,22,0,-0.1575789846276596,2328,2328,no_gain
depth-z,12257,early,4,22,0,-0.2253977881382979,2328,,degenerate
depth-z,12275,early,4,22,0,-0.15358964324468086,2328,2328,no_gain
depth-z,12256,early,4,22,0,-0.2293871295212766,2328,,degenerate
depth-z,12276,early,4,22,0,-0.14960030186170215,2328,2328,no_gain
depth-z,12255,early,4,22,0,-0.23337647090425534,2328,,degenerate
depth-z,12277,early,4,22,0,-0.1456109604787234,2328,2328,no_gain
depth-z,12254,early,4,22,0,-0.23736581228723405,2328,,degenerate
depth-z,12278,early,4,22,0,-0.1416216190957447,2328,2328,no_gain
depth-z,12253,early,4,22,0,-0.2413551536702128,2328,,degenerate
depth-z,12279,early,4,22,0,-0.13763227771276595,2328,2328,no_gain
depth-z,12252,early,4,22,0,-0.2453444950531915,2328,,degenerate
depth-z,12280,early,4,22,0,-0.13364293632978724,2328,,degenerate
depth-z,11456,early,11,26,0,0.32912066409574475,2328,2291,keep
depth-z,9384,early,9,17,1,0.02968746793749999,2291,2258,keep
depth-z,11290,early,1,27,0,-0.3331100054787234,2263,2238,keep
depth-z,9780,early,0,23,1,0.03906245781250001,2238,2202,keep
depth-z,13124,early,13,25,1,0.09218740043750001,2189,2091,keep
depth-z,12989,early,4,28,1,0.09218740043750001,2091,,degenerate
depth-z,13177,early,4,28,1,0.0953123970625,2091,1986,keep
depth-z,9576,early,13,32,0,0.32912066409574475,1986,1887,keep
depth-z,13138,early,17,29,1,0.09218740043750001,1887,1817,keep
depth-z,12960,early,19,30,1,0.08906240381249997,1817,1795,keep
depth-z,9786,early,1,36,0,-0.3331100054787234,1798,1716,keep
depth-z,12788,early,3,33,1,0.08906240381249997,1716,1703,keep
depth-z,12281,early,9,22,0,-0.1296535949468085,1703,,degenerate
depth-z,12982,early,5,34,1,0.09218740043750001,1703,,degenerate
depth-z,13170,early,5,34,1,0.0953123970625,1703,1654,keep
depth-z,13506,early,19,38,0,0.25731251920212767,1654,1654,no_gain
depth-z,13507,early,19,38,0,0.26130186058510635,1654,1654,no_gain
depth-z,13505,early,19,38,0,0.253323177819149,1654,1654,no_gain
depth-z,13508,early,19,38,0,0.26529120196808503,1654,,degenerate
depth-z,13504,early,19,38,0,0.2493338364361702,1654,1654,no_gain
depth-z,13509,early,19,38,0,0.26928054335106383,1654,,degenerate
depth-z,13503,early,19,38,0,0.2453444950531915,1654,1654,no_gain
depth-z,13510,early,19,38,0,0.2732698847340426,1654,,degenerate
depth-z,13502,early,19,38,0,0.24135515367021282,1654,1654,no_gain
depth-z,13511,early,19,38,0,0.2772592261170213,1654,,degenerate
depth-z,13501,early,19,38,0,0.23736581228723402,1654,1654,no_gain
depth-z,13512,early,19,38,0,0.2812485675,1654,,degenerate
depth-z,13500,early,19,38,0,0.23337647090425534,1654,,degenerate
depth-z,13513,early,19,38,0,0.2852379088829788,1654,,degenerate
depth-z,13152,early,23,46,0,0.3450780296276596,1654,1648,keep
depth-z,13560,early,8,40,0,-0.27725922611702125,1648,,degenerate
depth-z,13559,early,8,40,0,-0.2812485675,1648,,degenerate
depth-z,13561,early,8,40,0,-0.27326988473404257,1648,,degenerate
depth-z,13558,early,8,40,0,-0.28523790888297873,1648,,degenerate
depth-z,13562,early,8,40,0,-0.26928054335106383,1648,1648,no_gain
depth-z,13557,early,8,40,0,-0.2892272502659574,1648,,degenerate
depth-z,13563,early,8,40,0,-0.2652912019680851,1648,1648,no_gain
depth-z,13556,early,8,40,0,-0.29321659164893615,1648,,degenerate
depth-z,13564,early,8,40,0,-0.2613018605851064,1648,,degenerate
depth-z,13555,early,8,40,0,-0.2972059330319149,1648,,degenerate
depth-z,13565,early,8,40,0,-0.25731251920212767,1648,,degenerate
depth-z,13554,early,8,40,0,-0.30119527441489363,1648,,degenerate
depth-z,13566,early,8,40,0,-0.2533231778191489,1648,,degenerate
depth-z,13553,early,8,40,0,-0.30518461579787237,1648,,degenerate
depth-z,13567,early,8,40,0,-0.24933383643617021,1648,,degenerate
depth-z,11273,early,22,45,0,0.3490673710106384,1648,1621,keep
depth-z,13518,early,21,44,0,0.3051846157978723,1621,1621,no_gain
depth-z,13519,early,21,44,0,0.3091739571808511,1621,1621,no_gain
depth-z,13517,early,21,44,0,0.30119527441489363,1621,1621,no_gain
depth-z,13520,early,21,44,0,0.3131632985638298,1621,1621,no_gain
depth-z,13516,early,21,44,0,0.29720593303191484,1621,1621,no_gain
depth-z,13521,early,21,44,0,0.3171526399468086,1621,1621,no_gain
depth-z,13515,early,21,44,0,0.29321659164893615,1621,1621,no_gain
depth-z,13522,early,21,44,0,0.32114198132978716,1621,1621,no_gain
depth-z,13514,early,21,44,0,0.28922725026595747,1621,,degenerate
depth-z,13523,early,21,44,0,0.32513132271276596,1621,1621,no_gain
depth-z,12790,early,4,50,0,-0.3490673710106383,1621,1616,keep
depth-z,9404,early,0,35,1,0.03281246456249998,1616,1604,keep
depth-z,9394,early,19,42,0,0.35305671239361697,1606,1579,keep
depth-z,11285,early,4,49,0,-0.353056712393617,1573,1550,keep
depth-z,13712,early,28,53,1,0.10156239031249997,1550,1538,keep
depth-z,13716,early,30,54,1,0.10156239031249997,1538,,degenerate
depth-z,13528,early,30,54,1,0.09843739368749999,1538,1534,keep
depth-z,9781,early,2,47,0,-0.353056712393617,1535,1519,keep
depth-z,13734,early,10,52,1,0.10468738693750002,1493,,degenerate
depth-z,13546,early,10,52,1,0.10156239031249997,1493,1486,keep
depth-z,13352,early,7,57,1,0.09843739368749999,1486,,degenerate
depth-z,13164,early,7,57,1,0.0953123970625,1486,,degenerate
depth-z,13540,early,7,57,1,0.10156239031249997,1486,1486,no_gain
depth-z,12976,early,7,57,1,0.09218740043750001,1486,,degenerate
depth-z,13728,early,7,57,1,0.10468738693750002,1486,,degenerate
depth-z,12788,early,7,57,1,0.08906240381249997,1486,,degenerate
depth-z,13916,early,7,57,1,0.1078123835625,1486,,degenerate
depth-z,13543,early,8,58,1,0.10156239031249997,1486,,degenerate
depth-z,13730,early,8,58,1,0.10468738693750002,1486,,degenerate
depth-z,13355,early,8,58,1,0.09843739368749999,1486,1480,keep
depth-z,12214,early,30,56,1,0.07656241731249999,1480,1477,keep
depth-z,13737,early,12,72,0,-0.3211419813297872,1477,,degenerate
depth-z,13738,early,12,72,0,-0.31715263994680853,1477,,degenerate
depth-z,13736,early,12,72,0,-0.32513132271276596,1477,,degenerate
depth-z,13739,early,12,72,0,-0.3131632985638298,1477,1477,no_gain
depth-z,13735,early,12,72,0,-0.3291206640957447,1477,,degenerate
depth-z,13734,early,12,72,0,-0.3331100054787234,1477,,degenerate
depth-z,13740,early,12,72,0,-0.30917395718085106,1477,,degenerate
depth-z,13717,early,35,68,0,0.3490673710106384,1477,1477,no_gain
depth-z,13718,early,35,68,0,0.35305671239361697,1477,1477,no_gain
depth-z,13716,early,35,68,0,0.3450780296276596,1477,,degenerate
depth-z,13719,early,35,68,0,0.35704605377659576,1477,1477,no_gain
depth-z,13731,early,9,74,1,0.10468738693750002,1477,,degenerate
depth-z,13543,early,9,74,1,0.10156239031249997,1477,,degenerate
depth-z,13919,early,9,74,1,0.1078123835625,1477,,degenerate
depth-z,13900,early,33,66,1,0.10468738693750002,1477,1473,keep
depth-z,12966,early,35,67,0,0.35305671239361697,1473,1469,keep
depth-z,11848,early,5,63,1,0.0734374206875,1469,1469,no_gain
depth-z,12036,early,5,63,1,0.07656241731249999,1469,1469,no_gain
depth-z,12224,early,5,63,1,0.07968741393749998,1469,1469,no_gain
depth-z,11660,early,5,63,1,0.07031242406249999,1469,1469,no_gain
depth-z,11472,early,5,63,1,0.0671874274375,1469,1469,no_gain
depth-z,12412,early,5,63,1,0.0828124105625,1469,1469,no_gain
depth-z,12600,early,5,63,1,0.08593740718749998,1469,1469,no_gain
depth-z,11284,early,5,63,1,0.06406243081249999,1469,,degenerate
depth-z,12215,early,31,76,0,0.35704605377659576,1469,1462,keep
depth-z,10532,early,2,69,1,0.05156244431250001,1450,,degenerate
depth-z,10344,early,2,69,1,0.048437447687499996,1450,,degenerate
depth-z,10720,early,2,69,1,0.0546874409375,1450,,degenerate
depth-z,10156,early,2,69,1,0.04531245106250001,1450,,degenerate
depth-z,10908,early,2,69,1,0.057812437562499985,1450,,degenerate
depth-z,11096,early,2,69,1,0.06093743418749997,1450,,degenerate
depth-z,9968,early,2,69,1,0.042187454437499994,1450,,degenerate
depth-z,14088,early,35,78,1,0.1078123835625,1450,1446,keep
```

## Depth clearance

ABO-depth6-v2: six orthographic first-hit depth grids (target 4 mm, 80–480 cells per axis; a miss is assigned the far scan bound). Compare scan and proxy, treating >50 mm early and >50 mm late separately. Reject any 4-connected region larger than 470 cm² or 6% of the projected scan hit area in that view. Also reject when the sum of all early pixels or the sum of all late pixels exceeds 15.5% of visual hits in a single view.

Proxy regions or signed totals exceeding the depth limits: -z early 666.47 cm² (37.084%).

For `depth` trials, the signed axis is the view and the row is the row-major pixel index. Counts include horizontal losses plus the current flagged premature pixels on the six depth grids. Each trial is compared on the same pixels.

The object wrapper applies a 90 degree rotation around Z to face +X.

This object has a fixed pose. The contact geometry is an approximation; no free-standing stability is assumed.

Product line: variant of `objects/abo/b07847y5bg`. The render and geometry use this listing’s own scan.
