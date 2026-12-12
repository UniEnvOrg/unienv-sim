"""Staging envelope and shared release metadata conventions."""
from pathlib import Path
from tempfile import NamedTemporaryFile

from ..ref import AssetRef, Version
from ..resolver import NC, PUBLIC
from ..spec import _json_bytes, _package_id

REPOS = {"public": PUBLIC, "nc": NC}
NO_PHYSICS = {"hdri", "texture", "material", "layout"}
SIDECAR = "sidecar.json"
REPORT = "verify-report.json"
VERIFY_REPORT_SCHEMA = 6
LOADED_REPORT = "reports/loaded.json"
FRAME_SHEET = "reports/frame-sheet.png"
LOCK = "package.lock.json"


def write(path, data):
    write_bytes(path, _json_bytes(data) + b"\n")


def write_bytes(path, payload):
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temp = Path(stream.name)
        try:
            stream.write(payload)
            stream.close()
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


def staged(staging):
    found = [staging / SIDECAR] if (staging / SIDECAR).is_file() else sorted(staging.rglob(SIDECAR))
    found = [file.parent for file in found if (file.parent / "tree").is_dir()]
    if not found:
        raise ValueError(f"No staged packages at {staging}")
    return found


def exact(sidecar):
    id, version = _package_id(sidecar["id"]), str(Version.parse(sidecar["version"]))
    tier = sidecar["tier"]
    return str(AssetRef(id, version, REPOS[tier], sidecar["digest"])) if tier in REPOS else None


def public_only():
    import os

    return os.environ.get("UNIENV_SIM_ASSETS_POLICY") == "public-only"
