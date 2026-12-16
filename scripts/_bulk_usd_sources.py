"""Pinned, local-only USD closures for the bulk intake adapters."""
from dataclasses import dataclass, field
import gzip
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
from urllib.parse import quote, unquote, urlsplit
from urllib.request import urlopen

import prepare_artvip_intake as art
import prepare_molmospaces_thor_intake as thor

THOR = thor.SHARD.split('/shards/')[0]
ART_LIST = f'https://huggingface.co/api/datasets/X-Humanoid/ArtVIP/revision/{art.REVISION}?blobs=true'
USD = {'.usd', '.usda', '.usdc'}


def download(url):
    with urlopen(url, timeout=90) as stream:
        return stream.read()


def thor_index(arrow, combined):
    ranges = {row['path']: row for row in arrow}
    found = {}
    for member, files in combined.items():
        for folder, contents in files.items():
            if folder.endswith('_mesh') and folder + '.usda' in contents:
                name = folder[:-5]
                if name.lower() in found or ranges[member]['shard_id'] != 0:
                    raise ValueError(f'Ambiguous THOR member: {name}')
                found[name.lower()] = name, ranges[member]
    return found


def art_index(listing):
    """Flatten the immediate parent, including nested stationery and door families."""
    found = {}
    for entry in listing:
        path = PurePosixPath(entry['rfilename'])
        if '..' in path.parts or '\\' in str(path):
            raise ValueError('Invalid listing path')
        if (len(path.parts) < 4 or path.parts[0] != 'Articulated_objects' or
                'resource' in path.parts or path.suffix.lower() not in USD):
            continue
        family, name = (s.lower().replace(' ', '_') for s in path.parts[-3:-1])
        key = name if len(path.parts) == 4 or name.startswith(family) else family + '_' + name
        found.setdefault(key, []).append((family, path))
    return found


@dataclass
class Pins:
    path: Path
    revision: str
    entries: dict = field(default_factory=dict)

    def __post_init__(self):
        self.load(self.path)

    def load(self, path):
        if path.is_file():
            data = json.loads(path.read_text())
            if data['revision'] != self.revision:
                raise ValueError('Pin revision mismatch')
            for key, pin in data['files'].items():
                if self.entries.setdefault(key, pin) != pin:
                    raise ValueError(f'Conflicting pins for {key}')

    def check(self, key, data):
        pin = dict(size=len(data), sha256=sha256(data).hexdigest())
        if self.entries.setdefault(key, pin) != pin:
            raise ValueError(f'Pin mismatch: {key}')
        return pin['sha256']

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix('.json.tmp')
        tmp.write_text(json.dumps(dict(revision=self.revision, files=self.entries), sort_keys=True, indent=2) + '\n')
        tmp.replace(self.path)


@dataclass
class Source:
    root: Path
    url: str
    original_sha256: str
    modified: list = field(default_factory=list)
    scripts: list = field(default_factory=list)
    modified_sha256: list = field(default_factory=list)
    mdl_paths: list = field(default_factory=list)
    mdl_assets: dict = field(default_factory=dict)


def scrub(path, *, mdl_assets=None, full_paths=False):
    """Remove script and MDL source references before resolving any layer dependencies."""
    from pxr import Sdf
    layer = Sdf.Layer.FindOrOpen(str(path))
    paths, scripts, mdl = [], [], []

    def inspect(key):
        if key.IsPropertyPath() and (key.name.startswith('omni:scripting:') or key.name == 'info:mdl:sourceAsset'):
            paths.append(key)

    layer.Traverse('/', inspect)
    for key in paths:
        prop = layer.GetObjectAtPath(key)
        if key.name == 'info:mdl:sourceAsset':
            if not isinstance(prop.default, Sdf.AssetPath) or layer.ListTimeSamplesForPath(key):
                raise ValueError('Unexpected MDL source property')
            mdl.append(prop.default.path)
            if mdl_assets is not None:
                mdl_assets[str(prop.owner.path)] = prop.default.path if full_paths else PurePosixPath(prop.default.path).name
            prop.owner.RemoveProperty(prop)
            continue
        if key.name != 'omni:scripting:scripts' or not isinstance(prop, Sdf.AttributeSpec):
            raise ValueError('Unexpected scripting property')
        if layer.ListTimeSamplesForPath(key):
            raise ValueError('Unexpected animated scripting property')
        scripts.extend(item.path for item in prop.default or [])
        prop.owner.RemoveProperty(prop)
    if paths:
        layer.Save()
    return bool(paths), scripts, mdl


