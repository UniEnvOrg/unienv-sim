"""Build-scoped identities for verified packages and loose collision resources."""
from dataclasses import dataclass
from hashlib import sha256
from os.path import relpath
from pathlib import Path

from unienv_sim.assets._resources import resolve, resource_files
from unienv_sim.assets._stat_cache import snapshot
from unienv_sim.assets.ir import Mesh, file_hash
from unienv_sim.assets.manifest import _ASSET_SCHEME


@dataclass(frozen=True)
class _Identity:
    digest: str
    stamps: tuple

    def current(self):
        return all(snapshot(path) == stamp for path, stamp in self.stamps)


def _loose_ir(ir):
    """Hash canonical fields and all bytes read by collision mesh decoders."""
    files = {}

    def digest_file(path):
        path = Path(path).absolute()
        if path not in files:
            stamp = snapshot(path)
            files[path] = stamp, file_hash(path) if stamp is not None else None
        return files[path][1]

    # Keep the canonical seed's semantics, including independence from where
    # the asset was installed. Relative resource names are used inside closures.
    h = sha256(ir._content_hash(digest_file).encode())
    paths = sorted({g.geometry.path for link in ir.links for g in link.collisions if isinstance(g.geometry, Mesh)})
    for path in paths:
        source = resolve(ir, path)
        for relative, _ in sorted(resource_files(source).items()):
            h.update(repr((path, relpath(relative, source.parent), digest_file(relative))).encode())
    return _Identity(h.hexdigest(), tuple((p, stamp) for p, (stamp, _) in files.items()))


def _asset_identity(asset):
    """Combine package bytes with the canonical IR actually chosen at load."""
    manifest = asset.manifest
    if manifest is not None and manifest.resolved_digest and asset.composition is None:
        # Relative mesh names are interpreted against the chosen source's
        # directory. The patched IR records the selected geometry, including
        # overrides, without rereading any package files to hash it.
        source = relpath(asset._canonical_path, manifest.path.parent)
        structure = asset.ir._content_hash(lambda _: None)
        return _Identity(sha256(repr((manifest.resolved_digest, source, structure)).encode()).hexdigest(), ())
    return _loose_ir(asset.ir)


def _resolve_entry(ref):
    """Resolve first, before importing an asset; this branch owns the optional dependency."""
    if (match := _ASSET_SCHEME.match(ref)) and not Path(ref).exists():
        from unienv_sim.assets.asset import _resolve_ref

        return _resolve_ref(ref, match[1].lower(), None)
    return Path(ref)
