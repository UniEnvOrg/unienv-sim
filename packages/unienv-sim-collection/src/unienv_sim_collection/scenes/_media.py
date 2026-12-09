"""Resolve non-geometry package sources after the ordinary asset policy checks."""

import json
from pathlib import Path

from unienv_sim.assets.manifest import read_manifest


def package_media(ref: str, kind: str) -> tuple[Path, dict]:
    # Keep the optional assets plugin optional for procedural/local scenes.
    from unienv_sim_assets import resolve

    package = resolve(ref, strict=True)
    data = json.loads((package.path / "package.json").read_bytes())
    if data["kind"] != kind:
        raise ValueError(f"Expected a {kind} package, got {package.id} ({data['kind']})")
    manifest = read_manifest(package.path)
    source = manifest.sources[manifest.canonical]
    if not isinstance(source, Path):
        raise ValueError(f"{package.id} must name a single canonical {kind} file")
    return source, data.get("metadata", {})