def local_path(folder, parent, ref):
    value = unquote(ref)
    uri = urlsplit(value)
    dest = (parent / value).resolve()
    if (uri.scheme or uri.netloc or uri.query or uri.fragment or value.startswith(('/', '~')) or
            '\\' in value or not dest.is_relative_to(folder) or dest.suffix.lower() == '.py'):
        raise ValueError(f'Forbidden dependency: {ref!r}')
    return dest


def closure(root, fetch=None, *, expand=None):
    """Check arcs one layer at a time *before* allowing USD to resolve anything.

    Only fetch dependencies under the selected directory. USD's composed closure
    is authoritative; also account for MDL companion modules like the G3 gate.
    """
    from pxr import Sdf, Usd, UsdShade, UsdUtils
    from unienv_sim_assets.publish.checks import _mdl_modules
    folder = root.parent.resolve()
    pending, seen = [root.resolve()], set()
    while pending:
        path = pending.pop()
        if path in seen:
            continue
        seen.add(path)
        if not path.is_file() and fetch:
            fetch(path)
        if not path.is_file():
            raise ValueError(f'Unresolved dependency: {path.name}')
        if path.suffix.lower() in USD:
            refs = {ref for group in UsdUtils.ExtractExternalReferences(str(path)) for ref in group}
        elif path.suffix.lower() == '.mdl':
            refs = set(_mdl_modules(path))
        else:
            continue
        for ref in sorted(refs):
            dest = local_path(folder, path.parent, ref)
            if expand and '<UDIM>' in dest.name:
                pending.extend(expand(dest))
            else:
                pending.append(dest)
    layers, files, missing = UsdUtils.ComputeAllDependencies(Sdf.AssetPath(str(root)))
    resolved = {Path(p).resolve() for p in [*files, *(layer.realPath for layer in layers)]}
    if missing or not resolved <= seen:
        raise ValueError('Unresolved or escaping composed USD dependencies')
    if any(p.suffix.lower() == '.mdl' for p in seen):
        stage = Usd.Stage.Open(str(root))
        if not any(p.IsA(UsdShade.Shader) and UsdShade.Shader(p).GetIdAttr().Get() == 'UsdPreviewSurface'
                   for p in stage.Traverse()):
            raise ValueError('mdl-only')


class Thor:
    revision = thor.REVISION

    def __init__(self):
        arrow = json.loads(download(THOR + '/arrow_table.json'))
        combined = json.loads(gzip.decompress(download(THOR + '/mjthor_resources_combined_meta.json.gz')))
        self.index = thor_index(arrow, combined)
        self.cache = {}

    def fetch(self, name, folder, pins):
        native, row = self.index[name]
        key = row['path']
        if key not in self.cache:
            digest = pins.entries[key]['sha256'] if key in pins.entries else None
            self.cache[key] = thor.fetch_member(row['offset'], row['size'], digest)
        member = self.cache[key]
        digest = pins.check(key, member)
        for relative, data in thor.read_mesh_variant(member, native).items():
            dest = folder / relative
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
        root = folder / f'{native}_mesh.usda'
        closure(root)
        return Source(root, THOR.replace('/resolve/', '/tree/'), digest, ['source/' + root.name])


class ArtVIP:
    revision = art.REVISION

    def __init__(self):
        listing = json.loads(download(ART_LIST))['siblings']
        self.index = art_index(listing)
        self.files = {item['rfilename']: item for item in listing}

    def entry(self, name):
        entries = self.index[name]
        if len(entries) != 1:
            raise ValueError('Ambiguous ArtVIP root')
        return entries[0]

    def fetch(self, name, folder, pins):
        _, root = self.entry(name)
        folder = folder.resolve()
        source = Source(folder / root.name, art.UPSTREAM.replace('/resolve/', '/tree/') + '/' + quote(str(root.parent)), '')

        def fetch_one(path):
            key = str(root.parent / path.relative_to(folder))
            if path.suffix.lower() == '.mdl':
                raise ValueError('mdl-only: unresolved MDL dependency')
            if key not in self.files or path.suffix.lower() == '.py':
                raise ValueError(f'Unlisted or forbidden dependency: {key}')
            data = download(art.UPSTREAM + '/' + quote(key))
            if len(data) != self.files[key].get('size', len(data)):
                raise ValueError(f'Size mismatch: {key}')
            digest = pins.check(key, data)
            if path == source.root:
                source.original_sha256 = digest
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            if path.suffix.lower() in USD:
                assets = {}
                modified, scripts, mdl = scrub(path, mdl_assets=assets)
                if assets:
                    source.mdl_assets[path.relative_to(folder).as_posix()] = assets
                if modified:
                    source.modified.append('source/' + path.relative_to(folder).as_posix())
                    source.scripts.extend(scripts)
                    source.mdl_paths.extend(mdl)
                    source.modified_sha256.append(digest)

        closure(source.root, fetch_one)
        return source
