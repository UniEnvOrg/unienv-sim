"""Build-time host LRU and atomic, content-addressed candidate files."""
import json
from collections import OrderedDict
from dataclasses import asdict, dataclass
from hashlib import sha256
from math import isfinite
from pathlib import Path
from typing import Any
from weakref import WeakKeyDictionary

import numpy as np  # Host serialization, validation and assembling the upload.
from unienv_sim import Asset
from unienv_sim.assets._resources import resource_files
from unienv_sim.assets._stat_cache import snapshot
from unienv_sim.assets.cache_store import derived_file
from unienv_sim.assets.manifest import ResolvedAssetSource
from unienv_sim.state.kinematics import cross, quaternion_product
from xbarray import get_backend_from_tensor
from xbarray.transformations.rotation_conversions.base import matrix_to_quaternion

from ._identity import _asset_identity, _Identity, _resolve_entry
from .base import GraspSet

_FIELDS = tuple(GraspSet.__dataclass_fields__)
_HOST = get_backend_from_tensor(np.empty(0, dtype=np.float32))


def _axes(xp, approach, opening):
    z = approach / xp.clip(xp.linalg.vector_norm(approach, axis=-1, keepdims=True), min=1e-12)
    y = opening - xp.sum(opening * z, axis=-1, keepdims=True) * z
    y = y / xp.clip(xp.linalg.vector_norm(y, axis=-1, keepdims=True), min=1e-12)
    return xp.stack((cross(y, z, xp), y, z), axis=-1)


@dataclass(frozen=True)
class GraspTable:
    """One upload for a fixed asset ordering. ``values`` is [A, K, 11]."""
    values: Any
    counts: Any  # [A]; valid prefix length of each padded row
    quaternion: Any  # [A, K, 4]; local TCP rotation for this gripper profile


