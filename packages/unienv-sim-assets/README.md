# UniEnv Sim — asset packages

The library holds versioned asset packages and pinned aliases. Package IDs are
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

`lock(["objects/ycb/cup@^0.1"])` reads the registry index and the selected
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
`files` map of upstream-path-relative SHA-256 hashes. Only those locked GitHub or HF dataset
files are fetched at the pinned commit. `PackageLock.all_files()` applies the
mounts and rejects collisions before computing the digest of all package files.
URDF packages whose glTF meshes are authored in their URDF link axes can set
`urdf_mesh_axes = "urdf"` in `package.toml`. The generated manifest and package
digest bind this opt-in. URDF parsing retains those mesh axes instead of the
usual glTF Y-up to Z-up conversion. Simulators receive a local IR conversion
rather than the unmodified URDF when that would bypass the import option.

The archive manifest can hold an exact version ref but cannot include its own
content digest; `lock()` produces digest-pinned Hub refs, and the sidecar may
include that digest in its manifest metadata. Resolved Hub assets and their
parts serialize the verified digest pins without modifying the original manifest.
Published compositions require exact `hf://` part refs, not short selectors.

## Auditing a bolted mount

`unienv_sim_assets.publish.mating` measures an assembly's **visual triangle
meshes**, not the advertised attachment frames or collision hulls. Select each
mating face by link and visual geometry name, a seed point and outward normal
in the visual's local coordinates, an inward slice depth, and a radius range
that separates the intended fasteners from other apertures. For a slotted
plate, select `profile="slot"` (straight capsule) rather than `"circle"`.
The diagnostic finds the seating facets and fits the internal mesh contours;
it raises `ValueError` for missing evidence or unmatched hole counts.

```python
from unienv_sim_assets.publish.mating import Face, compare, extract

arm = extract(asset.ir, Face(arm_link, arm_visual, arm_plane, 0.0005, (0.002, 0.003)))
tool = extract(asset.ir, Face(tool_link, tool_visual, tool_plane, 0.0005, (0.002, 0.004), "slot"))
measurements = compare(arm, tool, fastener_radius=0.003)
```

The report separates lateral offset, signed seating gap, tilt, equivalent
clock corrections, and signed fastener clearance. Slot midpoint diameter need
not equal the flange bolt circle: clearance is measured against the actual
section contours. Choose a section below the chamfer and repeat at any other
constraining depths. This is a diagnostic, not a release gate or a physical fit
certificate; it does not establish thread engagement, dowel/pilot fit, access
for bolt heads or tools, or strength.

## Version bumps

`unienv_sim_assets.bump.required_bump(old, new)` takes two materialized
`Asset`s and reports the minimum `revision`, `minor`, or `major` bump, or
`none`. It checks canonical IR and the effective physics source for each
supported backend, including ranked options and fallback keys. Install the `publish`
extra for solid unions and surface-distance checks. A collider split or other
change outside the per-element tolerance gets `minor` only if the link's
solid union remains within tolerance; an unverified union requires `major`.
`BumpTolerances` can tighten, but not loosen, the default version bounds.
The comparison covers portable IR, not compiled simulator parameters: native
bytes that change without an IR difference are reported as a `revision`.

### Versioning before validation

New packages start at `0.1.0`, the default if `package.toml` omits `version`.
A caret on major zero stays in the specified minor: `^0.3` selects `0.3.x`,
and `^0.3.1` starts at `0.3.1`. Before 1.0, a breaking change bumps the minor;
other changes that need a bump increment the patch. The first stable release
is an explicit `1.0.0` after human validation and user approval. Publishing
any `X.0.0` with `X ≥ 1` requires `--human-validated --approver "PUBLIC NAME OR ROLE"`
and the usual publish confirmation. The flag and the approver text are public
in the released sidecar; the CLI never derives the approver from an account.

## Staging, verifying and releasing

Use `unienv-sim-assets[publish]` and run from the package directory (or pass
`--library PATH`). For a local release rehearsal:

```sh
unienv-sim-assets stage objects/ycb/example --out staging --target dir:///tmp/assets-public
unienv-sim-assets verify staging --ovrtx-store renders --target dir:///tmp/assets-public
unienv-sim-assets publish staging --repo public --target dir:///tmp/assets-public --dry-run
unienv-sim-assets publish staging --repo public --target dir:///tmp/assets-public
unienv-sim-assets yank objects/ycb/example@0.1.0 --reason 'Superseded' --target dir:///tmp/assets-public
```

For re-releases, run `unienv-sim-assets fill-local-copies --library library
--out "$COPIES" "$SRC"` with one or more source trees. It copies only files
whose SHA-256 occurs in an external lock. Pass `--local-copies "$COPIES"`
to **each** of stage, verify and publish to use those copies. This is not an
offline mode: the exact Hub revision must be public and ungated. Batched
path metadata must match the local bytes (LFS SHA-256 or Git blob ID),
which must also match the lock. Metadata request errors stop the operation.

Missing, mismatched and non-Hub inputs use the normal downloader; mismatches
also emit a warning. `--max-downloads N` limits external downloads per command
(default 100 with `--local-copies`; use 0 to forbid them). Verify records
`external_reads` per package, including any predecessor reads. The limit and
counts exclude package archives and metadata requests.

- **Stage** copies `repo:` and `intake:` files (supply `--intake PATH`), checks
  external pins, writes `library/<id>/package.lock.json`, and creates a fresh
  `staging/<id>/<version>/` envelope. `tree/` is the plain manifest directory;
  `package.toml`, the lock, archives and `sidecar.json` are beside it, not in
  it. The archived manifest has no self-referential digest; the sidecar copy
  carries the exact, digest-pinned published ref. Stage one release's parts
  and composites together, or pin a part already in the target index. Staging
  refuses to overwrite a lock with a different digest at a version already
  indexed for that tier. Check against the real target (or a current local copy
  of its index) before committing locks; an empty `dir://` rehearsal has no
  published versions to compare. Verify rechecks against its target snapshot.
  Only `stage` writes staged ZIPs. `zip-v1` records the packer format/version and
  build/runtime zlib versions; split parts are independently readable ZIPs.
