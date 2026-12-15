#!/usr/bin/env python3
"""Intake checksum-pinned MolmoSpaces Isaac THOR fixtures from Ai2.

Fetch only explicitly selected compressed tar members,
never the full shard or the Objaverse subset. No credentials are used.
"""
import argparse
from hashlib import sha256
import io
from pathlib import Path, PurePosixPath
import re
import tarfile
from tempfile import TemporaryDirectory
from time import sleep
from urllib.error import URLError
from urllib.request import Request, urlopen


REVISION = '5f802a46816ffc3520e59b5ef49fa8dafee8eeca'
SHARD = (f'https://huggingface.co/datasets/allenai/molmospaces/resolve/{REVISION}'
         '/isaac/objects/thor/20260128/shards/00000.tar')
SHARD_SIZE = 1_097_823_744
# Offsets/sizes from the corresponding pinned arrow_table.json; SHA-256
# covers exactly the original Zstandard-compressed THOR member bytes.
PILOT = {
    'Fridge_26': (744_343_040, 677_750, '0dfc2f72983712d7edca7186391e54ce2b1f5af2507d6662301e596b46fc5430'),
    'IKEACabinet_1': (797_102_592, 13_689_556, 'b88fd6929b4073131a035ba9f919327745fb237f0edb74883a8196bb90c54a09'),
    'Microwave_1': (822_195_712, 436_165, 'ead729068479f55cf83fe43b1591e19eecc3fe0aa915eab7ba700e07a0f8e413'),
    'Toaster_1': (1_035_077_632, 278_615, '9ba9612744180e00f5e510a1248e5847e229a4726507a9f7fc0fcd621e5b407e'),
}
APPLIANCES = {
    'Fridge_21': (729_644_032, 820_131, '63fd76e27e7992fcd7be7804e3c2a9cd6c58f62a0e66016ec03d75ad7e86a3bb'),
    'Microwave_2': (826_053_120, 240_484, 'e6a10a7236c93448bcf7e68c6704c8229c88e50245dbcedb48abb0fb737152ad'),
    'Toaster_2': (1_041_356_288, 327_859, '35608a35cc82e332d195801f05ef789782192ce02362e5270c99198a6146ba18'),
}
# Numbered doorway variants share one compressed member.
_DOORWAY = (665_200_128, 4_444_375, '690b6fae250e2b3b0514a6f8755be6743f17433bc3a79c51f64cda2b32cfa666')
DOORS = {'Doorway_4': _DOORWAY, 'Doorway_10': _DOORWAY}
ASSETS = PILOT | APPLIANCES | DOORS
_KITCHEN_MEMBERS = {
    'Cabinet_Straight_02': (617_164_288, 232_726, 'f399c07b5b8d357504d542024f581c3f3ca6f3b3fe7cbb3837dd5a90639f3e85'),
    'Countertop_I_2x2': (644_896_768, 1_120_506, '7a2315862de82735f90318a980ddefef1aa8276f89e76f7d447e3f5b695f8975'),
    'Sink_7': (993_829_888, 4_455_635, '65fd5fc77a270eedd01ce2df3a629dcd36f58e58c2741433208b629df6afd1ba'),
}
_BASE = ('Cabinet_Straight_02', 'Countertop_I_2x2')
KITCHEN = {
    'Cabinet_Base_60': _BASE,
    'Cabinet_Drawers_60': _BASE,
    'Cabinet_Corner_120': _BASE,
    'Cabinet_Sink_80': (*_BASE, 'Sink_7'),
    'Cabinet_Wall_60': ('Cabinet_Straight_02',),
}
_FURNITURE_MEMBERS = {
    'Dining_Table': (656_263_680, 6_526_827, '3b1b792067d5e33d7bfa93364fd7d235a284c1c4a1274031ede05399a5e71054'),
    'Chair': (618_195_456, 10_508_423, '05013b60d03702e9e06ad6f2f049bd6ac12f2ee433619526abb98e728c629862'),
    'Shelving_Unit': (981_583_872, 1_616_087, 'e81909f834fda9efa5aca4f2fea3359ef201bfc537c548302f7ad94727487146'),
    'TV_Stand_2': (1_031_235_584, 932_540, 'ac098569b3be655e453c524cac31191b330d5804dafc78ab92b5fafe82119e87'),
    'Bed': (30_027_776, 17_883_321, '98bae1bda96f2dc8f03ea2e2332c3c2999815b356234642e36cf0c91cf14ebe7'),
}
_FURNITURE_VARIANTS = {
    'Bed_17': _FURNITURE_MEMBERS['Bed'],
    'Bed_3': _FURNITURE_MEMBERS['Bed'],
    'Chair_203_1': _FURNITURE_MEMBERS['Chair'],
    'Chair_203_3': _FURNITURE_MEMBERS['Chair'],
    'Dining_Table_203_1': _FURNITURE_MEMBERS['Dining_Table'],
    'Dining_Table_204_1': _FURNITURE_MEMBERS['Dining_Table'],
    'Shelving_Unit_319_1': _FURNITURE_MEMBERS['Shelving_Unit'],
    'TV_Stand_223_1': _FURNITURE_MEMBERS['TV_Stand_2'],
}
FURNITURE = {
    'Dining_Table_203_1': ('Dining_Table_203_1',),
    'Chair_203_1': ('Chair_203_1',),
    'Dining_Table_204_1': ('Dining_Table_204_1',),
    'Chair_203_3': ('Chair_203_3',),
    'TV_Stand_223_1': ('TV_Stand_223_1',),
    'Shelving_Unit_319_1': ('Shelving_Unit_319_1',),
    'Bed_3': ('Bed_3',),
    'Bed_17': ('Bed_17',),
    'Nightstand_46': ('Bed_3', 'Cabinet_Straight_02'),
    'Dresser_96': ('Bed_17', 'Cabinet_Straight_02'),
}
_LAYER_DOC = re.compile(rb'^    doc = """[^\n]*\n"""\n', re.MULTILINE)


