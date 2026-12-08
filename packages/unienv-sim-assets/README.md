# UniEnv Sim — asset packages

The library holds versioned, sources-only asset packages. Package IDs are
paths under `library/`; for example, `robots/parts/arms/fr3` is an arm part,
and `robots/assembled/fr3__franka_hand` is an assembled robot. The local resolver
uses `local://<id>@<spec>` against configured roots such as `library/`, with
the same version selectors as `hf://`.

`package.toml` is authored in the repository. `package.lock.json` records
the staged content and the exact external revisions and part references.
Backend physics variants declare their origin under `[variants.<key>]`.
Staged `package.json` includes that provenance; its file hash contributes to
`package.lock.json`'s content digest. The library contains text metadata,
not re-uploaded upstream asset files.

The library's licence policy separates permissive, non-commercial, and
local-only assets. `unienv_sim_assets.licenses.read_denylist()` loads the
installed publication denylist. It records legacy Wuji files that are not
cleared for the port; it does not apply to Wuji2.

## Resolving packages

`lock(["objects/ycb/cup@^1.2"])` reads the registry index and the selected
release sidecars, returning exact refs without downloading any archives; local
locks use version metadata without hashing payloads. Already stored Hub digest
pins need no metadata download.
`resolve(ref)` returns a verified manifest directory; `load(ref)` opens it as
a UniEnv Sim `Asset`. `Asset.load()` also accepts the registered `hf://` and
`local://` schemes. `HF_HUB_OFFLINE=1` or `offline=True` restricts Hub refs to
complete store entries (observed index yanks are excluded from ranges, not exact pins);
explicit `local://` refs still read configured roots
in place. `UNIENV_SIM_ASSETS_LOCAL` takes a platform path-separated root list.
`UNIENV_SIM_ASSETS_POLICY=public-only` rejects non-public packages, including
parts of a composite; gated downloads require accepting the dataset's terms
and setting `HF_TOKEN`. Concurrent reads of different index revisions can
record yank observations out of order; the next online index read refreshes them.

By default, the resolver reuses a complete version if file sizes and mtimes match its stamp, otherwise warning and re-extracting online or refusing it offline.
Strict mode (`UNIENV_SIM_ASSETS_STRICT=1` or `resolve(ref, strict=True)`) SHA-256 hashes every extracted file on a hit and raises `IntegrityError` if any content fails verification.
New installations always verify archive and file hashes, including externals,
then remove the archives and publish the extracted directory atomically.
An interrupted repair swap is completed under the same release lock before a resolver reuses it.

The sidecar `files` map lists archive members; `external` entries carry their
usual `name`, `url`, `rev`, `path`, `mount` and `include` fields plus a locked
`files` map of upstream-path-relative SHA-256 hashes. Only those locked GitHub
files are fetched at the pinned commit. `PackageLock.all_files()` applies the
mounts and rejects collisions before computing the digest of all package files.
The archive manifest can hold an exact version ref but cannot include its own
content digest; `lock()` produces digest-pinned Hub refs, and the sidecar may
include that digest in its manifest metadata. Resolved Hub assets and their
parts serialize the verified digest pins without modifying the original manifest.
Published compositions require exact `hf://` part refs, not short selectors.

## Version bumps

`unienv_sim_assets.bump.required_bump(old, new)` takes two materialized
`Asset`s and reports the minimum `revision`, `minor`, or `major` bump, or
`none`. It checks canonical IR and the effective physics source for each
B7 backend, including ranked options and fallback keys. Install the `publish`
extra for solid unions and surface-distance checks. A collider split or other
change outside the per-element tolerance gets `minor` only if the link's
solid union remains within tolerance; an unverified union requires `major`.
`BumpTolerances` can tighten, but not loosen, the default version bounds.
The comparison covers portable IR, not compiled simulator parameters: native
bytes that change without an IR difference are reported as a `revision`.
