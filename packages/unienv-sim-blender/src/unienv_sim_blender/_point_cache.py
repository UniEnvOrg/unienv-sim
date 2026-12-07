"""Native Blender PC2 point caches with a recoverable, packed copy in the blend."""

import base64
import hashlib
from pathlib import Path
from struct import pack
import zlib

import numpy as np

_PREFIX = 'UniEnv PC2/'


class PointCache:
    def __init__(self, path, count, frames):
        self.path = path
        self.count = count
        self.stream = path.open('wb')
        self.stream.write(pack('<12siiffi', b'POINTCACHE2\0', 1, count, 1., 1., frames))

    def append(self, vertices):
        xyz = np.ascontiguousarray(vertices, dtype='<f4')
        if xyz.shape != (self.count, 3) or not np.isfinite(xyz).all():
            raise ValueError('PC2 requires a fixed number of finite XYZ positions')
        self.stream.write(memoryview(xyz).cast('B'))

    def close(self):
        self.stream.close()

    def finish(self, bpy, obj, relative_path):
        self.close()
        modifier = obj.modifiers.new('UniEnv point cache', 'MESH_CACHE')
        obj.modifiers.move(len(obj.modifiers) - 1, 0)
        modifier.cache_format = 'PC2'
        modifier.interpolation = 'NONE'
        modifier.frame_start = 1.
        modifier.filepath = '//' + relative_path
        payload = self.path.read_bytes()
        text = bpy.data.texts.new(_PREFIX + self.path.stem)
        text.use_fake_user = True
        text.write(relative_path + '\n' + hashlib.sha256(payload).hexdigest() + '\n' +
                   base64.b64encode(zlib.compress(payload, level=1)).decode('ascii'))
        return text


def restore_point_caches(path):
    """After opening the export in Blender, restore missing relative PC2 files.

    This is explicit, does not run on file-open, and never replaces an existing
    (possibly edited) cache. ``path`` is the opened .blend's path.
    """
    import bpy

    root = Path(path).resolve().parent
    written = []
    for text in bpy.data.texts:
        if not text.name.startswith(_PREFIX):
            continue
        relative, digest, encoded = text.as_string().split('\n', 2)
        name = Path(relative)
        if name.is_absolute() or len(name.parts) != 2 or '..' in name.parts or name.suffix != '.pc2':
            raise ValueError(f'Invalid embedded point-cache path {relative!r}')
        target = root / name
        if not target.resolve().is_relative_to(root):
            raise ValueError(f'Point cache must stay underneath the export directory: {relative!r}')
        if not target.exists():
            data = zlib.decompress(base64.b64decode(encoded, validate=True))
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError(f'Embedded point cache checksum mismatch: {relative!r}')
            target.parent.mkdir(exist_ok=True)
            with target.open('xb') as f:
                f.write(data)
            written.append(target)
    return tuple(written)
