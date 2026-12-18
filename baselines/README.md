# Frozen drift baseline

`drift.json` is a version 1, pre-release snapshot. Its initial data came from
the repository's existing committed conformance reports (`drift.json` and
`mjx.json` under `docs/backends/reports` at `51c3ea4`). For the two Isaac
backends, the source is a fresh 2026-12-07 GPU 0 conformance probe, using the
Isaac packages from `9102634` and MuJoCo 4.0.1 in the anchor subprocess. The
measurements match the rounded values in the [Isaac validation notes](https://github.com/UniEnvOrg/unienv-sim/blob/main/packages/unienv-sim-isaaclab/VALIDATION.md).

The 2026-12-18 OvPhysX snapshot comes from `test_report_only_drift` at
`62672d84b` with OvPhysX 0.6.4.72118723 on GPU 1 and MuJoCo 4.1.0 in the
anchor subprocess. Five independent runs returned identical statistics.
The 4.98 mm peak box translation difference occurred during impact, not at
rest: the box settled at 90.000 mm in OvPhysX and 89.892 mm in MuJoCo.

New unbaselined values are visible in the nightly but do not pass the baseline
coverage gate for a verified tier.

The JSON stores a `reference` label, absolute numerical `floors` by SI unit,
and `drift` records keyed by `(anchor, candidate, scene)`. Each record has
`metrics`, keyed by canonical signal including its unit suffix, with
nonnegative finite `rms` and `max_abs` values. Failures and nonfinite values do
not belong in a baseline.

For a matched statistic, the candidate fails when its value is at least
`max(floor, 1.10 × last_release_value)`. Values strictly below the floor are
always ignored, including drift from an exactly-zero baseline. A newly measured
metric without a baseline is reported as pending; a missing previously
baselined metric or missing required scene is an error, not a pass.

At release time review the actual full-run measurements and commit the new
snapshot as part of that release. Set `reference` to the release version and
commit. Carry this version forward in the development branch until the next
release, or point `--baseline` at a snapshot from the last published tag. The
nightly never rewrites the baseline to match its own measurements.
