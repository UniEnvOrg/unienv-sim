# Docs Versions

The published site, <https://unienvorg.github.io/unienv-sim-docs/>, holds several versions of these docs side by side, with a version selector in the header. They are managed by [mike](https://github.com/jimporter/mike) on the `gh-pages` branch of the public repository `UniEnvOrg/unienv-sim-docs`. Two workflows write to it.

## `dev`: every push to `main`

`.github/workflows/docs.yml` builds the site strictly on every push and pull request. On a push to `main`, it also deploys the build as the version **`dev`**, replacing the previous `dev`.

## Releases: every published GitHub release

`.github/workflows/docs-release.yml` runs when a GitHub release is published. It checks out the release's tag, builds the docs strictly from that tag, and deploys them as a version **named after the tag**, for example `v0.1.0`.

| Release | Deployed as | `latest` alias | Site root |
| --- | --- | --- | --- |
| Full release | `<tag>` | Moved to `<tag>` (`mike deploy --update-aliases <tag> latest`) | `latest` (`mike set-default latest`) |
| Prerelease | `<tag>` | Not moved | Unchanged |

To deploy an older tag that was released before this workflow existed, run **Docs release** manually (`workflow_dispatch`) with the tag, and tick `latest` only if it should become the default.

## The root URL

The site root redirects to the default version:

- Before the first full release, that is `dev`: the `dev` deploy sets it whenever no `latest` exists, so the root works from the first push.
- From the first full release on, it is `latest`, the newest full release.

Once `latest` exists, the release workflow also installs the shared theme's root `404.html`, which sends links without a version segment (`/unienv-sim-docs/concepts/state/`) to the same page under `latest`. Before that, it would redirect in a loop, so it waits.

## Safety

- Both workflows share the concurrency group `docs-gh-pages` without cancellation, so two deploys never race on `gh-pages`: the second waits for the first.
- They push with the `DOCS_DEPLOY_KEY` secret, an SSH deploy key with write access to `unienv-sim-docs` only, loaded into an SSH agent and never printed. Without the secret, the deploy jobs are skipped and the build still runs. See [Contributing to the Docs](index.md#one-time-setup) for the setup.
- `mike` writes `.nojekyll` on every deploy, so GitHub Pages serves the files as built.

## Previewing versions locally

```bash
mike deploy dev          # into a local gh-pages branch; nothing is pushed without --push
mike serve               # browse all local versions with the selector
```
