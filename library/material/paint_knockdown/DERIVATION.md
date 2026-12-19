# Knockdown Paint

[White Plaster Rough 01](https://polyhaven.com/a/white_plaster_rough_01) by Rob Tuytel, [Poly Haven](https://polyhaven.com/license).
Source and package: [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/).

Scan: 1.0000 × 1.0000 m (Poly Haven). Square UV repeat: 1 m.
Neutral tint base. Compress the plaster high spots into plateaus with irregular edges; remove weathering colour.

Inputs (2K JPEG, SHA-256); ORM packs occlusion, roughness and metallic.

- [base_color](https://dl.polyhaven.org/file/ph-assets/Textures/jpg/2k/white_plaster_rough_01/white_plaster_rough_01_diff_2k.jpg) → `base_color.jpg` (derived)
  `194545715b5c03e8715cbedf2f3ae9de164789ad7eb6c7a74a640f6483b0a89d`
- [normal](https://dl.polyhaven.org/file/ph-assets/Textures/jpg/2k/white_plaster_rough_01/white_plaster_rough_01_nor_gl_2k.jpg) → `normal.jpg` (derived)
  `af92612ba58e9d18cd222fc7d13f84b53851444c2e18c671c16016cd9e4a265a`
- [orm](https://dl.polyhaven.org/file/ph-assets/Textures/jpg/2k/white_plaster_rough_01/white_plaster_rough_01_arm_2k.jpg) → `orm.jpg` (derived)
  `6e1cf382b9793cb7b9479a7f6271671dee3dfd1e49063e10cf2ca5840bd02284`

To regenerate, save the three inputs above under their original names in `SCANS` and run
`python scripts/generate_wall_finishes.py SCANS paint_knockdown` from the repository root.
