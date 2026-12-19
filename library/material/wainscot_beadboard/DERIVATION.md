# Oak Beadboard

[Oak Veneer 01](https://polyhaven.com/a/oak_veneer_01) by Jenelle van Heerden, [Poly Haven](https://polyhaven.com/license).
Source and package: [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/).

Scan: 1.8300 × 1.8300 m (Poly Haven). Square UV repeat: 1.83 m.
Cut 24 vertical bead and groove profiles in the scanned veneer (76.25 mm pitch). Apply a pale limed oak finish.
Profile slopes perturb the OpenGL normals. Eight-direction horizon occlusion modulates the photographed AO.

Inputs (2K JPEG, SHA-256); ORM packs occlusion, roughness and metallic.

- [base_color](https://dl.polyhaven.org/file/ph-assets/Textures/jpg/2k/oak_veneer_01/oak_veneer_01_diff_2k.jpg) → `base_color.jpg` (derived)
  `0718c2e1a209afe6138ccb41d70e1a18cd825d1e73db33ad7cf80806fa9ce5a4`
- [normal](https://dl.polyhaven.org/file/ph-assets/Textures/jpg/2k/oak_veneer_01/oak_veneer_01_nor_gl_2k.jpg) → `normal.jpg` (derived)
  `e74a9d3ddcd86473a21815a28464f4dac4ceb8f86e7f170226dede8ed70d8eb9`
- [orm](https://dl.polyhaven.org/file/ph-assets/Textures/jpg/2k/oak_veneer_01/oak_veneer_01_arm_2k.jpg) → `orm.jpg` (derived)
  `c1a3453f517fe566ca01f431c72b0ab29120ffce33922f88f3b1100a720b17ce`

To regenerate, save the three inputs above under their original names in `SCANS` and run
`python scripts/generate_wall_finishes.py SCANS wainscot_beadboard` from the repository root.