def fetch_member(offset, size, digest):
    end = offset + size - 1
    # Distinct range URLs prevent an intermediate response cache from serving
    # a different slice of the same URL. Do not log redirected signed URLs.
    request = Request(f'{SHARD}?download=true&part={offset}', headers={'Range': f'bytes={offset}-{end}'})
    with urlopen(request, timeout=90) as stream:
        expected = f'bytes {offset}-{end}/{SHARD_SIZE}'
        if stream.status != 206 or stream.headers.get('Content-Range') != expected:
            raise ValueError('THOR shard did not return the exact pinned member range')
        data = stream.read(size + 1)
    # Only bulk pin discovery at the immutable revision supplies None.
    if len(data) != size or (digest is not None and sha256(data).hexdigest() != digest):
        raise ValueError('THOR member does not match the pinned size and SHA-256')
    return data


def read_mesh_variant(member, name):
    """Extract only the selected source layer and its texture directory."""
    import zstandard

    variant = f'{name}_mesh'
    payload = {}
    with zstandard.ZstdDecompressor().stream_reader(io.BytesIO(member)) as reader:
        with tarfile.open(fileobj=reader, mode='r|') as archive:
            for entry in archive:
                path = PurePosixPath(entry.name)
                if not path.parts or path.parts[0] != variant or entry.isdir():
                    continue
                relative = path.relative_to(variant)
                if ('..' in relative.parts or '\\' in entry.name or not entry.isfile() or
                        relative in payload or not (relative.as_posix() == f'{variant}.usda' or
                        len(relative.parts) >= 2 and relative.parts[0] == 'Textures' and relative.suffix == '.png')):
                    raise ValueError(f'Unexpected member in the THOR mesh variant {variant}')
                payload[relative] = archive.extractfile(entry).read()
    root = PurePosixPath(f'{variant}.usda')
    if root not in payload:
        raise ValueError(f'Missing source layer for {variant}')
    data, count = _LAYER_DOC.subn(b'', payload[root])
    if count != 1:
        raise ValueError(f'Expected one converter documentation field for {variant}')
    payload[root] = data
    return payload


_BOARD_MESHES = ('skruvby_sideboard_cabinet', 'skruvby_sideboard_door_1',
                 'skruvby_sideboard_door_2', 'skruvby_sideboard_drawer_mesh')


