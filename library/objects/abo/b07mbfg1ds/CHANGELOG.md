# Changelog

## 0.1.1

Repacked the ABO base-colour atlas from the original GLB, omitting explicit identity baseColorFactor values before flattening the two materials to avoid 8-bit multiplication overflow. Both RGB tiles match the opaque source images after bicubic resizing. Geometry, UVs, collision, placement and physics are unchanged from 0.1.0.
