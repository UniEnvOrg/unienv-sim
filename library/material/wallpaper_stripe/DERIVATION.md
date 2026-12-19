# Sage Pinstripe Wallcovering

[Cotton Jersey](https://polyhaven.com/a/cotton_jersey) by colormass, Rico Cilliers, [Poly Haven](https://polyhaven.com/license).
Source and package: [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/).

Scan: 0.2636 × 0.2638 m (Poly Haven). Square UV repeat: 0.264 m.
Print three 88 mm double pinstripe repeats on a cotton ground. The weave modulates ink density and the edges.

Inputs (2K JPEG, SHA-256); ORM packs occlusion, roughness and metallic.

- [base_color](https://dl.polyhaven.org/file/ph-assets/Textures/jpg/2k/cotton_jersey/cotton_jersey_diff_2k.jpg) → `base_color.jpg` (derived)
  `ddaedb1e9d7d903eac532f7f8722fbb397a9efb0da82801b97002bada416d2d0`
- [normal](https://dl.polyhaven.org/file/ph-assets/Textures/jpg/2k/cotton_jersey/cotton_jersey_nor_gl_2k.jpg) → `cotton_jersey_nor_gl_2k.jpg` (unchanged)
  `ce2ff297a75638492fb46dae98e628e41e08f604634d04301184751695843b71`
- [orm](https://dl.polyhaven.org/file/ph-assets/Textures/jpg/2k/cotton_jersey/cotton_jersey_arm_2k.jpg) → `cotton_jersey_arm_2k.jpg` (unchanged)
  `27aa148d26c30789148c8e977a0b711da8a591e1915b38ebcb8e549e26b3fa18`

To regenerate, save the three inputs above under their original names in `SCANS` and run
`python scripts/generate_wall_finishes.py SCANS wallpaper_stripe` from the repository root.
