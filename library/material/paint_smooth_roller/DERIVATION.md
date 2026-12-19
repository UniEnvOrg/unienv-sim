# Smooth Roller Paint

[Beige Wall 001](https://polyhaven.com/a/beige_wall_001) by Dimitrios Savva, Rico Cilliers, [Poly Haven](https://polyhaven.com/license).
Source and package: [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/).

Scan: 3.0000 × 3.0000 m (Poly Haven). Square UV repeat: 3 m.
Desaturate and lift the diffuse for a neutral tint base over the original smooth painted wall.

Inputs (2K JPEG, SHA-256); ORM packs occlusion, roughness and metallic.

- [base_color](https://dl.polyhaven.org/file/ph-assets/Textures/jpg/2k/beige_wall_001/beige_wall_001_diff_2k.jpg) → `base_color.jpg` (derived)
  `222d4d2e7d5c425c97e5a66790852388cec7706714d773f769fba6bfe08cea4e`
- [normal](https://dl.polyhaven.org/file/ph-assets/Textures/jpg/2k/beige_wall_001/beige_wall_001_nor_gl_2k.jpg) → `beige_wall_001_nor_gl_2k.jpg` (unchanged)
  `7f5cbecd6766f44034f3b78b4addb1559e12bdd5a77501bd418a736609e7cedc`
- [orm](https://dl.polyhaven.org/file/ph-assets/Textures/jpg/2k/beige_wall_001/beige_wall_001_arm_2k.jpg) → `beige_wall_001_arm_2k.jpg` (unchanged)
  `a86cfe132a80195833f7d1e5e330960c9690860ab5b752eeb5623081e71c3431`

To regenerate, save the three inputs above under their original names in `SCANS` and run
`python scripts/generate_wall_finishes.py SCANS paint_smooth_roller` from the repository root.
