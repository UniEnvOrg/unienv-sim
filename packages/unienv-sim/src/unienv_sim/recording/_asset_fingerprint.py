"""Compatibility checks for canonical asset hashes in recorded episodes."""
from collections.abc import Mapping
from dataclasses import replace
import json
from pathlib import Path
import re
from urllib.parse import quote

from ..assets._resources import _document_bytes, _ir_document, fingerprint, portable_fingerprint, replace_ir
from ..assets.cache_store import cache_home
from ..assets.convert import AssetError
from ..errors import SelectionError


REPLAY_HASH_VERSION = 3


def _poses(document):
    """Only AssetIR Pose fields, never material colours or arbitrary controller data."""
    for link in document["links"]:
        for geom in (*link["visuals"], *link["collisions"]):
            yield geom["origin"]
            if "reference" in geom["geometry"]:
                yield geom["geometry"]["reference"]
    for entry in (*document["joints"], *document["frames"]):
        yield entry["origin"]
    for closure in document["loop_closures"]:
        yield closure["anchor_a"]
        yield closure["anchor_b"]


def _quantize(value):
    if isinstance(value, float):
        return round(value, 9) or 0.0  # normalize negative zero
    if isinstance(value, list):
        for i, item in enumerate(value):
            value[i] = _quantize(item)
    elif isinstance(value, dict):
        for key, item in value.items():
            value[key] = _quantize(item)
    return value


def replay_fingerprint(ir, *, version=REPLAY_HASH_VERSION):
    """Round canonical float64 values to 1e-9, ties to even (v2 and v3).

    V3 first chooses the sign of each pose quaternion by its first significant
    wxyz component, so opposite representatives of a rotation hash alike.
    Only differing values can straddle a rounding boundary. For ~1e-16
    noise on each side, assuming uniform position within a bin, the risk
    is ~2e-7 per differing value. Resource bytes remain exact.
    """
    data = json.loads(_ir_document(ir, portable=True))
    if version == 3:
        for pose in _poses(data):
            quat = pose["quat"]
            if next((c for c in quat if abs(c) > 1e-9), 0) < 0:
                pose["quat"] = [-c for c in quat]
    elif version != 2:
        raise ValueError(f"unsupported replay hash version: {version}")
    prefix = f"replay-v{version}\0".encode()
    return fingerprint(ir, _document=prefix + _document_bytes(_quantize(data)))


def recorded_replay_fingerprint(asset, *, version=REPLAY_HASH_VERSION):
    """Return the replay hash a recording of this asset would store.

    Pass an Asset (including its overrides) for a fixed object. Like scene
    composition, finalize programmatic inertia before hashing. For objects
    with scene-specific changes, e.g. a free root attachment, pass the
    world's physics AssetHandle instead: it is already finalized.
    """
    from ..assets import Asset

    ir = asset._with_programmatic_inertia().ir if isinstance(asset, Asset) else asset.canonical_ir
    return replay_fingerprint(ir, version=version)


def recorded_cache_roots(assets):
    """Only this episode's export paths can anchor a legacy cache relocation."""
    roots = set()

    def collect(path):
        if isinstance(path, str) and (match := re.match(r"^(.+)/exports/[0-9a-f]{64}/", path)):
            if Path(match[1]).is_absolute():
                roots.add(match[1])

    for records in (assets["physics"], *assets.get("render", {}).values()):
        for record in records.values():
            collect(record.get("source_path"))
            if isinstance(record.get("source"), Mapping):
                collect(record["source"].get("source_path"))
            for artifact in record.get("artifacts", ()):
                collect(artifact.get("path"))
                for file in artifact.get("files", ()):
                    collect(file.get("path"))
    return sorted(roots)


def _rebased_documents(document, roots):
    # Match the start of a JSON path value, not text containing a path or a
    # sibling cache whose name merely starts with the same characters.
    def literal(path):
        return json.dumps(path).encode()[1:-1]

    current = str(cache_home())
    plain = re.compile(rb'([:,\[]")' + re.escape(literal(current)) + rb'(?=/)')
    uri_start = rb'([:,\[]"file:(?://(?:localhost)?)?)'
    for root in roots:
        if root == current:
            continue
        old = literal(root)
        paths = plain.sub(lambda m: m[1] + old, document)
        # Importers can emit literal file:/ paths or percent-escaped file URIs.
        previous = document
        for src, dst in ((literal(current), old), (quote(current).encode(), quote(root).encode())):
            rebased = re.sub(uri_start + re.escape(src) + rb'(?=/)', lambda m: m[1] + dst, paths)
            if rebased != previous and rebased != document:
                yield rebased
            previous = rebased


def matches_recorded_asset(ir, record, *, roots=(), comparisons=None):
    """Require a full hash match, using the recorded importer version."""
    source = record.get("source")
    if ir.provenance is not None and isinstance(source, Mapping):
        version = source.get("importer_version")
        if isinstance(version, str) and version != ir.provenance.importer_version:
            # Version-only cache invalidation is not a semantic asset change.
            # All other IR fields (including the rest of provenance) and the
            # resource closure must still match the original recorded hash.
            ir = replace_ir(ir, provenance=replace(ir.provenance, importer_version=version))

    def matches(key, actual, *, rebased=False):
        if comparisons is not None:
            label = f"rebased {key}" if rebased else key
            comparisons.append(f"{label}: recorded={record[key]}, actual={actual}")
        return actual == record[key]

    if "replay_hash_version" in record or "replay_hash" in record:
        tag = record.get("replay_hash_version")
        if type(tag) is not int or tag not in (2, 3) or "replay_hash" not in record:
            if comparisons is not None:
                comparisons.append("unsupported or incomplete replay hash version")
            return False
        return matches("replay_hash", replay_fingerprint(ir, version=tag))

    document = _ir_document(ir)
    if matches("content_hash", fingerprint(ir, _document=document)):
        return True
    if "portable_hash" in record:
        return matches("portable_hash", portable_fingerprint(ir))
    return any(matches("content_hash", fingerprint(ir, _document=data), rebased=True)
               for data in _rebased_documents(document, roots))


def matches_recorded_physics(handle, record, backend, *, roots=(), comparisons=None):
    """Verify portable identity, or exactly reconstruct a legacy selected IR."""
    if matches_recorded_asset(handle.canonical_ir, record, roots=roots, comparisons=comparisons):
        return True
    if "hash_basis" in record or "replay_hash_version" in record:
        return False
    # Older recordings hashed the recording backend's physics representation.
    # A collision variant can even change resource numbering in a composition.
    # Do not substitute this realization into the replay world or relax the hash.
    try:
        selected = handle.physics_ir_for(backend)
    except (AssetError, SelectionError, OSError):
        return False
    return matches_recorded_asset(selected, record, roots=roots, comparisons=comparisons)


def physics_mismatches(handles, metadata):
    """Yield asset names and the failed comparisons for one episode."""
    assets = metadata["assets"]
    roots = recorded_cache_roots(assets)
    backend = metadata["backends"]["physics"]
    for name, record in assets["physics"].items():
        comparisons = []
        if name not in handles:
            yield name, "missing physics asset"
        elif not matches_recorded_physics(handles[name], record, backend, roots=roots, comparisons=comparisons):
            yield name, "; ".join(comparisons)
