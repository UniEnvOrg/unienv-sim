# Checking upstream releases

## Rescanning after an upstream release

The [support matrix](../backends/support-matrix.md) lists the upstream package
versions used to verify each `BackendSpec` (`verified_with`). These are evidence,
not dependency pins or a guarantee about untested releases. Check a running
world's `build_report()["warnings"]` for installed-version mismatches; for
hosted roles, the reported versions come from the simulator host. Nightly's
advisory check can also be run directly: `python scripts/upstream_releases.py`.
It compares stable PyPI releases (or tags for a pinned Git source), not release
notes, and does not gate verification or install anything.

1. Open `docs/backends/upstream/<backend>.yaml` and search upstream release
   notes for its `recheck_when` entries. Record only upstream limitations here;
   keep gaps in our own adapter in its issue tracker or validation notes.
2. In an isolated simulator environment on supported hardware, run each
   listed `probe` with `pytest --pyargs unienv_sim.conformance --backend <backend> -k <test>`,
   then run the full backend conformance. A skipped test or successful API
   readback is not proof of physical or visual support. If `probe` is `null`,
   add a behavioral test for the newly available path before promoting the rung.
3. Update the declared capability, native mapping and fallback only if the
   behavior passes. Update that row's `checked_with` after rechecking it; remove
   the row if the limitation is gone. Update the backend's `verified_with` only
   after verifying the declarations on the new package versions. Refresh the
   conformance evidence and run `mkdocs build --strict`.