- **Verify** records G1–G14 against a target index snapshot. It uses the core
  parity CLI; pass `--host-env BACKEND=ENV` for backends in separate runtime
  environments. The default release matrix runs the full MuJoCo audit and one
  native OvPhysX rest configuration (mass, inertia, pose and five steps; no
  collision/actuator sweeps). Genesis, Newton, MJX and MJWarp report
  `not_verified`: admissible, but never passes. MuJoCo and OvPhysX both need
  an admissible row, but either can be an explicit `gave_up` disposition.
  At least one must be a measured pass or a measured approximation with
  evidence. `--backends all` runs the full six-platform diagnostic, and
  `--backends none` is a simulator-free preflight. A physics release also needs
  a nonblank A8 OVRTX still from the exact package and part digests. Run the
  card renderer with `--renderer isaaclab-newton.ovrtx --still-only` on the
  OVRTX lane and give its `--store` to `verify --ovrtx-store`. When Newton
  cannot load the authored physics, `--renderer ovphysx.ovrtx --still-only`
  can instead draw with the loaded OvPhysX world. The still records its actual
  renderer and physics backend; a detached still cannot stand in for the
  OvPhysX route. When the exact package declares a legacy standing quaternion,
  the OvPhysX still uses it for the preview pose and camera framing only.
  For an eligible rebased USD asset, the Newton OVRTX still records the native
  mesh alignment as a versioned render realization (currently epoch 5).
  Verify checks the single loaded still against the exact staged source,
  its source-to-link transform, bound materials/subsets, and pinned dependency
  hashes; publish rechecks the bound receipt. The old portable still cannot
  substitute on that Newton route. Ordinary native stills, unaffected portable
  stills and motion keep their existing identities; the named historical
  corrections require aligned evidence even in sidecar-only catalogue views.
  A matching receipt does not waive visual review, license rules, or real G7
  physics observations. Without a matching frame, the physics run stays deferred,
  even if one physics backend is `gave_up`. The still is a visual check,
  not an additional physics verdict. The publisher reopens the bound frame.
  HDRI, texture and layout keep the existing G7 exemption. The raw loaded
  matrix under the envelope's `reports/` is hash-bound when publish must
  recheck a disposition or inspection note. Ordinary verdicts are bound by
  the sidecar hash. All
  content checks and parity probes read a private snapshot reconstructed from
  the hash-checked ZIPs and external files. Compositions use the snapshots of
  their same-release parts too; rewriting scratch recipe paths does not change
  the pinned recipe that gets released. A successful native audit whose only
  shortfall is an approved property readback limit counts as `passed` with
  `inspection_notes` (`check`, `detail`, `ledger_key`). This covers the cooked
  PhysX hull and pair-table readbacks, measured drive response with unavailable
  live-impedance readback, and checked Newton part-reference equality readback.
  The publisher re-evaluates the bound raw matrix against the exact check scope
  in `docs/backends/upstream/`. The notes do not cover approximations, failed
  checks, changed variants or missing or inconclusive transient probes.
  G10 normally rejects private paths. If an unchanged, pinned upstream USD
  layer records absolute authoring paths in descriptive strings, the package
  may declare `upstream_path_metadata = "retained"` in `[attribution]`. G9
  must verify the upstream bytes. G10 checks the uncomposed USD layer, including
  crate metadata, and reports only per-file counts (`upstream_metadata_paths`).
  The attribution includes a disclosure. Asset references, local identities,
  authored files and files listed in `attribution.modified` are not exempt.
  A descriptive-only version (G8 `descriptive_only`: every file except the
  descriptive metadata is byte-identical to the latest published parent)
  reuses that parent's G7 rows and binds the parent's OVRTX still from the
  render store instead of rerunning the simulators. If the still is missing,
  `verify --published-renders DIR` can instead bind that exact parent's
  published card. Mirror `renders/<id>/<version>/ray-traced-pbr/{render.json,still.webp}`
  from `UniEnvOrg/unienv-sim-asset-renders` under `DIR` and put its 40-character
  commit hash in `DIR/REVISION`. Corrected or native-aligned visuals still
  require the full store. The report records
  `gates.G7.reused_from`. Publish refuses reuse if a newer version has been
  published since, if the change is no longer descriptive-only, or if the
  rows differ from the parent's published rows. Rows that need raw evidence
  (dispositions, inspection notes), or a different backend selection, run
  the full gate.

  `verify --skip-settled-bump` skips the slow G8 geometry comparison when the
  declared bump is already the largest one for the version line (a new minor
  before 1.0), because no finding could require more. The report then records
  `required: major` with `compared: false`. Smaller bumps are always compared.

  `verify --support-hold` additionally measures a resting hold on MuJoCo and
  OvPhysX and records it in `gates.G7.support_hold` (`status: recorded`, or
  `error` with a detail). It is a diagnostic only and never blocks
  verification or publishing. With the package upright, the default-pose
  collider AABB is centered over a fixed 22 mm slab whose XY size is the
  larger of 6 m and the collider extent plus 1 m; `world.step()` runs 20 s at
  5 ms. Each backend row reports the deepest collider penetration in seconds
  15–20 (`depth_m`), whether the object left the slab (`lost`), root travel
  (`late_motion_m`) and tilt (`tip_deg`). A few millimetres of resting
  penetration in one simulator, such as OvPhysX's GPU simplification of hulls
  over 64 vertices or faces, is a documented backend limitation, not a
  package defect.

  To record an explicitly approved `gave_up`, pass `--disposition-row FILE`.
  Use the default release backend set for a MuJoCo or OvPhysX disposition;
  dispositions for the other backends require `--backends all`. Each file is
  a JSON object with one `row` for one backend and the exact staged package ID,
  version, and digest. The row must include a specific non-empty
  `give_up.reason.detail` (not a placeholder such as “failed”) and evidenced
  attempts, each naming that same stock backend ID with a variant label,
  parameters object, and nonempty evidence object. An `unsupported_physics`
  reason must supply `feature` and a nonempty `elements` array and name both
  in `detail`: e.g. `feature = "spatial tendon"`, `elements = ["cable"]`,
  `detail = "The backend cannot represent the spatial tendon cable."`.
  A missing USD file is not grounds to skip OVRTX. Verify
  skips only that backend for the matching package and binds the raw row into
  the envelope; publish validates it independently. `gave_up` is not a pass.
  Every selected simulator without an explicit disposition is measured fresh.
  Top-level `verify-report.json` summarizes a multi-package staging directory;
  each envelope has its own digest-bound report.

  A local supervisor can pass a `parity.SupervisedRunner` to `verify.verify`
  or `cli.main`. The verifier owns the stock subprocess and binds its
  interpreter, device, environment and retry plan. Optional `before(backend)`
  waits for resources; `observe(backend, pid)` may stop the owned child (for
  example, for excess memory). A stopped run is not evidence.
