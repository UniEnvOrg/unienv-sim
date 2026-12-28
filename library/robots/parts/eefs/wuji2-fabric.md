# Wuji Hand 2.2 fabric intake

`wuji2_fabric_{left,right}` paints the **rigid padded hand** with a knit
material. It has the same triangles as the vendor Glove hand. Use it for
large-scale training. `wuji2_fabric_glove_{left,right}` adds **rigid overlapping
pieces** of the scanned glove over that material. Use it for images. Visible
seams open when bent, particularly over the knuckles and at the thumb. The
palm and thumb can differ from the contact shape by up to 13 mm in thumb
opposition. Neither variant models fabric mass, fabric contact or deformation.

## Reproduce the locked OBJ and PNG inputs

Run from the repository root on Linux x86-64. The offline generator used
Python 3.13, bpy 5.3.1, MuJoCo 4.1.0, NumPy 2.5.5, SciPy 1.18.1, Pillow
13.0.0 and trimesh 5.2.2. Use a fresh `$WORK` directory. Supply:

* `$BASE/wuji2_glove_{left,right}/0.3.0/tree` from the corresponding staged
  or materialized padded-hand package, including the locked Wuji STL files.
  The generator checks these bytes and each base package lock.
* `$SUPERDEX` at [6ea0823f](https://github.com/facebookresearch/project_superdex/tree/6ea0823f577a6e1186b16a82a4846f4b346bd6a3/assets/bots/hands/wuji_hand2_2).
  Only the matching side's `render/skin_render.glb` is needed. The generator
  checks both the side and the SHA-256 before reading any buffers.

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
mkdir -p "$WORK/intake"
for side in left right; do
  python -I scripts/prepare_wuji_fabric_intake.py "$side" \
    "$BASE/wuji2_glove_$side/0.3.0/tree" \
    "$SUPERDEX/assets/bots/hands/wuji_hand2_2/$side/render/skin_render.glb" \
    "$WORK/$side"
  cp -R "$WORK/$side/robots" "$WORK/intake/"
done
```

The tool checks the derived files against both recipes' locks. Stage the
four hands and their `robots/assembled/fr3__…` counterparts with the usual
`unienv-sim-assets stage --repo public --intake "$WORK/intake"` workflow.
The second recipe reuses the first recipe's knit files **at intake only**;
each installed hand is self-contained. The original GLBs and intermediate
binary data do not belong in Git. The Wuji model and Meta skin are MIT;
see `LICENSE`, `superdex/LICENSE`, `superdex/NOTICE` and `NOTICE` in each hand.

## What changed

* The padded-hand model supplies the mount, link frames, inertias, armatures,
  drives, limits and every collider. The paired FR3 recipes use the same
  flange transform, adapter, exclusions and palm TCP as `fr3__wuji2_glove_*`.
* The material uses the dorsal knit from the SuperDex textures. The 512 px
  tile spans 11.11 × 9.88 mm (about 1.24 mm per rib), based on the original
  surface UV scale. The base color is multiplied by 1.22 in sRGB so the weave
  remains visible in MuJoCo GL without normal mapping. Normal and ORM maps
  are linear. Cylindrical finger charts and planar charts on caps, recesses
  and the palm preserve the original positions and smooth normals. Only UV
  seams need extra vertices. The exposed mount keeps its original finish.
* The glove uses the actual left and right skin assets, not a reflected mesh.
  Skin weights and fixed attachments determine link ownership. A few fixed
  poses guide the thumb cut offline. The 21 rigid pieces keep the scanned
  surface at rest, with inward overlap bands and three buried web fillers.
  The 1K shell textures omit the black emissive map. On **each** side the
  nail caps, black distal parts and all tip sensor frames except the pinky
  intersect the rest scan, so these visuals are hidden. The adductor pad
  would protrude in opposition, so its visual is hidden too. Their colliders
  remain. The shell adds 35,766 triangles on the left and 35,743 on the right
  over the retained visuals. The visible totals are 152,806 and 153,004.
* A render-role URDF export with a GLB per visual repeats embedded images:
  52 copies of the tile set for Fabric, or 37 tile sets and 21 shell sets for
  Fabric Glove. The source packages share one texture set per material.

## Size per hand

These are measurements for the standalone parts at 0.1.0. Each size pair
is left / right, in MiB. RGB8 counts the decoded pixels once per material,
without mipmaps. Package ZIP excludes external Wuji files. The URDF+GLB
column includes all files from `Asset.export` with `role="render"`.

| Variant | Visual vertices (left / right) | RGB8 | Package ZIP | URDF+GLB |
| --- | ---: | ---: | ---: | ---: |
| Fabric | 114,848 / 115,193 | 2.25 | 4.88 / 4.89 | 28.78 / 28.80 |
| Fabric Glove | 101,826 / 102,051 | 11.25 | 6.55 / 6.56 | 61.34 / 61.35 |

The original padded hand has 83,390 / 83,603 visual vertices. These counts
use the MuJoCo-compiled meshes and include the mount.

## Release checks for 0.1.0

The outer glove keeps SuperDex’s original color. It reads very dark in
MuJoCo GL, especially on the back of the hand at thumbnail size. Only the
knit tile underneath has the brightness adjustment described above.

On standalone hands, the G13 mirror check reports the same advisory as on
`wuji2_glove_*` 0.3.0. On each side, one mount vertex is 5.14–5.22 mm from
the nearest opposing vertex, over the roughly 4.2 mm tolerance. The reflected
point lies within 0.000001 mm of the opposite mount triangle. The two
meshes sample that face differently. The collision meshes are unchanged.
