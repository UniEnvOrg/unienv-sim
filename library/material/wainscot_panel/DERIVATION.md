# Paintable Recessed Panels

[Wooden Panels](https://polyhaven.com/a/wooden_panels) by Dimitrios Savva, [Poly Haven](https://polyhaven.com/license).
Source and package: [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/).

Scan: 2.1000 × 2.1000 m (Poly Haven). Square UV repeat: 2.1 m.
Replace the dark stain with a neutral base for tinting; keep the real recessed panel grooves, grain and recess shadows, two across by five high (1.05 × 0.42 m per panel).

Inputs (2K JPEG, SHA-256); ORM packs occlusion, roughness and metallic.

- [base_color](https://dl.polyhaven.org/file/ph-assets/Textures/jpg/2k/wooden_panels/wooden_panels_diff_2k.jpg) → `base_color.jpg` (derived)
  `9dc35cb40aef132d26d92ead6393ba2c95e98fc6c1a309cf5ee91bb1d21c5a6d`
- [normal](https://dl.polyhaven.org/file/ph-assets/Textures/jpg/2k/wooden_panels/wooden_panels_nor_gl_2k.jpg) → `wooden_panels_nor_gl_2k.jpg` (unchanged)
  `4a71da4330b6a23a8cec28b053c1dd059370990f72e0da7d6af87ef0b288174b`
- [orm](https://dl.polyhaven.org/file/ph-assets/Textures/jpg/2k/wooden_panels/wooden_panels_arm_2k.jpg) → `wooden_panels_arm_2k.jpg` (unchanged)
  `4b53c58cd1c07691ef633a0677fa1763448e19e7dfd4045e3a117c5ad83cff62`

To regenerate, save the three inputs above under their original names in `SCANS` and run
`python scripts/generate_wall_finishes.py SCANS wainscot_panel` from the repository root.
