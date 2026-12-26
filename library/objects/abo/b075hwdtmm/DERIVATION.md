# ABO B075HWDTMM: white vase with vertical facets and a narrow base

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

UniEnv collider_fit (R): 32 convex pieces fitted to the visual mesh. Residual: missing 0.10 mm, excess 7.51 mm, inter-piece gap 0.00 mm.

Dynamic: 0.424640 kg from 1900 kg/m³ and uniform material density integrated over the closed scan. Explicit COM and inertia tensor are estimates, not measurements. Friction (0.8 / 0.005 / 0.0001) is an unmeasured simulation default.

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.

Retain the native metric scale of the scan. Listing size disregarded: [0.301625, 0.1507998, 0.301625] vs scan [0.13319867104291916, 0.13319866359233856, 0.26317697763442993] in metres; native geometry matches the published vase size range, unlike the listing-scaled alternative. A zero-volume base subhull after snapping invalidated the component fit; the retry yielded a single convex component. Opening advisory: the directional collision hull spans the mouth, so insertion is not supported.

Proxy geometry is approximate; local detail and openings may differ.

Same product line as `objects/abo/b075hr7dm7`. Separate package, not an alias.
