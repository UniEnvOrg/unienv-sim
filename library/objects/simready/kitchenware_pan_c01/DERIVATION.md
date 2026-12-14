# kitchenware_pan_c01 — 0.3.0 collider reversal

Reverted .74 collider: precesses in OvPhysX; MuJoCo sinking issue reopened.

Restore `collision.usda` byte for byte from `kitchenware_pan_c01@0.1.1` (SHA-256
`9c8d45f104de0762c0bfd6875294c291ff1e89239124b5118e1e52b6e10b4b1d`). This reverses the
contact-geometry change in `kitchenware_pan_c01@0.2.0` (release 2026-12-14.74).
Keep the body frame, visuals, physics materials, mass properties and
language annotations unchanged. The comparison is a centred, unforced
20 s hold on a 22 mm slab at a 5 ms timestep.