def author_board_normals(source, output):
    """Replace only cabinet panel shading normals in a separate USD layer."""
    import numpy as np
    from pxr import Sdf, Usd, UsdGeom, Vt

    layer = Sdf.Layer.CreateAnonymous('board_normals.usda')
    stage = Usd.Stage.Open(Sdf.Layer.FindOrOpen(str(source)), layer)
    matches = {p.GetName(): p for p in stage.Traverse() if p.GetName() in _BOARD_MESHES and p.IsA(UsdGeom.Mesh)}
    if matches.keys() != set(_BOARD_MESHES):
        raise ValueError('Missing reviewed SKRUVBY panel meshes')
    stage.SetEditTarget(layer)
    for name in _BOARD_MESHES:
        prim = matches[name]
        mesh = UsdGeom.Mesh(prim)
        if set(mesh.GetFaceVertexCountsAttr().Get()) != {3} or mesh.GetOrientationAttr().Get() != 'rightHanded':
            raise ValueError(f'{name}: expected right-handed triangulated geometry')
        corners = np.asarray(mesh.GetPointsAttr().Get(), dtype=np.float64)[np.asarray(mesh.GetFaceVertexIndicesAttr().Get())]
        a, b, c = corners.reshape(-1, 3, 3).transpose(1, 0, 2)
        normals = np.cross(b - a, c - a)
        norm = np.linalg.norm(normals, axis=1)
        # A zero-area face has no visible surface. Give it a finite unit normal.
        valid = norm > 1e-15
        normals[valid] /= norm[valid, None]
        normals[~valid] = (0., 0., 1.)
        primvar = UsdGeom.PrimvarsAPI(prim).GetPrimvar('normals')
        if not primvar or not primvar.IsIndexed():
            raise ValueError(f'{name}: expected the source indexed normals')
        primvar.GetAttr().Block()
        primvar.GetIndicesAttr().Block()
        mesh.GetNormalsAttr().Set(Vt.Vec3fArray.FromNumpy(normals.astype(np.float32)))
        mesh.SetNormalsInterpolation('uniform')
    layer.documentation = 'UniEnv: hard board face normals for SKRUVBY panels; original points, faces and UVs unchanged.'
    if not layer.Export(str(output)):
        raise ValueError('Could not write the board normals layer')


def prepare(out, names):
    if out.exists() or out.is_symlink():
        raise FileExistsError('Intake output must not exist')
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as scratch:
        members = {}
        pins = ASSETS | _KITCHEN_MEMBERS | _FURNITURE_VARIANTS
        recipes = KITCHEN | FURNITURE
        for name in names:
            files = {}
            for source in recipes.get(name, (name,)):
                pin = pins[source]
                if pin not in members:
                    if members:
                        sleep(2.)
                    members[pin] = fetch_member(*pin)
                for path, data in read_mesh_variant(members[pin], source).items():
                    if path in files and files[path] != data:
                        raise ValueError(f'Conflicting intake path for {name}: {path}')
                    files[path] = data
            target = Path(scratch) / 'fixtures' / 'molmospaces' / name.lower() / 'source'
            for relative, data in files.items():
                path = target / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            if name == 'IKEACabinet_1':
                author_board_normals(target / f'{name}_mesh.usda', target.parent / 'board_normals.usda')
            print(f'{name}: {len(files)} pinned source files', flush=True)
        if out.exists() or out.is_symlink():
            raise FileExistsError('Intake output must not exist')
        Path(scratch).rename(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path, help='new intake directory')
    parser.add_argument('--asset', action='append', choices=ASSETS | KITCHEN | FURNITURE, help='repeatable; defaults to all four pilot assets')
    args = parser.parse_args()
    try:
        prepare(args.out, sorted(set(args.asset or PILOT)))
    except URLError:
        parser.exit(1, 'MolmoSpaces THOR HTTPS request failed\n')
    except (ImportError, OSError, ValueError, tarfile.TarError) as exc:
        parser.exit(1, f'{exc}\n')


if __name__ == '__main__':
    main()
