# Kinova Gen3 7-DoF

`kinova_gen3_7dof` is the seven-axis arm with vision. Reach is 902 mm.
Continuous payload without a gripper is 4 kg at mid-range and 2 kg at
full range. Joint speeds are 79.64°/s for J1–4 and 69.91°/s for J5–7.
Kortex low-level BaseCyclic runs at up to 1 kHz (1 ms). This is the
control cycle, not command latency.

## Wrist and A50 adapter

The native Kinova interface module is **not** an ISO 9409 flange. Its four
M5 holes form a 54 × 32 mm rectangle. The native `flange` frame is at
`pinch_site` on `bracelet_link`, with +Z outward and +Y toward the vision
module. The A50 locating hole belongs to the adapter, not the wrist.

`kinova_gen3_a50_adapter` is a simplified anodised aluminium flange drawn
from published dimensions, not vendor CAD. Its 30 mm stack includes a
Ø71 mm wrist register, Ø75 mm body and Ø63 mm tool rim. The register
overlaps the faceted Menagerie Gen3 wrist visual by about 0.115 mm radially.
The wrist side matches the four M5 holes. The tool side has four M6 holes
and the −X locating hole on a Ø50 mm circle. Bores and steps are
illustrative. Collision and inertia use a solid Ø75 × 30 mm cylinder with
the bare flange mass of 102 g, without electronics.

## Collision model

The **0.1.0** model keeps the Menagerie collider geometry. It excludes only
the `base_link` / `shoulder_link` pair. Their convex hulls overlap by 12 mm
at home. MuJoCo does not filter this pair automatically because the base
is welded to the world, and the contact would cancel J1 actuation.