- **Publish** and **yank** show their plan and require explicit confirmation;
  `--dry-run` never creates a repo, commits, or tags. Use the same target for
  verification and release. An unrelated index update does not invalidate a
  current-schema verification report. Publish checks version availability,
  pinned parts and the predecessor in the current index; if the predecessor
  changed, it reruns the compatibility comparison. The commit is still atomic
  against the snapshot used for the plan. Older verify-report schemas require
  verification again.
  An interrupted `dir://` publish can resume from byte-identical unindexed
  version directories; the atomic index swap is the commit point. On the Hub,
  normal publication checks the new tag's commit and complete payload path list
  from Hub metadata, without downloading the staged payload again. The final
  compare-and-set commit to `main` installs the new index and payload together:
  it copies stored LFS objects and sends regular Git files from the locally
  verified release snapshot (the SDK would otherwise re-download Git files
  to send them inline). These changes need no repo migration, new credentials,
  or changed verify reports. Once published, check the intended rows on latest
  `main` and optionally smoke-test a representative resolve or load in a clean
  cache; do not download all assets again just to check Hub storage.
  A failed attempt can leave an unindexed preparation, not an indexed version
  pointing to a missing revision. If the prepared tag already exists and
  `main` still equals the reviewed parent, recover it with
  `publish STAGING --resume-prepared PLAN SHA256 COMMIT READBACK_DIR`. Use the
  approved canonical stock plan JSON, its SHA-256, the reviewed full tag
  commit OID, and a private local readback directory. In recovery, `--dry-run`
  runs all validation and can retain verified sidecar bodies locally, but
  makes no remote writes. Recovery rechecks the complete staged plan and tag
  contents; it paces immutable sidecar downloads and verifies their SHA-256
  and size, including cached bodies. It cannot create a branch, tag, or repo.
  After interactive confirmation it can only finalize the original release
  through the same parent-checked `main` commit, without an SDK re-download
  of its regular Git files. If the commit response is lost or
  fails, inspect the remote heads before doing anything; never replay a write.
  Without `--target`, `--repo public|nc` selects the corresponding Hub dataset.
  Use `--create-repo` only for an approved first publish; the NC dataset must
  be auto-gated. With `dir://`, the path is the selected repo's root; pass
  `--peer-target dir://PATH` when a recipe also uses parts from the other tier.
  `UNIENV_SIM_ASSETS_POLICY=public-only` refuses NC content. A yank only updates
  the index; exact versions remain available. The Python resolver APIs above
  remain the interfaces for consumer resolution, materialization and locks.
- **Licences**: `unienv-sim-assets licenses RECORDING_OR_JSON --out NEW_DIRECTORY`
  writes `NOTICE` and `licenses.json` using recording/scene/build provenance,
  including NC restrictions and composition parts. `--offline` uses cached
  package files when fetching the named notices.

