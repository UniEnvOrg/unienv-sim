"""Portable IR JSON bundles. Lossless exports preserve original references verbatim."""
from __future__ import annotations

from dataclasses import dataclass
from functools import partial
import json
import os
from pathlib import Path
import shutil

from ..._quality import validate_floor
from .._export_quality import quality_export
from .._resources import _ir_document, bind, references, resolve, resource_files
from ..convert import AssetError, Diagnostic, ExportResult, ImportResult, native_exception
from ..ir import AssetIR
from .primitives import Output


@dataclass(frozen=True)
class IRJSONExporter:
    target = "ir-json"
    version = "1"

    @quality_export
    def export(self, ir, out_dir, *, role=None, proxy_visuals=False):
        return self._write(ir, out_dir, role=role, proxy_visuals=proxy_visuals)

    def _write(self, ir, out_dir, *, role=None, proxy_visuals=False, extra_refs=(), document=None):
        out = Output(ir, out_dir, role, False, self.target)
        paths = {}
        diagnostics = []
        try:
            for i, ref in enumerate(dict.fromkeys((*references(ir), *extra_refs))):
                src = resolve(ir, ref)
                files = resource_files(src)
                common = Path(os.path.commonpath([p.parent for p in files]))
                prefix = Path("resources") / f"{i:05d}"
                for lexical, file in files.items():
                    dest = out.path(prefix / lexical.relative_to(common))
                    if lexical != src and not file.is_file():
                        diagnostics.append(Diagnostic("warning", "IR_JSON_MISSING_SIDE_FILE",
                                                      f"Referenced side file was already absent: {lexical}", str(src)))
                        out.discard_file(dest)
                        continue
                    if dest.resolve() != file:
                        shutil.copyfile(file, dest)
                    if lexical == src:
                        paths[ref] = dest.relative_to(out.root).as_posix()
            main = out.path("asset.ir.json")
            scopes = getattr(ir, '_quality_parts', {})
            scoped = any(v is not None or c is not None for _, v, c in scopes.values())
            if document is None:
                with main.open("w", encoding="utf-8") as stream:
                    data = {"version": 1, "ir": ir.to_dict(), "resources": paths}
                    if scoped:
                        data['quality_parts'] = scopes
                    json.dump(data, stream, indent=2, allow_nan=False)
            else:
                with main.open("wb") as stream:
                    stream.write(b'{"version":1,"ir":')
                    stream.write(document)
                    stream.write(b',"resources":')
                    stream.write(json.dumps(paths, separators=(",", ":")).encode())
                    if scoped:
                        stream.write(b',"quality_parts":')
                        stream.write(json.dumps(scopes, separators=(",", ":"), allow_nan=False).encode())
                    stream.write(b'}')
        except (OSError, ValueError) as exc:
            raise out.fail("IR_JSON_WRITE", exc) from exc
        if role is not None or proxy_visuals:
            diagnostics.append(Diagnostic("info", "IR_JSON_LOSSLESS",
                                          "IR JSON always includes both roles; role/proxy selection was ignored"))
        return ExportResult(main, tuple(out.files), diagnostics=tuple(diagnostics))


@dataclass(frozen=True)
class HostIRJSONExporter(IRJSONExporter):
    """Internal shared-cache bundle; readable by the ordinary v1 loader."""
    version = "1-host-compact"

    def export(self, ir, out_dir, *, role=None, proxy_visuals=False):
        return self._write(ir, out_dir, role=role, proxy_visuals=proxy_visuals, document=_ir_document(ir, sort_keys=False))

    def _prepare_cached(self, ir):
        # Preserve mapping iteration order in the host's decoded IR. The
        # cache address for this internal exporter hashes that exact document.
        document = _ir_document(ir, sort_keys=False)
        return document, partial(self._write, document=document)


def read(path):
    path = Path(path)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        if "ir" not in payload:
            return ImportResult(AssetIR.from_dict(payload))
        if payload.get("version") != 1:
            raise ValueError("unsupported IR bundle version")
        ir = AssetIR.from_dict(payload["ir"])
        if scopes := payload.get('quality_parts'):
            if not isinstance(scopes, dict) or scopes.keys() - {link.name for link in ir.links}:
                raise ValueError('Invalid quality part scope')
            for part, visual, collision in scopes.values():
                if not isinstance(part, str):
                    raise ValueError('Invalid quality part name')
                validate_floor('min_visual_quality', visual)
                validate_floor('min_collision_quality', collision)
            object.__setattr__(ir, '_quality_parts', {key: tuple(row) for key, row in scopes.items()})
        root = path.resolve().parent
        paths = {ref: (root / name).resolve() for ref, name in payload["resources"].items()}
        if not references(ir).keys() <= paths.keys() or any(not p.is_relative_to(root) or not p.is_file() for p in paths.values()):
            raise ValueError("missing or out-of-bundle resource")
        return ImportResult(bind(ir, paths))
    except (OSError, ValueError, KeyError, AttributeError, TypeError) as exc:
        d = Diagnostic("error", "IR_JSON_READ", "could not read IR JSON bundle", str(path),
                       line=getattr(exc, "lineno", None), column=getattr(exc, "colno", None), element="ir",
                       native=native_exception("JSON", exc), hint="Supply a valid IR JSON document and its referenced resources.")
        raise AssetError("Unable to read IR JSON", (d,)) from exc
