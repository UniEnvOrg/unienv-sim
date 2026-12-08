# UniEnv Sim — asset packages

The library holds versioned, sources-only asset packages. Package IDs are
paths under `library/`; for example, `robots/parts/arms/fr3` is an arm part,
and `robots/assembled/fr3__franka_hand` is an assembled robot.

`package.toml` is authored in the repository. `package.lock.json` records
the staged content and the exact external revisions and part references.
Backend physics variants declare their origin under `[variants.<key>]`.
Staged `package.json` includes that provenance; its file hash contributes to
`package.lock.json`'s content digest. The library contains text metadata,
not re-uploaded upstream asset files.

The library's licence policy separates permissive, non-commercial, and
local-only assets. The publication denylist in `library/denylist.toml`
records legacy Wuji files that are not cleared for the port. It does not
apply to Wuji2.
