# Contributing to the Docs

The `unienv-sim` repository is private, and GitHub Pages can't serve a private repository on the organization's plan. So the built site is published to a separate **public** repository, [`UniEnvOrg/unienv-sim-docs`](https://github.com/UniEnvOrg/unienv-sim-docs), on its `gh-pages` branch, and served at <https://unienvorg.github.io/unienv-sim-docs/>. That repository holds only built HTML; the sources stay here.

## What CI does

| Workflow | When | What |
| --- | --- | --- |
| `.github/workflows/docs.yml` | Every push and pull request | `mkdocs build --strict` with the shared theme. Any warning (a broken link, a missing snippet, a failing generator) fails it. |
| `.github/workflows/docs.yml` | Pushes to `main` | Also deploys the site as the `dev` version |
| `.github/workflows/docs-release.yml` | Every published GitHub release | Builds at the release's tag and deploys it as a version named after the tag; a full release also moves `latest` |

Both deploy with [mike](https://github.com/jimporter/mike) to the docs repository, and both are skipped (not failed) when the `DOCS_DEPLOY_KEY` secret is not set. [Docs Versions](docs-versions.md) describes the versions and the root redirect.

## One-time setup

1. Create the public repository `UniEnvOrg/unienv-sim-docs` (it can start empty; the first deploy creates `gh-pages`).
2. Create a deploy key pair: `ssh-keygen -t ed25519 -C unienv-sim-docs-deploy -N "" -f docs_deploy_key`.
3. In `unienv-sim-docs` → Settings → Deploy keys, add `docs_deploy_key.pub` with **write access**.
4. In `unienv-sim` → Settings → Secrets and variables → Actions, add the private key `docs_deploy_key` as the secret `DOCS_DEPLOY_KEY`. Delete both local key files afterwards.
5. After the first successful deploy, in `unienv-sim-docs` → Settings → Pages, serve from the `gh-pages` branch, folder `/`.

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
| Support matrix | `docs/gen_support_matrix.py`, from `packages/*/pyproject.toml` entry points and `docs/backends/reports/*.json` | Change a backend's spec, or run `scripts/refresh_conformance_reports.sh` and commit the reports (see [Running the Conformance Kit](../guides/running-conformance.md#refreshing-the-reports-on-this-site)) |
| Code examples | `examples/*.py`, included with `--8<--` | Edit the example, run `scripts/run_doc_examples.py --show NAME`, update the output quoted on the page, and confirm with `--check` |
| Changelog | `CHANGELOG.md` at the repository root | Edit it there |
