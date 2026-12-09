"""Compatibility checks for canonical asset hashes in recorded episodes."""
from collections.abc import Mapping
from dataclasses import replace

from ..assets._resources import fingerprint, replace_ir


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
