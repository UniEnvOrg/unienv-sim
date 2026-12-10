"""Prepare the small NC ReplicaCAD URDF derivatives from the pinned official dataset."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from xml.etree import ElementTree as ET

from unienv_sim_assets.spec import read_lock, read_spec

LIBRARY = Path(__file__).resolve().parents[1] / 'library'
SOURCE = 'https://huggingface.co/datasets/ai-habitat/ReplicaCAD_dataset'
REV = '3e8c7fe5759f64bfcbc3882f9cdf6de97f82a06d'


def portable_urdf(raw):
    # The legacy loader interpreted these embedded GLBs in the URDF link axes.
    # The portable mesh reader rotates glTF +Y to +Z. Compensate at the visual
    # origin, not at the joint or whole body (the collision boxes are URDF-native).
    def vector(match):
        return match[1] + b'="' + re.sub(rb'\s*,\s*', b' ', match[2]).strip() + b'"'

    normalized = re.sub(rb'([A-Za-z_:][\w:.-]*)="([\s\d.,eE+-]*,[\s\d.,eE+-]*)"', vector, raw)
    parse = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True))
    robot = ET.fromstring(normalized, parser=parse)
    meshes = robot.findall('.//mesh')
    visuals = robot.findall('./link/visual')
    if not meshes or any(visual.find('geometry/mesh') is None for visual in visuals) or len(meshes) != len(visuals):
        raise ValueError('Expected only GLB visuals and primitive collision shapes in the pinned URDF')
    for visual in visuals:
        mesh, origin = visual.find('geometry/mesh'), visual.find('origin')
        scale = mesh.get('scale', '1 1 1').split()
        if (not mesh.attrib['filename'].endswith('.glb') or origin is None or len(scale) != 3
                or len(set(map(float, scale))) != 1 or tuple(map(float, origin.get('rpy', '0 0 0').split())) != (0., 0., 0.)):
            raise ValueError('Expected a uniformly scaled GLB with no rotation in the pinned URDF')
        origin.set('rpy', '-1.5707963267948966 0 0')
    ET.indent(robot)
    return ET.tostring(robot, encoding='utf-8', xml_declaration=True) + b'\n'


def prepare(out: Path, source_tree: Path | None = None):
    """Read the pinned original or a byte-checked local mirror; never write to a Hub."""
    base = out.resolve()
    if base.exists():
        raise ValueError(f'Use a new intake directory: {base}')
    base.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix='.replicacad-intake-', dir=base.parent) as temp:
        work = Path(temp) / 'intake'
        for author in sorted((LIBRARY / 'fixtures/replicacad').glob('*/package.toml')):
            spec = read_spec(author)
            lock = read_lock(author.with_name('package.lock.json'))
            source = spec.attribution['upstream_description']
            if source_tree is None:
                with urlopen(f'{SOURCE}/resolve/{REV}/{source}', timeout=30) as stream:
                    data = stream.read(64 * 1024 + 1)
            else:
                data = (source_tree / source).read_bytes()
            if sha256(data).hexdigest() != spec.attribution['upstream_description_sha256']:
                raise ValueError(f'Original source differs from the pin: {source}')
            for name, value in spec.files.items():
                scheme, relative = value.split(':', 1)
                if scheme != 'intake':
                    continue
                payload = portable_urdf(data)
                if sha256(payload).hexdigest() != lock.files[name]:
                    raise ValueError(f'Generated URDF differs from the package lock: {spec.id}/{name}')
                dest = work / relative
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(payload)
        work.rename(base)


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path, help='new local intake root')
    parser.add_argument('--source-tree', type=Path, help='optional local checkout of the official dataset')
    args = parser.parse_args()
    prepare(args.out, args.source_tree)
