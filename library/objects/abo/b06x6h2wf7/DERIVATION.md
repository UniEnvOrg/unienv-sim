# b06x6h2wf7 — analytic contact box, 0.1.1

Replace the single convex collision mesh in `objects/abo/b06x6h2wf7@0.1.0` with an
analytic box. Thin convex meshes can lose contact with a planar support
in OvPhysX. Do not thicken the object or change its mass properties,
body frame, visual geometry, contact material or collision filtering.

Run `unienv_sim.assets.box_collider.fit_colliders` on the parent IR, then
`apply` to the unpacked recipe. Compute oriented bounds on the convex
hull (trimesh 5.2.2); retain the AABB if smaller. Recompute full extents
from support projections. Sorted lengths: 2.146390 × 210.919710 × 248.691090 mm.
Each box corner lies within 0.000000 mm in-plane of the hull inside the
corresponding 0.1 mm broad-face layer (limit: the larger of 1 mm and 2%
of the shorter planar extent). Preserve rounded edges in the visual only.

The old MJCF mesh asset remains as the source for the fit; only the box
participates in contact.

## Previous derivation

### ABO B06X6H2WF7: amazonbasics mini gaming computer mouse pad - black

Keep the scan orientation (after the legacy Y-up → +Z conversion). The wrapper puts the visual base at Z=0 and centres its XY bounds.
The source stays at metric scale 1 and the placed frame uses identity standing pose.
The OBJ and atlas were regenerated using the legacy converter from the pinned-hash upstream GLB.

Single fitted solid for the closed body. Small fittings and ports are visual only.

Dynamic: 0.074276 kg. ABO item_weight for this ASIN, converted from pounds. Estimated COM and inertia from closed visual mesh, normalized to that mass. Rigid object in scanned state; no articulation or contents. Dry sliding / torsional / rolling friction 0.9 / 0.003 / 0.0001 estimated for rubber; not measured. Product data: https://amazon-berkeley-objects.s3.amazonaws.com/archives/abo-listings.tar (B06X6H2WF7).

Catalogue dielectric default; no reliable per-region finish masks. The scan remains a single material with its original base-colour atlas and UVs.
See `package.toml` for source, attribution, edit history and per-file licence declarations.
