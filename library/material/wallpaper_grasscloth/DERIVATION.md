# Jute Grasscloth Wallcovering

[Hessian 380](https://polyhaven.com/a/hessian_380) by colormass, Rico Cilliers, [Poly Haven](https://polyhaven.com/license).
Source and package: [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/).

Scan: 0.2739 × 0.2738 m (Poly Haven). Square UV repeat: 0.411 m.
Jute weave analogue of natural grasscloth. Use a coarser weave (1.5× scale) and prefilter fine yarns to limit aliasing. Lighten the flax colour, emphasize horizontal slubs and remove the metallic response.

Inputs (2K JPEG, SHA-256); ORM packs occlusion, roughness and metallic.

- [base_color](https://dl.polyhaven.org/file/ph-assets/Textures/jpg/2k/hessian_380/hessian_380_diff_2k.jpg) → `base_color.jpg` (derived)
  `14a21d84cdd20cb3c64457b070d1ce220496e25652de063709ceed2ab453ee09`
- [normal](https://dl.polyhaven.org/file/ph-assets/Textures/jpg/2k/hessian_380/hessian_380_nor_gl_2k.jpg) → `normal.jpg` (derived)
  `822d1e1df6b9d9cf362db09ddc6b99eb31f56215e32dc1afe1a983979e3db982`
- [orm](https://dl.polyhaven.org/file/ph-assets/Textures/jpg/2k/hessian_380/hessian_380_arm_2k.jpg) → `orm.jpg` (derived)
  `f37593fcc2e247b360aa8f6244618ca95c87d6b8caf3a6de5a97a5b1fa742b19`

To regenerate, save the three inputs above under their original names in `SCANS` and run
`python scripts/generate_wall_finishes.py SCANS wallpaper_grasscloth` from the repository root.
