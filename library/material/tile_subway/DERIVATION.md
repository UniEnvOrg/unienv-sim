# Ivory Subway Tile

[Interior Tiles](https://polyhaven.com/a/interior_tiles) by Charlotte Baglioni, [Poly Haven](https://polyhaven.com/license).
Source and package: [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/).

Scan: 1.9000 × 1.9000 m (Poly Haven). Square UV repeat: 0.6 m.
Lay out four by eight nominal 150 × 75 mm modules in running bond, with a 2 mm joint included in the pitch. Use pillowed edges and slight tile-to-tile variations in the tone and gloss of the ivory glaze.
The original diagonal floor layout is not retained. Sample the ceramic faces inside the old joints, rotate tangent normals into the new frame, and add profiled grout.
Profile slopes perturb the OpenGL normals. Eight-direction horizon occlusion modulates the photographed AO.

Inputs (2K JPEG, SHA-256); ORM packs occlusion, roughness and metallic.

- [base_color](https://dl.polyhaven.org/file/ph-assets/Textures/jpg/2k/interior_tiles/interior_tiles_diff_2k.jpg) → `base_color.jpg` (derived)
  `57d3ce95255500e7b0fa677b99b258427a1b1676bd452e90f710eb4ac41f531f`
- [normal](https://dl.polyhaven.org/file/ph-assets/Textures/jpg/2k/interior_tiles/interior_tiles_nor_gl_2k.jpg) → `normal.jpg` (derived)
  `67dc47321ca45fc71123eb3c285f7859ca47147d2a93655ee53d44f6a284bffe`
- [orm](https://dl.polyhaven.org/file/ph-assets/Textures/jpg/2k/interior_tiles/interior_tiles_arm_2k.jpg) → `orm.jpg` (derived)
  `a0c9e96712f5184f569537b3efaf7179d15d4a6398c1fa69ededefc8227e30e1`

To regenerate, save the three inputs above under their original names in `SCANS` and run
`python scripts/generate_wall_finishes.py SCANS tile_subway` from the repository root.
