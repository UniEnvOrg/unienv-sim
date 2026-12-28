# Contributing to the docs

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
this repository, then publish that branch with GitHub Pages. [Docs versions](docs-versions.md)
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
| Navigation, API reference | `docs/gen_ref_pages.py` | Add a page to `NAV` to place and title it; API pages follow the packages automatically |
| Support matrix | `docs/gen_support_matrix.py`, from `packages/*/pyproject.toml` entry points and `docs/backends/reports/*.json` | Change a backend's spec, or run `python3 scripts/nightly.py` and commit the reports (see [Running the conformance kit](../guides/running-conformance.md#refreshing-the-reports-on-this-site)) |
| Code examples | `examples/*.py`, included with `--8<--` | Edit the example, run `scripts/run_doc_examples.py --show NAME`, update the output quoted on the page, and confirm with `--check` |
| Home page code | Lines 49–58 of `examples/first_scene_mujoco.py` | Update the line range in `docs/index.md` if the example moves |
| Changelog | `CHANGELOG.md` at the repository root | Edit it there |
