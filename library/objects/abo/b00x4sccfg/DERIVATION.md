# ABO adjustable monitor stand: canonical simulation model

This first NC-only package uses the legacy `B00X4SCCFG` textured OBJ, MTLs and atlas without byte edits. The OBJ UVs and texture are bound explicitly in MJCF; the prior plastic estimate is metallic 0, roughness 0.66. Scan attribution and licence are in `package.toml`. The restricted payload is supplied by intake, not committed to Git. The public repository contains only the wrapper, this derivation and integrity metadata.

## Contact approximation

Units are metres. The legacy scan already has +Z up and its bottom centred at z=0; no datum shift or rescale was applied. Scan size is 410 × 280 × 100 mm. On the watertight top component, vertex bounds give z=82.13835–99.99961 mm. Its proxy is a full rectangular slab: it purposefully ignores edge taper, perforations and underside detail. The two side supports each use the bounds of the large left/right connected components below the slab. They stop at the slab's underside (rather than overlapping) and preserve the central opening beneath the stand. The four floor pads are boxes fitted to the small floor components; their top meets the lower support plane. Their square instead of rounded profiles and the filled-in side support profiles are intentional approximations. Contact friction is an unmeasured simulation default. The visual mesh is non-colliding.

## Inertia convention

This is one freely moving rigid body. Whole-mesh solid integration is not appropriate: several support and pad components are not watertight. The non-overlapping proxy boxes are integrated analytically at an **assumed effective density of 400 kg/m³**, representing hollow plastic as a proxy rather than measured mass or physical plastic density. For half-extents `h`, use box mass `400 × 8hxhyhz`; compute the mass-weighted COM, then sum the box inertia and parallel-axis terms about it. Left/right and front/back proxy symmetry cancel products of inertia. MJCF stores the resulting mass, COM and diagonal as explicit inertial data (`inertiafromgeom=false`). Collision bounds and visuals do not silently change these values.

Proxy mass: 1.51836121 kg. COM: `0 0 0.0683499697552` m. Diagonal inertia: `0.00993830170063 0.0346393163216 0.0419300124346` kg·m².
