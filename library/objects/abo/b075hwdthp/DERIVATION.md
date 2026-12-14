# ABO B075HWDTHP: amazon brand – rivet geometric ceramic planter, white and grey

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

Version 0.2.0 replaces the CoACD proxy with 42 scan-derived convex pieces: 40 wall sectors, a cavity floor and a level foot. The foot flattens the shallow crown to resist rocking. This is an approximation, not a guarantee of grasp or insertion clearance.

The wall sectors follow successive 9° intervals of the scan rings from Z=14.099 mm through the lip and down the inner wall to the cavity floor (Z=22.745 mm). Hull 00 joins that floor's 40-sided perimeter to a 12-sided lower ring of radius 78 mm at Z=15.028 mm. Hull 01 uses 24-sided rings from the scan at Z=0.592 and 15.028 mm and four opposing supports at radius 73.415 mm, Z=0. These extend about 0.458 mm below the scan locally but not below its minimum. Each hull has at most 52 vertices. The visual, frame and inertial model are unchanged.

Dynamic: 2.938116 kg from 1900 kg/m³ and uniform effective density integrated over the closed visual shell (not overlapping collision hulls). Explicit COM and inertia tensor are estimates, not measurements. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.
