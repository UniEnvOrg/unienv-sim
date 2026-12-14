# paper_stack_a05 — contact geometry, 0.2.0

Revision of `paper_stack_a05@0.1.0`: collider regenerated with CoACD preprocessing off (same recipe otherwise) to remove ~2 mm preprocessing inflation; reviewed soles re-applied where present (none on this asset).

Use the original USD mesh in its body frame and the recorded CoACD 1.0.14
parameters. The preprocessing resolution is retained but inactive. Keep the
9 resulting convex pieces and the original physics material.
Preserve the visual, frame, mass, COM, principal axes and inertia. Do not
recompute mass properties from these revised contact surfaces.

Improved, uneven top: Bent stack: hull 07 bridges the main depression (9/28 pieces). Residual local air can remain. Median visual gap in a two-high self-stack after 20 s: 15.915 → 11.452 mm.
