# Cold import and first reset: MuJoCo and MJWarp

Measured with `import_time.py` on four MuJoCo Menagerie assets, one fresh process per row,
with MuJoCo 4.0.1, `mujoco-warp` 4.0.1, Warp 1.19.0 and an RTX PRO 6000 Blackwell.
The baseline is `ec15540`. These are single runs with `cProfile` enabled; the values are
useful for attributing work, not a claim about a latency distribution. Cold and warm refer
to the UniEnv Sim cache only. Simulator/JIT caches were retained. The composition phase
includes `freeze_scene()` after the scene-contributions merge. There were no cameras, but
the default world still built its fused render role. Validation is measured separately.

| Backend | Asset | Python import | Cold `Asset.load` | Validate | Compose | Fingerprint (part of assembly) | Assembly | Compile / upload + first reset |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| MuJoCo | FR3 | 3.264 → 3.349 | .362 → .311 | .002 → .002 | .085 → .045 | 1.203 → .228 | 2.912 → 1.136 | .190 → .216 |
| MuJoCo | Panda with hand | 3.432 → 3.707 | .475 → .383 | .004 → .004 | .085 → .047 | 1.337 → .365 | 3.049 → 1.265 | .187 → .175 |
| MuJoCo | Apollo | 3.535 → 3.255 | .908 → .782 | .005 → .005 | .086 → .044 | .384 → .287 | 1.876 → 1.119 | .609 → .655 |
| MuJoCo | Soccer kit | 3.546 → 3.484 | .754 → .359 | .015 → .015 | .079 → .045 | .806 → .368 | 1.216 → .722 | .091 → .089 |
| MJWarp | FR3 | 6.016 → 6.093 | .371 → .374 | .002 → .002 | .732 → .732 | 1.185 → .227 | 3.072 → 1.067 | 2.237 → 2.357 |
| MJWarp | Panda with hand | 6.567 → 6.842 | .444 → .392 | .004 → .004 | .746 → .730 | 1.446 → .309 | 3.171 → 1.158 | 2.455 → 2.729 |
| MJWarp | Apollo | 6.803 → 6.510 | .954 → .832 | .005 → .005 | .729 → .634 | .359 → .278 | 1.965 → 1.152 | 2.585 → 2.581 |
| MJWarp | Soccer kit | 6.417 → 6.318 | .771 → .399 | .015 → .015 | .726 → .781 | .581 → .253 | 1.002 → .590 | 4.087 → 2.705 |

Build + first reset below is assembly + compile/upload + first reset, **not** Python import,
`Asset.load`, validation, or composition. Hosted figures use real `manifest.json` packages
with explicit `mujoco`/`mjwarp` native files, the same file as the canonical `*` and a SHA-256
check. They used no generated export. Native is direct load + reset, including Warp upload
for MJWarp, but not UniEnv Sim's batched buffers, sensor/contact bookkeeping or step graphs.

| Backend | Asset | Generated cold | Generated warm | Hosted cold build | Hosted warm build | Hosted `Asset.load` cold / warm | Direct native |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| MuJoCo | FR3 | 3.102 → 1.352 | .408 → .352 | .184 | .179 | .310 / .103 | .192 |
| MuJoCo | Panda with hand | 3.236 → 1.440 | .534 → .455 | .143 | .189 | .348 / .124 | .186 |
| MuJoCo | Apollo | 2.485 → 1.773 | 1.024 → .794 | .725 | .669 | .746 / .139 | .671 |
| MuJoCo | Soccer kit | 1.308 → .811 | 1.170 → .588 | .122 | .113 | .442 / .264 | .097 |
| MJWarp | FR3 | 5.309 → 3.424 | 2.326 → 2.506 | 2.056 | 2.146 | .355 / .106 | .945 |
| MJWarp | Panda with hand | 5.626 → 3.887 | 2.690 → 2.911 | 3.147 | 2.512 | .402 / .127 | 1.035 |
| MJWarp | Apollo | 4.549 → 3.733 | 2.954 → 2.719 | 3.486 | 2.536 | .839 / .163 | 1.455 |
| MJWarp | Soccer kit | 5.090 → 3.295 | 3.387 → 3.123 | 2.790 | 2.672 | .337 / .228 | 1.124 |

All times are seconds. Direct native and composed MuJoCo timings can straddle one another
between fresh processes. The hosted path still imports the canonical IR to establish state
and kinematics; on a genuinely cold cache that includes a native compile. Apollo spends
most of cold `Asset.load` there. An additional unprofiled check on FR3/Apollo/Soccer found
.168/.706/.116 s hosted cold build + reset, with .030/.018/.018 s composition.
A second unprofiled FR3 manifest pointed at **two distinct XML paths** (same model,
separate authored files and digests): hosted `Asset.load` was .511 s cold (two native
compiles and the structural check) and .078 s warm; composition was .018 s and build +
reset was .158/.203 s cold/warm, versus .217 s direct native. This is the path used when
shipping genuine simulator-specific files; their content may change the costs.

## What changed and what remains

- FR3 profiling attributed about 1.0 s to scanning OBJ dependencies one line at a time,
  vs .08 s hashing bytes. The byte scan now decodes only candidate `mtllib` lines. The
  native OBJ reuse guards still reject vertex colors, polygons and multiple materials,
  but test literal line prefixes rather than scanning every byte with separate multiline
  regexps. FR3 texture work was about .06 s after the change; native files still reuse
  original mesh bytes when eligible.
- JSON serialization does less typing introspection per record and uses the C JSON encoder
  for cache writes. This matters especially for the soccer-kit IR. The backend registry is
  discovered once per composition, rather than independently for each role.
- An explicit source pointing to the canonical file uses the same authoritative parse;
  aliases still require a consistency check. Distinct sources reuse the structural/FK check
  only for matching typed IRs, alias maps and role. Feature checks that read mesh or texture
  data do not use that cache. Export hashes still include all referenced resources.
- On a generated cold build the trace shows one explicit compile for canonical import,
  two `MjSpec.to_xml` calls that validate the standalone physics and render exports, and one
  explicit compile for the composed world. Warm builds reuse validated exports. The hosted
  build skips the two standalone exports and attaches the authored model once. The native
  path also now preserves unclamped free-joint coordinates under authored defaults and
  supports native fixed-tendon drives reducible through a linear joint equality (e.g. Panda).
- MJWarp's eager CUDA graph capture is a separate cost, typically about 1.3–2.2 s here;
  `put_model` + `put_data` themselves usually took .07–.13 s after device initialization.
  For scene editing, the opt-in `defer_step_graph=True` moves step-graph capture to first step:
  on FR3, generated cold build + reset was 1.94 s and hosted was .93 s, versus 3.42 s and
  2.06 s with eager capture. The deferred first step cost 1.22–1.29 s. This moves the work;
  it does not remove it or change the number of simulated steps. The default remains eager.

Run the benchmark with each `<asset-dir>/manifest.json` pointing at its authored XML via
`*`, `mujoco` and `mjwarp` (and optionally listing the XML's SHA-256 in `hashes`):

```bash
python packages/unienv-sim/benchmarks/import_time.py /path/to/asset/manifest.json \
  --backend mujoco --backend mjwarp --hosted --targets '' \
  --out import-timings.jsonl --profile-dir import-profiles
```

Add `--defer-step-graph` to measure deferred MJWarp capture and its first-step cost.
