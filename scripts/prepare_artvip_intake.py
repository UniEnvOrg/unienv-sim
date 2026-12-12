#!/usr/bin/env python3
"""Fetch the audited ArtVIP appliance/cabinet closures, excluding behavior scripts."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from time import sleep
from urllib.error import URLError
from urllib.parse import quote
from urllib.request import urlopen
import argparse

REVISION = 'd22f2095bc9db29fdd4b60f4a3c4f8177e1f5e9e'
UPSTREAM = f'https://huggingface.co/datasets/X-Humanoid/ArtVIP/resolve/{REVISION}'
ASSETS = {'cabinet_4': {'source': 'Articulated_objects/small_furniture/cabinet/cabinet_4/cabinet_4.usd',
               'files': {'cabinet_4.usd': '0dbcd9858e81da5cb1b7b55ef865535bcdf94aeae34917ff4e705374c3bc38ff',
                         'resource/material.usd': '2bd32ecf0e469a15b17c470eb3a9837386f410176737bdfcf5020d4aa1c94730',
                         'resource/v_0/link_default_0.usd': '0c806d5c8e859f3c014ea00d97dc42b30ccf301800038c8b466d6dc73c767c94'},
               'omit_script': 'cabinet_control.py',
               'drive_count': 4},
 'l_dishwasher_1': {'source': 'Articulated_objects/major_appliances/dishwasher/l_dishwasher_1/model_l_dishwasher_1.usd',
                    'files': {'model_l_dishwasher_1.usd': '40ecc2d3c37df1e83c1bb9406512e32bdf4be6b4a5116ccbb6531b1b860d04e4',
                              'resource/material.usd': 'd35d021391c3529f6479be885bda5cd967853b01c0fa4fe70ca5cf8104aaed5e',
                              'resource/v_0/link_default_0.usd': '769e49dfecb24004afdd5926dc39781109023cb201d305b36c1a2cb0780769fb',
                              'resource/img/1735d74bc2a9c15c57ab75648107f73c.png': 'ad69d4a7605ed19b6fb2b3d796bb75800140406c1b6fe822a7264b3ddc5dba95'},
                    'omit_script': 'dishwasher_control.py',
                    'drive_count': 2}}


def normalize(root, reviewed):
    """Remove only audited Isaac script hooks and non-portable demo drives."""
    from pxr import Sdf, Usd, UsdPhysics, UsdUtils

    stage = Usd.Stage.Open(str(root))
    if not stage or stage.GetCompositionErrors():
        raise ValueError('ArtVIP geometry failed to compose')
    scripts = []
    drives = 0
    for prim in stage.Traverse():
        for attr in prim.GetAttributes():
            if attr.GetName().startswith('omni:scripting:'):
                if attr.GetName() != 'omni:scripting:scripts':
                    raise ValueError('Unexpected ArtVIP scripting attribute')
                scripts.extend(value.path for value in attr.Get())
                prim.RemoveProperty(attr.GetName())
        if prim.IsA(UsdPhysics.Joint) and prim.HasAPI(UsdPhysics.DriveAPI, 'linear'):
            if UsdPhysics.DriveAPI(prim, 'linear').GetTypeAttr().Get() != 'acceleration':
                raise ValueError('Unexpected ArtVIP drive type')
            drives += 1
            prim.RemoveAPI(UsdPhysics.DriveAPI, 'linear')
            for attr in prim.GetAttributes():
                if attr.GetName().startswith('drive:linear:'):
                    prim.RemoveProperty(attr.GetName())
    if scripts != [f'./resource/{reviewed["omit_script"]}'] or drives != reviewed['drive_count']:
        raise ValueError('ArtVIP script/drive differs from the audited source')
    if not stage.GetRootLayer().Save():
        raise ValueError('Could not save the normalized ArtVIP root layer')
    layers, other, missing = UsdUtils.ComputeAllDependencies(Sdf.AssetPath(str(root)))
    paths = [Path(layer.realPath) for layer in layers] + [Path(path) for path in other]
    if missing or any(not path.is_relative_to(root.parent) for path in paths):
        raise ValueError('Unresolved or escaping ArtVIP dependency')
    if {path.relative_to(root.parent).as_posix() for path in paths} != set(reviewed['files']):
        raise ValueError('ArtVIP dependencies differ from the audited closure')


def prepare(out, fetch=urlopen):
    if out.exists() or out.is_symlink():
        raise FileExistsError('Intake output must not exist')
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as directory:
        first = True
        for name, reviewed in ASSETS.items():
            folder = Path(directory) / 'fixtures' / 'artvip' / name / 'source'
            original = Path(reviewed['source'])
            for relative, digest in reviewed['files'].items():
                if not first:
                    sleep(2.3)
                first = False
                url = f'{UPSTREAM}/{quote((original.parent / relative).as_posix())}'
                with fetch(url, timeout=60) as response:
                    data = response.read(64 << 20)
                if sha256(data).hexdigest() != digest:
                    raise ValueError(f'ArtVIP checksum mismatch: {name}/{relative}')
                path = folder / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            normalize(folder / original.name, reviewed)
            print(f'{name}: {len(reviewed["files"])} pinned source files', flush=True)
        if out.exists() or out.is_symlink():
            raise FileExistsError('Intake output must not exist')
        Path(directory).rename(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path, help='new intake directory')
    args = parser.parse_args()
    try:
        prepare(args.out)
    except URLError:
        parser.exit(1, 'ArtVIP HTTPS request failed\n')
    except (ImportError, OSError, ValueError) as exc:
        parser.exit(1, f'{exc}\n')


if __name__ == '__main__':
    main()
