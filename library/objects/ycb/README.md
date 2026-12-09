# YCB Object and Model Set

This library contains all **78** Google 16K models present in both the legacy
collection catalogue and Elpis Lab's [pinned YCB dataset][pin]. Each
`objects/ycb/<id>` is independently staged as `0.1.0`. The three A6 pilot
packages (cracker box, hammer and power drill) retain their published bytes;
the other 75 are first releases.

## Source and licence

Meshes, CoACD collision hulls, MTL files and scan textures remain external,
referenced at `9e8c6488a2ff673d9aa48a91492fb89423c1b106` with per-file SHA-256
locks. The 555 referenced scan files in the complete set were checked against
the pinned Git blob inventory. Scan data is [CC BY 4.0][scans]; credit the
Yale–CMU–Berkeley YCB Object and Model Set (Calli et al., ICAR 2015) and the
Google scans. The Elpis Lab (Copyright 2025) definition and its retained
[MIT notice][notice] are separate from the scan licence. The only source
model bytes owned by each release archive are the derived MJCF wrapper;
upstream mesh and texture bytes are not republished.

## Datum and finish

Like the three pilots, each wrapper translates the source collision AABB to
its bottom centre: centre X and Y at zero and put the lowest collision point
at Z = 0. The same translation is applied to every visual, collider and the
explicit COM. No object was rotated; mass and inertia about the COM are
unchanged. The pinned source's approximate hulls and supplied inertia are used
as authored, not represented as physical ground truth. A centred datum does
not imply a stable support polygon under the G13 rest-pose check; the source
orientation and declared front are retained for human inspection.

The existing texture remains the glTF/PBR base colour. UniEnv adds one
metallic/roughness estimate to the shared scan material, without inventing
separately masked metal regions. Package provenance records the source MJCF
hash, license/credit and each scalar finish rationale.

[pin]: https://github.com/elpis-lab/YCB_Dataset/tree/9e8c6488a2ff673d9aa48a91492fb89423c1b106
[scans]: https://registry.opendata.aws/ycb-benchmarks/
[notice]: https://github.com/elpis-lab/YCB_Dataset/blob/9e8c6488a2ff673d9aa48a91492fb89423c1b106/LICENSE