### Arm flange collision geometry (G14)

For each `flange` or `flange_*` frame of an arm, the maximum collision +Z
must not exceed the maximum visual +Z by more than **0.1 mm**. Some arms
place the flange frame at a wrist datum rather than on the physical face,
so the reference is the visual geometry, not the frame origin. The verifier
measures the flange link and all links connected to it through fixed joints
in either direction. A group with colliders needs visual geometry to
establish the bound.

The verifier also checks the fixed group on the parent side of a **coaxial
terminal hinge**, against that group's own visual maximum. Rotation about
the flange axis preserves Z, so the verifier measures at joint zero. An
axis must be parallel or antiparallel (absolute cosine ≥ 1 − 1e−9) and pass
within 1 μm of the flange origin; otherwise the report says `not coaxial`.
For this pre-flange group only, overshoot above the same 0.1 mm tolerance
blocks release when the collider reaches **Z > −5 mm**. Seats and adapters
start at Z = 0, so the band protects the interface while more distant
overshoots are `reported` without blocking release. The flange's own fixed
group has no such exemption.

`verify-report.json` records each collider's maximum, the group's visual
maximum and the overshoot in metres.
G14 blocks release even before 1.0. It does not test radial clearance or
replace contact checks with moving fingers.

### Canonical frames and graduation (G13)

Declare the existing canonical IR frame in `package.toml`; this declaration
never rotates or translates the asset:

```toml
[frame]
up = "+z"
front = "+x"  # or "none" for a rotationally symmetric object
origin = "base"
```

End effectors preserve the vendor mount frame. Declare `approach` and `open`
as the signed axes in that mount frame; no particular axes are required.
`pads` identifies two canonical pad links or frames in negative-to-positive
opening order; with unordered geometry only the opening line can be inferred.
For dexterous hands, `palm` and `thumb` name a palm-centre link or frame and
a thumb link or frame. A palm link uses the centre of its geometry bounds
**in the mount frame** (not its link origin); use an explicit palm-centre frame when it has no geometry.
`open` is the unique signed cardinal axis nearest to palm-to-thumb at the
authored home keyframe, measured in the mount frame. When `palm` and `thumb`
are declared, `pads` can also name two or more canonical pad references for
the approach centroid; their order does not define opening.
Canonical names can be inferred for audits, but are not a declaration.
A mirrored EEF declares `side = "left"` or `"right"` and `mirror` as an exact
selector for the opposite side staged together or already indexed. The peer
opening axes are measured on both sides and must reflect across XZ (only
the Y sign flips). A nonstandard declaration needs a `reason`; it remains a reported deviation,
not a pass. An object's front is reviewed by a human, never guessed from the
collision hull. HDRIs, textures and layouts have no physical frame.

