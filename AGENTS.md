# Notes for contributors and coding agents

## Asset packages

- Follow [the asset naming rules](docs/contributing/asset-naming.md) for every
  package ID under `library/` and in the hosted asset repos. In short: lowercase
  `snake_case`; chiral parts always end in `_left` or `_right`; single-arm
  assemblies are `<arm>__<eef>` using the full part name, so they end in the same
  side suffix; matched bimanual pairs use the family name without a side.
- New packages start at `0.1.0` and stay `0.x` until a human validates them.
- Non-commercial sources go only to `UniEnvOrg/unienv-sim-assets-nc`.
