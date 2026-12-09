# Legacy scene-media migration audit

| Legacy input | Count | Disposition and rights basis |
| --- | ---: | --- |
| Approved `scenes/env_maps/*_1k.hdr` | 216 | Original Poly Haven CC0 file, with official per-file size/MD5 match and a SHA-256 lock. External only; never re-uploaded. |
| `scenes/table/tabletop_textures/{wood_texture_*,stone_texture_*}.jpg` | 12 | Not redistributed. No source or asset-specific grant was found in the legacy repository history. `stone_texture_1.jpg` contains a stock-photographer copyright in its EXIF; `stone_texture_2.jpg` contains a stock-style image description. The repository code licence and the files' prior availability are not sufficient rights evidence. Replacements use official CC0 Poly Haven diffuse maps with stable tabletop slot IDs. |
| `scenes/table/tabletop_textures/black_texture.jpg` | 1 | Not redistributed. Replaced with an independently generated CC0 solid black PNG. |
| `scenes/table/box_with_uv.obj` | 1 | Excluded. No independent asset notice was found, and S1 already uses a procedural box; the OBJ adds no required dependency. |

See the [per-file ledger](legacy-media-provenance.json), [tabletop substitution
map](texture/README.md), and [HDRI convention notes](hdri/README.md). No legacy
texture pixels, OBJ bytes, previews, or curation notes were carried into these
packages.
