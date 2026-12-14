# paper_stack_a04 — contact geometry, 0.2.0

Revision of `paper_stack_a04@0.1.0`: collider regenerated with CoACD preprocessing off (same recipe otherwise) to remove ~2 mm preprocessing inflation; reviewed soles re-applied where present (none on this asset).

Use the original USD mesh in its body frame and the recorded CoACD 1.0.14
parameters. The preprocessing resolution is retained but inactive. Keep the
16 resulting convex pieces and the original physics material.
Preserve the visual, frame, mass, COM, principal axes and inertia. Do not
recompute mass properties from these revised contact surfaces.

Keep the unified body frame and per-part physics materials. The original part budgets are 6, 6, 6, 5, 5.

Improved, uneven top: Uneven multi-part pile: hulls 10/09 bridge dips (16 pieces; only part 2 at its cap of 6). Residual local air can remain. Median visual gap in a two-high self-stack after 20 s: 12.454 → 7.624 mm.
