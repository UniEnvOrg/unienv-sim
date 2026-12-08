"""Stage a selection from the pinned legacy checkout into local A2 roots.

No network and no publication. Asset payloads are copied as authored; object
catalogue metadata and derived geometry are written to staged package.json.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory

from unienv_sim_assets.licenses import package_tier

from .catalog import GRASPABLE

_DATASETS = {
    "ycb": ("textured.obj", {"**": "MIT"}),
    "gso": ("model.obj", {"*.xml": "MIT", "LICENSE": "MIT", "**": "CC-BY-4.0"}),
    "abo": ("model.obj", {"**": "CC-BY-NC-4.0"}),
}


def _geometry(path):
    import numpy as np
    import trimesh

    mesh = trimesh.load(path, force="mesh")
    # The legacy bounds query is axis-aligned; express the same bounds as
    # center, full dimensions, identity rotation; legacy footprint_radius
    # is half of that box's local XY diagonal about its center.
    bounds = mesh.bounds
    extents = bounds[1] - bounds[0]
    return {"obb": [bounds.mean(axis=0).tolist(), extents.tolist(), [1., 0., 0., 0.]],
            "radius": float(np.linalg.norm(extents[:2]) / 2)}


def stage_catalogue(legacy: Path, destination: Path, collection: str, ids: list[str]):
    """Stage named objects from an e8d0530 local checkout, preserving their licence tier."""
    if collection not in _DATASETS:
        raise ValueError(f"No local migration recipe for {collection!r}")
    mesh, licenses = _DATASETS[collection]
    source = legacy / "unienv_genesis_collection/assets/objects" / collection
    catalogue = json.loads((source / "catalog.json").read_text(encoding="utf-8"))
    if collection != "ycb":
        labels = legacy / "scripts/data" / f"{collection}_graspable.json"
        graspable = set(json.loads(labels.read_text(encoding="utf-8")))
    for raw in ids:
        # Keep the legacy spelling when selecting the intake, but package IDs
        # in A2 are lowercase. Never let the name select a path outside intake.
        if raw not in catalogue or not re.fullmatch(r"[A-Za-z0-9_]+", raw):
            raise ValueError(f"Unknown {collection} object {raw!r}")
        incoming = source / raw
        id = f"objects/{collection}/{raw.lower()}"
        target = destination / id
        if target.exists():
            raise FileExistsError(f"Already staged: {target}")
        metadata = dict(catalogue[raw])
        metadata["graspable"] = GRASPABLE in metadata["tags"] if collection == "ycb" else raw in graspable
        metadata.update(_geometry(incoming / mesh))
        model = {"ycb": f"{raw}.urdf", "gso": "model_freejoint.xml", "abo": mesh}[collection]
        if not (incoming / model).is_file():
            raise FileNotFoundError(incoming / model)
        target.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix=".stage-", dir=target.parent) as staging:
            payload = Path(staging) / "package"
            shutil.copytree(incoming, payload)
            if (source / "LICENSE").is_file():
                shutil.copyfile(source / "LICENSE", payload / "LICENSE")
            record = {"id": id, "version": "1.0.0", "kind": "object", "metadata": metadata,
                      "tier": package_tier(licenses.values()), "licenses": licenses}
            (payload / "package.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
            (payload / "manifest.json").write_text(json.dumps({"sources": {"*": model}}, indent=2) + "\n", encoding="utf-8")
            payload.rename(target)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("legacy", type=Path, help="path to the pinned legacy checkout")
    p.add_argument("destination", type=Path, help="output local root (UNIENV_SIM_ASSETS_LOCAL)")
    p.add_argument("collection", choices=_DATASETS)
    p.add_argument("ids", nargs="+", help="legacy catalogue IDs, case-sensitive")
    args = p.parse_args()
    stage_catalogue(args.legacy, args.destination, args.collection, args.ids)


if __name__ == "__main__":
    main()
