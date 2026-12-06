"""Lossless IR JSON bundles. Original references are preserved verbatim."""
from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import shutil

from .._codec import dump, load
from .._resources import bind, references, resolve, resource_files
from ..convert import AssetError, Diagnostic, ExportResult, ImportResult
from ..ir import AssetIR
from ._common import Output


@dataclass(frozen=True)
class IRJSONExporter:
    target = "ir-json"
    version = "1"

    def export(self, ir, out_dir, *, role=None, proxy_visuals=False):
        out = Output(ir, out_dir, role, False, self.target)
        paths = {}
        try:
            for i, ref in enumerate(references(ir)):
                src = resolve(ir, ref)
                files = resource_files(src)
                common = Path(os.path.commonpath([p.parent for p in files]))
                prefix = Path("resources") / f"{i:05d}"
                for lexical, file in files.items():
                    dest = out.path(prefix / lexical.relative_to(common))
                    if dest.resolve() != file:
                        shutil.copyfile(file, dest)
                    if lexical == src:
                        paths[ref] = dest.relative_to(out.root).as_posix()
            main = out.path("asset.ir.json")
            with main.open("w", encoding="utf-8") as stream:
                json.dump({"version": 1, "ir": dump(ir), "resources": paths}, stream, indent=2, allow_nan=False)
        except (OSError, ValueError) as exc:
            raise out.fail("IR_JSON_WRITE", exc) from exc
        diagnostics = () if role is None and not proxy_visuals else (Diagnostic(
            "info", "IR_JSON_LOSSLESS", "IR JSON always includes both roles; role/proxy selection was ignored"),)
        return ExportResult(main, tuple(out.files), diagnostics=diagnostics)


def read(path):
    path = Path(path)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        if "ir" not in payload:
            return ImportResult(load(AssetIR, payload))
        if payload.get("version") != 1:
            raise ValueError("unsupported IR bundle version")
        ir = load(AssetIR, payload["ir"])
        root = path.resolve().parent
        paths = {ref: (root / name).resolve() for ref, name in payload["resources"].items()}
        if set(paths) != set(references(ir)) or any(not p.is_relative_to(root) or not p.is_file() for p in paths.values()):
            raise ValueError("missing or out-of-bundle resource")
        return ImportResult(bind(ir, paths))
    except (OSError, ValueError, KeyError, AttributeError, TypeError) as exc:
        raise AssetError("Unable to read IR JSON", (Diagnostic("error", "IR_JSON_READ", str(exc), str(path)),)) from exc
