"""Streaming zip-v1: independently compress entries, then measure zip32 runs."""
from contextlib import ExitStack
from pathlib import Path
import shutil
import stat
from struct import pack
from tempfile import TemporaryFile
import zlib
from zipfile import ZIP_DEFLATED, ZIP_STORED

from ..store import _hashed

LIMIT = 2**31
TOOLCHAIN = {"format": "zip-v1", "packer": 1, "zlib": zlib.ZLIB_VERSION,
             "zlib_runtime": zlib.ZLIB_RUNTIME_VERSION}
_STORED = frozenset("png jpg jpeg webp ktx ktx2 basis exr npz zip gz zst".split())


def record(path):
    with path.open("rb") as stream:
        digest, size = _hashed(stream)
    return {"sha256": digest, "size": size}


def partition(entries, limit=LIMIT):
    """Yield whether an entry starts a new volume, including central directory cost."""
    size, count = 22, 0  # EOCD
    for name, compressed, raw in entries:
        length = len(name.encode("utf-8"))
        cost = 30 + 46 + 2 * length + compressed
        if length > 65535 or raw >= 2**32 - 1 or 22 + cost > limit:
            raise ValueError(f"{name!r} cannot fit in a zip-v1 volume")
        first = size + cost > limit or count == 65535
        if first:
            size, count = 22, 0
        size += cost
        count += 1
        yield first


def pack_tree(root: Path, files, out: Path, *, limit=LIMIT):
    """Pack files in UTF-8 path order; at most one compressed member is spooled."""
    def members():
        nonlocal entry
        for name in sorted(files, key=lambda path: path.encode("utf-8")):
            method = ZIP_STORED if Path(name).suffix.lower()[1:] in _STORED else ZIP_DEFLATED
            compressor = zlib.compressobj(9, zlib.DEFLATED, -15) if method == ZIP_DEFLATED else None
            with (root / name).open("rb") as source, TemporaryFile(dir=out) as data:
                raw, crc = 0, 0
                for block in iter(lambda: source.read(1024**2), b""):
                    raw += len(block)
                    crc = zlib.crc32(block, crc)
                    data.write(compressor.compress(block) if compressor else block)
                if compressor:
                    data.write(compressor.flush())
                size = data.tell()
                data.seek(0)
                entry = (name.encode("utf-8"), method, crc, size, raw, data)
                yield name, size, raw

    def finish(stream, headers):
        offset = stream.tell()
        for header in headers:
            stream.write(header)
        stream.write(pack("<I4H2IH", 0x06054b50, 0, 0, len(headers), len(headers),
                          stream.tell() - offset, offset, 0))

    entry, archives, headers = None, [], []
    with ExitStack() as current, ExitStack() as sources:
        stream = None
        iterator = members()
        sources.callback(iterator.close)
        for first in partition(iterator, limit):
            if first or stream is None:
                if stream is not None:
                    finish(stream, headers)
                    current.close()
                path = out / f"package.{len(archives) + 1}.zip"
                archives.append(path)
                stream = current.enter_context(path.open("xb"))
                headers = []
            name, method, crc, size, raw, data = entry
            flags = 0 if name.isascii() else 0x800
            needed = 10 if method == ZIP_STORED else 20
            fields = (needed, flags, method, 0, 33, crc, size, raw, len(name), 0)
            headers.append(pack("<I6H3I5H2I", 0x02014b50, 0x314, *fields,
                                0, 0, 0, (stat.S_IFREG | 0o644) << 16, stream.tell()) + name)
            stream.write(pack("<I5H3I2H", 0x04034b50, *fields) + name)
            shutil.copyfileobj(data, stream, 1024**2)
        if stream is None:
            raise ValueError("An archive cannot be empty")
        finish(stream, headers)
    if len(archives) == 1:
        path = out / "package.zip"
        archives[0].rename(path)
        archives = [path]
    return [{"name": path.name, **record(path)} for path in archives]