G13 checks finite proper rotations and positive mesh scales, and applies
broad category size bounds (longest home extent: 2.5 cm–1 m for EEFs,
0.15–5 m for arms, 0.15–12 m for assemblies, 5 mm–4 m for objects,
0.025–8 m for fixtures, 5 mm–8 m for mounts, 0.02–8 m for bases, and
0.1–100 m for scenes). An object's authored +Z rest pose passes if the centre
of mass projects strictly inside its support polygon with more than 1% of
its maximum extent in clearance, capped at 1 mm. A projection on or within
that margin of the boundary is inconclusive. The first check uses the lowest
coplanar points (10 nm mesh precision floor), with analytic contacts for
curved primitives. Only a failure, not an inconclusive result, gets a second
check: project points within 0.2% of the larger horizontal extent above the
floor. The same clearance must hold, and `atan(h / w)` must be at most 0.5°,
where `h` is the greatest height of a support polygon vertex above the floor
and `w` is the polygon's minimum width. The report records both clearances,
the band and the angle. The lowest-COM stable pose is reported only for
comparison; a tall upright object may be stable.
Origin uses 1 mm for ground height and 5% of the full X/Y dimension for
centring. Robot bases use a 1 mm ground tolerance. Front uses the authored
default keyframe when specified (otherwise the key named `home`): all exported
home TCPs, including names such as `left_tcp` (or a bare arm's flanges),
must lie forward and within 15° in XY. A missing or incomplete
or out-of-limit home on an articulated asset is insufficient evidence, not a
failed direction. A nonstandard origin with a reason is shown independently as a deviation, with the standard
origin measurement retained. For paired stations, the common forward
heading is measured from their midpoint. The same angular tolerance is used
for approach and parallel-pad axes. Mirroring compares the largest nearest-vertex distance
in both directions after XZ reflection, within 1 mm or 2% of extent, whichever
is larger. The report lists missing and inconclusive evidence separately and
may suggest a root quaternion (w, x, y, z), never applying it.

`verify --frame-sheets` writes a front/side/top orthographic sheet at
`reports/frame-sheet.png`; it uses CPU MuJoCo (Mesa `libOSMesa` and PyOpenGL).
A collision-only asset uses visible neutral collision geometry. Every panel
must contain visible geometry pixels before the sheet can be used as evidence.
At `0.x` the gate is advisory. For releases with numeric version `X.0.0`
(`X >= 1`, including prereleases), a passing gate and a hash-bound sheet are
required for physical assets. Review the sheet before using
`publish --human-validated --approver 'Public name or role'`. The publish
plan shows the local sheet path and SHA-256; the release sidecar records
`frame_sheet_confirmed.sha256`, not the local path. The PNG remains local
verification evidence and does not add another file to the release.

`[licenses]` rules apply in author order to every file, including generated
JSON metadata. Vetted upstream GitHub folders (`github:org/name`) and HF
**dataset** folders (`hf://datasets/org/name`) use full commit revisions.
The initial stage lists the pinned folder and locks the included files; at
that revision, subsequent stages use exactly that locked list. Review an
updated lock when changing the upstream selection. External bytes are in
`tree/`, never the ZIP. Set `[attribution]` `notices` to package-relative
licence and NOTICE paths, `text` to the required attribution (including any
modification attribution), and `modified` to modified paths, including
sources produced by variant generators.

`[parity.triage.<backend>]` supplements the loaded report, not its pass/fail
result. A refusal can supply a `reference` for an upstream finding or
`tracking` for an adapter refusal. To triage an unexplained finding, name its
`check` (and its `subject` for a row with multiple findings) and supply the
cause and supporting reference. For more than one finding, use `items`
instead of a single `check`. Each entry must match exactly one finding by
`(check, subject)`; duplicate declarations and ambiguous matches are rejected.
The finding must explicitly be unexplained, the row cannot have a different
cause, and its reported failure counts must agree with its findings. For example:

```toml
[parity.triage.genesis]
items = [
  { check = "closed_chain_sustained", subject = "asset", cause = "upstream", reference = "docs/backends/upstream/repros/example.md" },
  { check = "closed_chain_sustained", subject = "gripper", cause = "upstream", reference = "docs/backends/upstream/repros/example.md" },
]
```

Each entry needs its own `reference` (upstream) or `tracking` (adapter
refusal). The report preserves the measured items and lists any matched
attributions separately. A reference does not clear other findings, and
infrastructure failures stay incomplete. All six runner rows must be
present; for non-rigid assets, a recorded `not_run` or unexplained secondary
row needs the runner's reason. After time-boxed attempts, a backend with no
measurement can use an explicit administrative `status: "gave_up"` row with
`package: {id, version, digest}` matching the staged package. It must not
contain loaded checks or replace any measured row. Supply the `give_up`
record in the row or in the package's `[parity.triage.<backend>]` table.
The reason records `kind` (`upstream` or `unknown`), `detail`, and the upstream
`reference` if applicable. Each attempt records `remedy`, `variant`, `params`,
`result`, and `evidence`. At least one real loaded pass is always required for
physics packages. Use `[parity.tolerances]` only to tighten G8's A3 bounds.

### Published files and viewer contract

The dataset has `index.json` plus `packages/<id>/<version>/sidecar.json` and
`package.zip` (or `package.<n>.zip` when split). The unsplit asset contributes
exactly two files to its release commit. The index's `release` pins a Hub tag;
`dir://` reads immutable version paths directly. The content `digest` covers
all plain-tree files, including externals; neither parity output nor packing
metadata affects it. `sidecar.json` and each `verify-report.json` identify the
`id`, `version`, `kind`, `tier`, `digest`, SPDX/LicenseRef `licenses`, exact
`file_licenses`, `attribution`, and backend-keyed `parity`. A physics package's
published `parity` has six named backend rows. `variant` is the selected
source key (`"*"` for the default); `null` means no selection was reported,
for example when a backend refused before building. Non-physics packages have
empty parity and skip G7. The normalized rows include `status`, `rung`, `cause`,
`evidence`, `tracking`, `give_up`, and `admissible`. A changed physics source
needs provenance even if strict source checks are enabled. The sidecar shows
native collision measurements against both canonical and selected IR, even
within tolerance. A beyond-tolerance geometry-only variant is an approximation
only when the native comparison agrees with it and no unrelated check fails.
For assembled recipes, loaded rows record every recipe part with non-empty
link ownership, even when deviations are within tolerance. A supplied whole
robot still records ownership, but does not claim it loaded separate part
sources. `evidence.part_variants` lists the actual part paths, exact refs,
selected variant keys, provenance, and affected graft links. An
assembly can report a geometry-only approximation without a top-level variant
if every deviation is explained by those measured part variants.
An explicit, strict supplied assembly Physics USD can use
`[variants."<backend>:physics".realization]` instead of a collision variant.
Declare `tool`, `version`, `recipe`, `author`, `license`, and `files` (the
source and its local dependency SHA-256s, relative to the source directory).
The gate checks the locked licensed closure and compares its collider geometry,
contact parameters, and pair eligibility against the canonical Physics USD
export. The worker must report a passing native realization check for those
same files; an unrelated failure, including an actuator mismatch, still
blocks that row. An admitted PhysX readback gap remains `incomplete`, not a
pass. Composition rows show the native check and differences, or why none was
reported. Published evidence is privacy-checked;
raw verification reports are local, not additional files in the version.

The version-relative **`renders/`** directory is reserved for A8's renderer
images and metadata. A4 creates no renders and does not put them in archives.

## Aliases and size variants

Publish a duplicate object or fixture as its own listing, not a second copy of
the model. The target must already be published, have the same kind and not
itself be an alias. Use an explicit repository and exact version:

```toml
id = "objects/example/mini"
kind = "object"
version = "0.1.0"

[alias]
of = "hf://UniEnvOrg/unienv-sim-assets/objects/example/original@0.1.0"
scale = 0.5       # optional; defaults to 1
mass = 0.3        # optional listing mass in kg for a movable object

[files]
"DERIVATION.md" = "repo:DERIVATION.md"

[licenses]
"**" = "MIT"

[metadata]
scale = 1.0
```

Include the listing's own notices, licences and attribution, naming its source
and the pinned target. Do not include model files or declare sources, variants,
external files, composition or physics. Stage pins the target digest in the
manifest and in `parts.alias` in the lock. Changing the pin, size or mass changes
the digest. A different design needs a regular package with `metadata.variant_of`.

Give dimensions, radius and standing poses at the **final** size. Keep
`metadata.scale` at 1. The packager mirrors `alias.mass` into the listing;
fixtures and fixed objects cannot use it. With no listing mass, leave the
mass unset to preserve density. For example, halving all dimensions divides
mass by eight. The effective size in a scene is `ObjectSpec.scale` times
`asset.intrinsic_scale`; an explicit `ObjectSpec.mass` overrides even a listing
mass. The build report records both size factors and the mass source. Use
`asset.intrinsic_ir` to inspect the package at its listed size outside a scene;
`asset.ir` describes the target before scene scaling.
