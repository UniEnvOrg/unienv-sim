# paper_stack_a02 — contact geometry, 0.2.0

Revision of `paper_stack_a02@0.1.0`: collider regenerated with CoACD preprocessing off (same recipe otherwise) to remove ~2 mm preprocessing inflation; reviewed soles re-applied where present (none on this asset).

Use the original USD mesh in its body frame and the recorded CoACD 1.0.14
parameters. The preprocessing resolution is retained but inactive. Keep the
4 resulting convex pieces and the original physics material.
Preserve the visual, frame, mass, COM, principal axes and inertia. Do not
recompute mass properties from these revised contact surfaces.

Raised sheets leave local air between stacked copies despite a near-zero median visual gap (p50 −0.009 mm, p90 11.529 mm at 20 s).
