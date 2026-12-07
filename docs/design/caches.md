# Core runtime cache ownership

The caches below deliberately do not share one invalidation strategy. Some retain immutable metadata, while others participate in device-buffer ownership or in a single simulator tick.

| Owner | Key and lifetime | Why this bound / invalidation |
| --- | --- | --- |
| Render pipeline `_DenseImageCache` | Camera/output in the current pipeline; NumPy publication weakly tracks a separate array-interface owner | At most the routed outputs of the scene. Full rebuild and renderer restart clear it. Sparse writes reuse storage only when no published view can still read the old contents. |
| `RemoteSimWorld._HostCaches` | One unmasked state, one sensor snapshot, and one node snapshot | The operation that changes a value drops its corresponding entries. Transport health is checked before returning a cached value. Masked reads don't populate the full-state cache. |
| Plugin metadata | Import directory plus filesystem identity, and provider/group/name plus a `sys.path` fingerprint | Bounded LRUs (128 directory scans, 64 group lookups, 256 distribution versions) cover a typical environment without retaining old environments indefinitely. Standard installs change the fingerprint, and `refresh_plugins()` handles unusual in-place changes. |
| Project TOML | Absolute file path and stat identity, bounded to 16 files | Edits and replacements invalidate by stat. A composed world snapshots placement independently of this cache. |
| Scene sampler and codec | Stable field path hashes (4096), type/encoded field tables (512 per table) and evaluated dataclass type hints | The bounded key sets span authored scenes; the unbounded hints cache is keyed by the small set of schema classes used by the codec. Per-row sampler draws are not shared across scenes. |
| Lighting and textures | Capabilities to processing profile (64); source file identity to pixels (4) / reductions (64); generated textures keyed by recipe (128) | Keep the expensive image set small. Generated textures have a 60-second refresh window, recheck the artifact on disk, and fall through to the content-addressed cache. |
| Native option schema | Static package resource key (unbounded `read_schema`) | One key per installed backend schema; contents are stable for the life of a process. |
| GL probe | Requested platform, driver, device selector and probe command (8) | A cached result never changes which already-loaded GL platform may be used in the process. |
| Viz geometry and overlay | Geometry kind (finite shape vocabulary), rasterized glyph runs keyed by text (128), and one lazily selected implementation | Immutable helpers for repeated draws; runtime debug primitives and camera leases remain separately owned. |
