# utensil_knife_cleaver_b04 — 0.1.3 collider reversal

Reverted .74 collider: falls through in OvPhysX; MuJoCo sinking issue reopened.

Restore `collision.usda` byte for byte from `utensil_knife_cleaver_b04@0.1.1` (SHA-256
`46bcccc957a8288e10248283160aeafaf5209bbd3bd9fb7a9105a794f22abce9`). This reverses the
contact-geometry change in `utensil_knife_cleaver_b04@0.1.2` (release 2026-12-14.74).
Keep the body frame, visuals, physics materials, mass properties and
language annotations unchanged. The comparison is a centred, unforced
20 s hold on a 22 mm slab at a 5 ms timestep.
