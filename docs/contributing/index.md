# Contributing to the Docs

The docs are served at <https://unienvorg.github.io/unienv-sim/>. The
[`UniEnvOrg/unienv-sim`](https://github.com/UniEnvOrg/unienv-sim) repository
keeps sources on `main` and versioned, generated HTML on `gh-pages`.

## What CI does

| Workflow | When | What |
| --- | --- | --- |
| `.github/workflows/docs.yml` | Every push and pull request | `mkdocs build --strict` with the shared theme. Any warning (a broken link, a missing snippet, a failing generator) fails it. |
| `.github/workflows/docs.yml` | Pushes to `main` | Also deploys the site as the `dev` version |
| `.github/workflows/docs-release.yml` | Every published GitHub release | Builds at the release's tag and deploys it as a version named after the tag; a full release also moves `latest` |

Both deploy with [mike](https://github.com/jimporter/mike) to `gh-pages` in
this repository, then publish that branch with GitHub Pages. [Docs Versions](docs-versions.md)
describes the versions and the root redirect.

## One-time setup

In `UniEnvOrg/unienv-sim` → Settings → Pages, choose **GitHub Actions** as the
source. Do not choose **Deploy from a branch**: pushes from the workflow's
`GITHUB_TOKEN` do not trigger a branch-source Pages build. The deploy jobs
use that token to write `gh-pages` and publish with `deploy-pages`.
If the `github-pages` environment restricts deployment refs, allow `main` and
release tags. No SSH deploy key or repository secret is needed.

## Building locally

```bash
pip install -e "packages/unienv-sim[docs]" -e packages/unienv-sim-mujoco -e packages/unienv-sim-genesis \
  -e packages/unienv-sim-mjwarp
scripts/fetch_docs_theme.sh                 # the shared theme into .org-site/ (or pass a local checkout)
mkdocs serve                                # or: mkdocs build --strict
```

The backend packages are installed without their simulators: the support matrix only imports their light spec modules.

## Generated content

| Content | Source | To update |
| --- | --- | --- |
| Navigation, API reference | `docs/gen_ref_pages.py` | Add a page to `DOC_ORDER` to place and title it; API pages follow the packages automatically |
| Support matrix | `docs/gen_support_matrix.py`, from `packages/*/pyproject.toml` entry points and `docs/backends/reports/*.json` | Change a backend's spec, or run `python3 scripts/nightly.py` and commit the reports (see [Running the Conformance Kit](../guides/running-conformance.md#refreshing-the-reports-on-this-site)) |
| Code examples | `examples/*.py`, included with `--8<--` | Edit the example, run `scripts/run_doc_examples.py --show NAME`, update the output quoted on the page, and confirm with `--check` |
| Changelog | `CHANGELOG.md` at the repository root | Edit it there |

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
