# Contributing

UniEnv Sim lives in [`UniEnvOrg/unienv-sim`](https://github.com/UniEnvOrg/unienv-sim): the core, one package per backend, the asset library sources and these docs.

## Backends

- [Writing a backend plugin](../guides/writing-a-backend.md): the world, the spec, registration and optional renderer.
- [Running the conformance kit](../guides/running-conformance.md): check a backend and refresh the reports behind the [support matrix](../backends/support-matrix.md).
- <span id="rescanning-after-an-upstream-release"></span>[Checking upstream releases](upstream-releases.md): what to recheck when a simulator releases a new version.
- [Genesis equality drift](../backends/upstream/repros/genesis-robotiq-equality-drift.md) and the other pages under *Upstream reproductions* record minimal cases for simulator issues.

## Assets

- [Asset package naming](asset-naming.md): IDs, handedness and assembled robots.
- [Running the asset corpus](../guides/asset-corpus.md): regression-test importers and exporters on published assets.
- [Publishing asset cards](asset-catalogue.md): how renders and cards reach the online catalogue.

## Docs

- <span id="what-ci-does"></span><span id="one-time-setup"></span><span id="building-locally"></span><span id="generated-content"></span>[Contributing to the docs](docs.md): build the site locally, and where its generated content comes from.
- [Docs versions](docs-versions.md): how `dev` and release versions are published.

## Design notes

The [design document](../design/index.md) explains the decisions behind the project, including parts that are planned but not built. The notes next to it cover the adapter API, cache ownership, and control and performance measurements. They are written for maintainers; users should start with [Concepts](../concepts/index.md).
