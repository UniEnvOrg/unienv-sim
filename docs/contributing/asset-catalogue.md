# Publishing asset cards

The Asset Library loads its live catalogue from the public `UniEnvOrg/unienv-sim-asset-renders` dataset. The docs build writes only the page shells; it does not contact Hugging Face. There is no per-release catalogue change to merge into Git.

After the **source asset release** is published, stage its newest stable packages and exact composition dependencies from the released digests. Render the required classes to the A8 store. NC packages remain gated in the source repo: their card renders are public, but do not copy archives or stock verification reports to the renders repo. The exporter strips NC verification and source-detail fields from public catalogue cards.

Default cards use the newest non-yanked **stable** version, matching default and range resolution in the asset API. A non-yanked prerelease appears only as an exact version-and-digest reference on a stable card; it does not select or supply the card's default media. A package with no non-yanked stable version has no default card. Use an exact asset-registry reference to access a prerelease without a stable card. Yanked versions are omitted from catalogue discovery, but remain accessible through exact resolver references where permitted. These rules do not unfreeze any published media.

Catalogue export requires disjoint package IDs between the public and NC source indexes, including yanked and prerelease history. Registry references are repo-scoped, but catalogue entries and render paths are not: any overlap aborts the export before media or catalogue writes, rather than selecting a tier. The exporter also rejects mirrors whose source tier conflicts with the live index; same-tier mirrors may repeat an exact version only with the same digest. When verifying a published render recipe, the exporter reads the sidecar only from the source repo and release in that version’s index row, then checks every part’s exact repo, version, and digest. Missing or mismatched sidecars are not resolved against `main` or the other tier.

For metadata-only patches, `--reuse-stills-from-parent` accepts `--parent-renders-git <bare-repo>` with `--parent-renders-revision <40-hex-commit>` to verify the pinned render records and LFS pointers locally, downloading only missing still bytes.

For an inertial or collider change on a single-source object or fixture, select just the static OVRTX route (for example `--renderer isaaclab-newton.ovrtx`) and set `UNIENV_SIM_ASSET_HDRI` to the pinned studio file. Reuse requires identical visual content and files, home pose, standing rotation, framing points, camera, lighting and render recipe. Colliders must also match on links without visuals. Missing evidence, held or corrected visuals and fallback renders require fresh pictures. The receipt and release sidecar identify the parent pin, proof (`mass-only` or `collider-and-mass-only`), input hash and image SHA-256. Only the image is reused: G7 physics and G8 run again.

To export from the Hub without a package mirror, run:

```sh
python scripts/render_asset_previews.py --export-docs --dry-run --store "$STORE" \
  --published hub --published-pins cards.csv --readback metadata --max-files-per-commit 1200
```

The 1,200-file cap keeps batches small enough to finish uploads before signed links expire under the shared request limit. After a stop between media commits, repeat the dry run with the same pins and store. Check the remaining writes before resuming: the exporter reuses committed media and publishes the live index only in the last commit.

`cards.csv` has columns `id,version,digest`, one newest stable release per ID, with the full `sha256:` digest. Extra columns are ignored. Exact composition parts supply attribution and render keys, not extra cards. The plan lists and counts `stale-unselected` cards whose displayed release is older than today's default. Check these explicitly: the exporter leaves their cards and media unchanged. Without `--published-pins` the normal latest-version check applies to every card. Use exact pins separately from staging, exclusions and other refresh modes.

Hub mode pins each source index, reads public sidecars by Git blob ID (Git must be installed), and reads the ZIP directory and `package.json` using HTTP ranges. It does not install packages or cache archives. It checks the file inventory against the published digest and the member against its SHA-256 before caching the JSON under the unienv-sim cache. A changed source head, missing part, missing hash, or server that ignores ranges stops the export. Release recipe checks still require the same sidecar at the indexed release. Gated sources require the usual access; only the render store supplies new pictures.

For large public selections the exporter fetches a temporary, shallow metadata pack with Git’s 1 MiB blob filter and LFS disabled. It requests any missing JSON blobs in groups of 16. Hub mode paces the Git and Hub API requests together (235 per 306 seconds, counting a reservation of five for each Git fetch). Run only one export at a time; this process-local limit does not coordinate with other jobs.

Alternatively, review `scripts/render_asset_previews.py --export-docs --dry-run --store <store> --published dir://<published-mirror>` before running without `--dry-run`. The report separates media operations from catalogue operations. Omit staged or withdrawn packages; if a published package is blocked by a known correction, explicitly exclude it until the exact render is available. A missing Filament still can be deferred only by approval for that exact render key (`--filament-pending <render-key>`), until GPU1 Vulkan pinning is verified. Missing stills in any other class or a missing referenced render fail the export.

The export writes and reads back the media before publishing `catalog/index.json` and its shards in one final commit. Media URLs use exact commits, and the browser pins all shards to the revision that supplied the live index. Release-specific previews or media commits can be compared without publishing the catalogue. For the one-time migration, `--catalogue-seed` takes a validated legacy snapshot; after the first catalogue commit the exporter reads the live catalogue and rejects a seed.

After each commit, `--readback metadata` (the default) anonymously checks the size and Git blob ID or LFS SHA-256 of every written file at that exact commit. It also compares downloaded bytes for all catalogue files, the version README, every updated path and up to 64 other files per commit (seeded by the logged commit SHA). Use `--readback full` to download and compare every written file instead.

Use optional authored `[metadata.catalog] min_unienv_sim = "<semver>"` and `asset_spec = <integer>` to document requirements above the normal asset spec. A card marks these when its minimum exceeds the loader version or asset spec supported by the docs build being viewed. `[metadata.catalog] group = "test"` puts a package in Test assets, outside the regular counts.
