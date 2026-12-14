# Sliding case — base support sole, 0.2.0

Starting point: `instrument_storage_a01@0.1.3`. In office_2 the twelve
base pieces shared a near-coincident contact patch, with up to 53 µm
of motion over 15–20 s on OvPhysX. This is a collider-only revision.

* Fit `balance_support_foot(mode="sole", base_thickness_m=0.001)` in
  the upright base link frame, with the whole case COM at home. The
  lowest 0.25 mm of the base visual fills 93.995% of its convex hull.
* Hull 15 is the convex prism over that band, area 1,133.278 mm²,
  thickness 1 mm (visual base), Z=0.179282 to 1.179282 mm. Projected
  COM margin 12.559 mm, required 2 mm. As before, small holes are
  not individually represented in the contact proxy.
* Clip base hulls 00–11 at Z ≥ 1.179282 mm (152 vertices below the cut),
  preserving the sides above it. Bind the same physics material.
* Keep the source visual and frame, lid hulls 12–14, slide and filters,
  mass, COM and inertia of both links unchanged. The original CoACD mass
  attribution is retained, not rerun on the new proxy.