class GraspCache:
    """Caches candidate generation, not scene or backend state.

    ``max_host_bytes`` caps the resident LRU (including metadata allowance),
    not memory held by the caller or the transient mesh decoder. Disk expiry
    uses the core derived-file cache's policy. Returned host arrays are read-only.
    Use a fresh cache per build to re-resolve package selectors and policy. A
    reused cache checks loose-file stat stamps before serving candidates.
    """

    def __init__(self, provider, gripper, *, max_candidates=256, max_host_bytes=256 << 20):
        if type(max_candidates) is not int or max_candidates < 1:
            raise ValueError("max_candidates must be a positive integer")
        if type(max_host_bytes) is not int or max_host_bytes < 0:
            raise ValueError("max_host_bytes must be a nonnegative integer")
        measures = (gripper.width, gripper.depth, gripper.finger_width, gripper.finger_thickness)
        a, o = np.asarray(gripper.approach_axis), np.asarray(gripper.open_axis)
        if (not all(isfinite(x) and x > 0 for x in measures) or a.shape != (3,) or o.shape != (3,)
                or not np.isfinite(a).all() or not np.isfinite(o).all() or np.linalg.norm(np.cross(a, o)) < 1e-8):
            raise ValueError("Grasp gripper dimensions must be positive and its TCP axes finite and independent")
        self.provider, self.gripper = provider, gripper
        self.max_candidates, self.max_host_bytes = max_candidates, max_host_bytes
        self._cache = OrderedDict()
        self._assets = WeakKeyDictionary()
        self._entries = OrderedDict()
        self._host_bytes = 0

    @property
    def host_bytes(self):
        return self._host_bytes

    def _key(self, digest, scale, entry):
        # Only catalogue fields used by geometry affect the key. Tags and prose
        # never alter the generated geometry.
        metadata = None if entry is None else (entry.graspable, entry.obb, [p.quat for p in entry.standing])
        return sha256(json.dumps(("grasps-v2", digest, scale, asdict(self.gripper),
                                  self.provider.key, metadata, self.max_candidates), sort_keys=True).encode()).hexdigest()

    def _source(self, ref):
        if (hit := self._entries.get(ref)) is not None and hit[0].current():
            self._entries.move_to_end(ref)
            return hit
        source = _resolve_entry(ref)
        resolved = source
        if isinstance(source, ResolvedAssetSource) and source.digest:
            # Resolved packages carry the verified digest of their full tree.
            # A local tree can still be edited during this build; the path stats
            # detect that without loading the asset or rehashing mesh files.
            stamps = ()
            if ref.startswith("local://"):
                stamps = tuple((p, snapshot(p)) for p in (source.path, *source.path.rglob("*")))
            identity = _Identity(source.digest, stamps)
        else:
            source = Asset.load(resolved)
            loose = self._asset_identity(source)
            path = resolved.path if isinstance(resolved, ResolvedAssetSource) else Path(resolved)
            if path.is_dir():
                path /= "manifest.json"
            stamps = tuple((p, snapshot(p)) for p in resource_files(path))
            identity = _Identity(loose.digest, (*loose.stamps, *stamps))
        self._entries[ref] = identity, source
        self._entries.move_to_end(ref)
        if len(self._entries) > 256:
            self._entries.popitem(last=False)
        return identity, source

    def _asset_identity(self, asset):
        if (identity := self._assets.get(asset)) is None or not identity.current():
            self._assets[asset] = identity = _asset_identity(asset)
        return identity

    def _truncate(self, result):
        columns = {name: np.asarray(getattr(result, name), dtype=np.float32) for name in _FIELDS}
        count = len(columns["width"])
        if any(x.shape != ((count, 3) if name in _FIELDS[:3] else (count,)) or not np.isfinite(x).all()
               for name, x in columns.items()):
            raise ValueError("Grasp provider returned invalid candidate shapes or non-finite values")
        if (np.any(columns["width"] <= 0) or
                np.any(np.linalg.norm(np.cross(columns["approach"], columns["opening"]), axis=-1) < 1e-8)):
            raise ValueError("Grasp candidates need positive width and independent approach/opening axes")
        if count > self.max_candidates:
            # Preserve opposing rolls with tied quality and the provider's
            # deterministic coverage order. Prefer high-quality custom proposals.
            inds = np.argsort(-columns["quality"], kind="stable")[:self.max_candidates]
            columns = {key: value[inds] for key, value in columns.items()}
        return columns

    def candidates(self, asset, scale=None, *, entry=None):
        """Return the immutable host candidate set for a built asset variant."""
        if isinstance(asset, Asset):
            source = asset
        else:
            from ...objects import ObjectEntry

            if not isinstance(asset, ObjectEntry):
                raise TypeError("Grasp candidates require an Asset or ObjectEntry")
            entry, source = asset, None
        if entry is not None and not entry.graspable:
            return self._empty()
        scale = float((1. if entry is None else entry.scale) if scale is None else scale)
        if not isfinite(scale) or scale <= 0:
            raise ValueError("Grasp scale must be finite and positive")
        if source is None:
            identity, source = self._source(entry.ref)
        else:
            identity = self._asset_identity(source)
        digest = self._key(identity.digest, scale, entry)
        if (hit := self._cache.get(digest)) is not None:
            self._cache.move_to_end(digest)
            return hit[0]

        def write(path):
            asset = source if isinstance(source, Asset) else Asset.load(source)
            result = (self.provider.candidates(asset, scale, self.gripper) if entry is None else
                      self.provider.candidates(asset, scale, self.gripper, entry=entry))
            if not identity.current():
                raise ValueError("Grasp source changed during candidate generation; retry the build")
            np.savez(path, **self._truncate(result))

        path = derived_file("grasps", digest, ".npz", write)
        with np.load(path, allow_pickle=False) as data:
            columns = tuple(data[name] for name in _FIELDS)
        for column in columns:
            column.flags.writeable = False
        result = GraspSet(*columns)
        # Empty sets must also have nonzero weight, or they could grow without bound.
        size = 1024 + sum(x.nbytes for x in columns)
        if size <= self.max_host_bytes:
            while self._host_bytes + size > self.max_host_bytes:
                _, (_, evicted) = self._cache.popitem(last=False)
                self._host_bytes -= evicted
            self._cache[digest] = result, size
            self._host_bytes += size
        return result

    @staticmethod
    def _empty():
        xyz, scalar = np.empty((0, 3), dtype=np.float32), np.empty(0, dtype=np.float32)
        xyz.flags.writeable = scalar.flags.writeable = False
        return GraspSet(xyz, xyz, xyz, scalar, scalar)

    def table(self, assets, scales=None, *, xp, device=None, entries=None):
        """Build and upload once, in the order of a scene's object/slot choices.

        Accepts ``Asset`` objects with optional corresponding ``ObjectEntry``
        metadata, or an ``ObjectSet``/sequence of entries whose local package
        refs are resolved here. Non-graspable entries need no asset I/O.
        """
        assets = tuple(assets)
        count = len(assets)
        if not count:
            raise ValueError("A grasp table needs at least one object choice")
        scales = (None,) * count if scales is None else tuple(scales)
        entries = (None,) * count if entries is None else tuple(entries)
        if len(scales) != count or len(entries) != count:
            raise ValueError("Expected one scale and one catalogue entry per asset")
        sets = [self.candidates(asset, scale, entry=entry) for asset, scale, entry in zip(assets, scales, entries)]
        counts = [len(s.width) for s in sets]
        values = np.zeros((count, max(1, *counts), 11), dtype=np.float32)
        values[..., 5] = 1.  # padded approach Z and opening Y (finite identity TCP)
        values[..., 7] = 1.
        for i, (size, s) in enumerate(zip(counts, sets)):
            values[i, :size] = np.concatenate((s.position, s.approach, s.opening, s.width[:, None],
                                               s.quality[:, None]), axis=-1)
        local = matrix_to_quaternion(_HOST, _axes(_HOST, values[..., 3:6], values[..., 6:9]))
        a, o = (_HOST.asarray(v, dtype=_HOST.float32) for v in
                (self.gripper.approach_axis, self.gripper.open_axis))
        axes = matrix_to_quaternion(_HOST, _axes(_HOST, a, o))
        to_eef = _HOST.concat((axes[:1], -axes[1:]))
        return GraspTable(xp.asarray(values, dtype=xp.float32, device=device),
                          xp.asarray(counts, dtype=xp.default_index_dtype, device=device),
                          xp.asarray(quaternion_product(local, to_eef, _HOST), dtype=xp.float32, device=device))
