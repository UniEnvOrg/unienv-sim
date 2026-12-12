"""Compatibility checks for canonical asset hashes in recorded episodes."""
from collections.abc import Mapping
from dataclasses import replace

from ..assets._resources import fingerprint, replace_ir
from ..assets.convert import AssetError
from ..errors import SelectionError


def matches_recorded_asset(ir, record):
    """Compare the exact IR and resource bytes using the recorded importer version."""
    source = record.get("source")
    if ir.provenance is not None and isinstance(source, Mapping):
        version = source.get("importer_version")
        if isinstance(version, str) and version != ir.provenance.importer_version:
            # Version-only cache invalidation is not a semantic asset change.
            # All other IR fields (including the rest of provenance) and the
            # resource closure must still match the original recorded hash.
            ir = replace_ir(ir, provenance=replace(ir.provenance, importer_version=version))
    return fingerprint(ir) == record["content_hash"]


def matches_recorded_physics(handle, record, backend):
    """Verify portable identity, or exactly reconstruct a legacy selected IR."""
    if matches_recorded_asset(handle.canonical_ir, record):
        return True
    if "hash_basis" in record:
        return False
    # Older recordings hashed the recording backend's physics representation.
    # A collision variant can even change resource numbering in a composition.
    # Do not substitute this realization into the replay world or relax the hash.
    try:
        selected = handle.physics_ir_for(backend)
    except (AssetError, SelectionError, OSError):
        return False
    return matches_recorded_asset(selected, record)
