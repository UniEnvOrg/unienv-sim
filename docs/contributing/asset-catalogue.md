# Publishing asset cards

The Asset Library loads its live catalogue from the public `UniEnvOrg/unienv-sim-asset-renders` dataset. The docs build writes only the page shells; it does not contact Hugging Face. There is no per-release catalogue change to merge into Git.

After the **source asset release** is published, stage its newest packages and exact composition dependencies from the released digests. Render the required classes to the A8 store. NC packages remain gated in the source repo: their card renders are public, but do not copy archives or stock verification reports to the renders repo. The exporter strips NC verification and source-detail fields from public catalogue cards.

Review `scripts/render_asset_previews.py --export-docs --dry-run --store <store> --published dir://<published-mirror>` before running without `--dry-run`. The report separates media operations from catalogue operations. Omit staged or withdrawn packages; if a published package is blocked by a known correction, explicitly exclude it until the exact render is available. A missing Filament still can be deferred only by approval for that exact render key (`--filament-pending <render-key>`), until GPU1 Vulkan pinning is verified. Missing stills in any other class or a missing referenced render fail the export.

The export writes and reads back the media before publishing `catalog/index.json` and its shards in one final commit. Media URLs use exact commits, and the browser pins all shards to the revision that supplied the live index. Release-specific previews or media commits can be compared without publishing the catalogue. For the one-time migration, `--catalogue-seed` takes a validated legacy snapshot; after the first catalogue commit the exporter reads the live catalogue and rejects a seed.

Use optional authored `[metadata.catalog] min_unienv_sim = "<semver>"` and `asset_spec = <integer>` to document requirements above the normal asset spec. A card marks these when its minimum exceeds the loader version or asset spec supported by the docs build being viewed. `[metadata.catalog] group = "test"` puts a package in Test assets, outside the regular counts.
