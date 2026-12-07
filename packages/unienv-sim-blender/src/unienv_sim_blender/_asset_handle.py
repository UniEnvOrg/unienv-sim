"""Normalize local versus hosted asset metadata at the Blender boundary."""

from unienv_sim.assets.asset import AssetHandle
from unienv_sim.remote.documents import FileHandle


def render_selection(handle: AssetHandle | FileHandle) -> tuple[bool, str]:
    if isinstance(handle, FileHandle):
        selected, target = handle.selection is not None, handle.target
    else:
        report = handle.provenance
        selected, target = report is not None, report.target if report is not None else None
    if target is None:
        path = handle.source_path
        target = 'usd' if path and path.suffix.lower() in {'.usd', '.usda', '.usdc', '.usdz'} else 'gltf'
    return selected, target


def consistency_passed(handle: AssetHandle | FileHandle) -> bool:
    if isinstance(handle, FileHandle):
        return handle.consistency_passed
    return handle.consistency is not None and handle.consistency.ok
