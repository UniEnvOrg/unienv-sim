# Hosted asset packages and cache

A hosted package contains source files, not generated IR or simulator exports.
Call `Asset.load("path/to/package")` or pass its `manifest.json` directly.

```json
{
  "version": 1,
  "canonical": "*",
  "sources": {
    "*": "robot.urdf",
    "mujoco": {"file": "robot.xml", "strict": false},
    "blender:render": {"options": [
      {"priority": 100, "file": "preview.usda", "name": "preview"},
      {"priority": 0, "file": "robot.urdf", "name": "portable"}
    ]}
  },
  "licenses": {"*": "Apache-2.0", "meshes/logo.obj": "CC0-1.0"},
  "hashes": {}
}
```

Paths are package-relative POSIX paths. A listed hash is a 64-digit SHA-256
of the file and is verified before importing. Include hashes for every file
you publish, including meshes, textures, and included documents. Licenses
are SPDX expressions by file, with `"*"` as the default. Omitted integrity
or license entries are not inferred. `asset.manifest` exposes the declarations
and `asset.consistency` gives the checks on explicit sources. `strict: false`
relaxes that named source check; it does not make a meaning-changing ranked
option eligible. Use `canonical_option` (name or priority) if the canonical
entry is ranked and the top option must not define the asset's meaning.

```sh
python -m unienv_sim assets warm ./assets --backends mujoco genesis
python -m unienv_sim assets warm ./assets --backends blender --no-native
python -m unienv_sim assets prune --max-size 50GiB
python -m unienv_sim assets parity ./assets --out reports/parity.json
```

`warm` primes normal role/variant conversions, then builds a scene with the
installed simulator in a subprocess to prime native preprocessing. Use
`--device` to match your session, `--no-native` to warm only generated files,
and a normal hosting configuration for out-of-process plugins. `parity`
checks each source through import, validation, lossless JSON, and every
export/re-import target; it writes the corpus report and a separate manifest
consistency report. The hosted-asset CI workflow uploads both as artifacts.

Exports and the supported import cache live in `~/.cache/unienv_sim` (honoring
`XDG_CACHE_HOME`), `~/Library/Caches/unienv_sim`, or
`%LOCALAPPDATA%\unienv_sim\Cache`. Set `UNIENV_SIM_CACHE` to override the root.
The cache records last use instead of relying on filesystem atime. A background
check runs at most daily and expires entries unused for 30 days; change this
with `UNIENV_SIM_CACHE_MAX_AGE_DAYS` (nonpositive disables it). `prune` evicts
least recently used entries to its size budget. Don't run `prune` against files
needed by a live hosted session that may reopen them later. Native simulators
own their own preprocessing caches and the core does not evict them.

### Mechanical mount landmarks

An end-effector package can set `[frame] mount_face = "mount_face"` and define
that landmark in `[interface].frames` on the link with the mounting surface.
Place the landmark at the mating centre with local +Z pointing into the tool.
This does not replace the `mount` attachment frame or change approach, opening
or TCP conventions. For a composition, `[frame] mount_face = "g_mount_face"`
and `mount_to = "flange"` (or the adapter's prefixed child frame) tell G13 to
compare the assembled datums at home. The centres must agree within 1 mm and
normals within 1°; clocking, fasteners, surface fit and collision clearance
require separate review.

### Asset-library Frame sheets

Arm sheets mark the interface and named mounting sites at home, with small
triads showing their local axes. End-effector sheets mark authored fingertip,
pad and TCP sites. `[frame]` can also name landmarks using `tips`, `thumb`,
`pads` and `tcp`. A declared link reference is shown as a link origin, not
as a fingertip or pad centre. Missing points are listed on the sheet; no
unlabelled fingers or mesh-derived contact points are drawn. Assembled sheets
use the same declared tool landmarks at the effective assembly pose and add
the assembly's own non-mounting frames. To override the mounted tool's `tips`,
`pads` or `tcp`, name the desired points in the assembly's `[frame]` using
the final, prefixed graft names.

### Test assets in the catalogue

Reference assets for simulator or controller tests can declare
`[metadata.catalog]` with `group = "test"` in `package.toml`. They keep their
physical kind and normal package gates, but appear under **Test assets** in
both the Asset Library and the render catalogue, not in the normal robot or
object sections.
