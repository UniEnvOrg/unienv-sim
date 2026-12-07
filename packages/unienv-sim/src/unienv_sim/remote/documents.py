"""Plain build data over RPC; canonical IR and native assets travel by file reference only."""
from collections.abc import Mapping
from dataclasses import asdict, replace
from functools import cached_property
from pathlib import Path, PurePath

import numpy as np

from ..assets._cache import export_cached
from ..assets.asset import Assets
from ..assets.convert import LossEntry, LossReport, get_exporter
from ..assets.exporters.ir_json import read
from ..assets.overrides import AssetOverrides
from ..scene.sample import SceneSample


def scene_document(scene):
    def strip(e):
        return replace(e, asset=f"shared-cache:{e.name}")
    return replace(scene, robots=tuple(map(strip, scene.robots)), objects=tuple(map(strip, scene.objects)),
                   deformables=tuple(map(strip, scene.deformables)),
                   slots=tuple(replace(s, choices=tuple(map(strip, s.choices))) for s in scene.slots)).to_dict()


def archive_assets(spec, physics, visual, roles):
    archive = {}
    bundles = {}
    for assets in (physics, visual):
        role = assets.role
        available = getattr(spec, role, None)
        targets = available.asset_targets if available is not None and role in roles else ()
        docs = archive[role] = {}
        for name, handle in assets.items():
            key = id(handle.ir)
            if key not in bundles:
                bundles[key] = str(export_cached(handle.ir, get_exporter("ir-json"), None, False).path.absolute())
            docs[name] = dict(ir=bundles[key], role=role, files={t: str(handle.file(t).absolute()) for t in targets},
                              losses={t: [asdict(e) for e in handle.loss(t).entries] for t in targets},
                              source_key=handle.source_key, source_path=str(handle.source_path.absolute()) if handle.source_path else None,
                              joint_map=dict(handle.joint_map), body_map=dict(handle.body_map), overrides=handle.overrides.to_dict())
    return archive


class FileHandle:
    def __init__(self, doc, load_ir):
        self._doc = doc
        self._load_ir = load_ir
        self.role = doc["role"]
        self.source_key = doc["source_key"]
        self.source_path = Path(doc["source_path"]) if doc["source_path"] else None
        self.supplied = self.source_key is not None
        self.joint_map, self.body_map = doc["joint_map"], doc["body_map"]
        self.overrides = AssetOverrides.from_dict(doc["overrides"])

    @cached_property
    def ir(self):
        return self._load_ir(self._doc["ir"])

    def file(self, target):
        try:
            path = Path(self._doc["files"][target])
        except KeyError:
            raise ValueError(f"Hosted {self.role} asset target {target!r} was not declared for the role") from None
        if not path.is_file():
            raise FileNotFoundError(f"Host cannot read {path}; mount the shared cache and supplied assets at the same paths")
        return path

    def loss(self, target):
        return LossReport(tuple(LossEntry(**e) for e in self._doc["losses"][target]))


def open_assets(archive):
    irs = {}

    def load(path):
        if path not in irs:
            irs[path] = read(path).ir
        return irs[path]

    return tuple(Assets({name: FileHandle(doc, load) for name, doc in archive[role].items()}, role)
                 for role in ("physics", "render"))


def pack_sample(sample):
    def pack(value):
        if isinstance(value, Mapping):
            return {k: pack(v) for k, v in value.items()}
        if isinstance(value, np.ndarray) and value.dtype.kind in "OUS":
            return (value.shape, [str(x) if isinstance(x, PurePath) else x for x in value.ravel().tolist()])
        return value
    return sample.phase, sample.env_ids, pack(sample.values)


def open_sample(doc):
    def unpack(value):
        if isinstance(value, Mapping):
            return {k: unpack(v) for k, v in value.items()}
        if isinstance(value, tuple):
            shape, values = value
            arr = np.empty(len(values), dtype=object)
            arr[:] = values
            return arr.reshape(shape)
        return value
    return SceneSample(doc[0], doc[1], unpack(doc[2]))
