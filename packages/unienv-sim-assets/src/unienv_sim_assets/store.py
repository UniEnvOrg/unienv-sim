"""Verified, disposable package storage. No downloader writes into a published version."""
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import stat
import warnings
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZIP_DEFLATED, ZIP_STORED, ZipFile
from zlib import error as ZlibError

from unienv_sim.assets.cache_store import cache_home, entry_lock, lock, mark_used, start_expiry

from .errors import IntegrityError
from .external import external_files, open_external, parse_externals
from .spec import PackageLock, _exact_ref, _mapping, _path, _sha, package_digest

SIDECAR = ".sidecar.json"
STAMP = ".complete"
_RESERVED = {SIDECAR, STAMP, ".last-use"}
_WINDOWS_NAMES = {"CON", "PRN", "AUX", "NUL", *(f"{prefix}{i}" for prefix in ("COM", "LPT") for i in range(1, 10))}


def repo_store(repo):
    return cache_home() / "packages" / repo


def parse_json(payload):
    def pairs(items):
        result = dict(items)
        if len(result) != len(items):
            raise ValueError("duplicate JSON object key")
        return result

    return json.loads(payload, object_pairs_hook=pairs)


def read_json(path):
    return parse_json(Path(path).read_text(encoding="utf-8"))


def _size(value):
    if type(value) is not int or value < 0:
        raise ValueError("Expected a nonnegative byte size")
    return value


def _file_path(path):
    _path(path, "package path")
    # Reject spellings Windows can normalize into different files (including
    # device names), and reserve our root-level bookkeeping files.
    parts = path.split("/")
    if parts[0].casefold() in _RESERVED or any(
            any(ord(c) < 32 or c in '<>"|?*' for c in part) or part.endswith((".", " "))
            or part.split(".")[0].upper() in _WINDOWS_NAMES
            for part in parts):
        raise ValueError(f"Unsafe package path {path!r}")
    return path


def _check_paths(files):
    names = set()
    dirs = {}
    for path in files:
        _file_path(path)
        folded = path.casefold()
        if folded in names:
            raise ValueError(f"Duplicate package path {path!r}")
        names.add(folded)
        for parent in list(PurePosixPath(path).parents)[:-1]:
            name = parent.as_posix()
            if dirs.setdefault(name.casefold(), name) != name:
                raise ValueError(f"Conflicting package directory {name!r}")
    if names.intersection(dirs):
        raise ValueError("A package path is both a file and a directory")


@dataclass(frozen=True)
class File:
    sha256: str
    size: int

    @classmethod
    def read(cls, row):
        row = _mapping(row, "file record")
        return cls(_sha(row.get("sha256"), "file SHA-256"), _size(row.get("size")))


@dataclass(frozen=True)
class Inventory:
    files: dict[str, File]
    archives: dict[str, File]
    external: dict
    parts: dict[str, str]
    hashes: dict[str, str]

    @classmethod
    def read(cls, sidecar):
        files = {path: File.read(row) for path, row in _mapping(sidecar.get("files"), "files").items()}
        archives = {}
        for row in sidecar["archives"]:
            archive = File.read(row)
            name = _file_path(row.get("name"))
            if "/" in name or not name.endswith(".zip") or name.casefold() in {n.casefold() for n in archives}:
                raise ValueError(f"Invalid or duplicate archive {name!r}")
            if archive.size > 2**31:
                raise ValueError(f"Archive {name!r} exceeds 2 GiB")
            archives[name] = archive
        if not archives or not {"manifest.json", "package.json"} <= files.keys():
            raise ValueError("Expected archives containing manifest.json and package.json")
        external = parse_externals(sidecar.get("external", []))
        parts = {name: _exact_ref(value, f"parts.{name}", published_part=True)
                 for name, value in _mapping(sidecar.get("parts", {}), "parts").items()}
        locked = PackageLock({path: f.sha256 for path, f in files.items()},
                             {name: pair[1] for name, pair in external.items()}, parts, sidecar["digest"])
        hashes = locked.all_files(spec for spec, _ in external.values())
        _check_paths(hashes)
        alias = sidecar.get("manifest", {}).get("alias")
        if alias is not None and (sidecar.get("kind") not in {"object", "fixture"} or external
                                  or _mapping(alias, "alias").get("of") != parts.get("alias")):
            raise ValueError("Invalid alias sidecar or target pin")
        if package_digest(hashes, alias_parts=parts if alias is not None else None) != locked.digest:
            raise ValueError("Sidecar file inventory does not match its content digest")
        for spec, item in external.values():
            list(external_files(spec, item))  # validate globs before downloading
        return cls(files, archives, external, parts, hashes)


def _regular(path):
    info = path.lstat()
    return stat.S_ISREG(info.st_mode) and info.st_nlink == 1


def _hashed(stream, output=None, *, limit=None):
    digest = sha256()
    size = 0
    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
        size += len(chunk)
        if limit is not None and size > limit:
            raise IntegrityError("File exceeds its declared size")
        digest.update(chunk)
        if output is not None:
            output.write(chunk)
    return digest.hexdigest(), size


def _copy(stream, destination, digest, *, size=None):
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("xb") as output:
        actual, count = _hashed(stream, output, limit=size)
    if actual != digest or (size is not None and count != size):
        raise IntegrityError(f"SHA-256 or size mismatch for {destination.name!r}")


def _extract(path, target, inventory, seen):
    with ZipFile(path) as archive:
        for info in archive.infolist():
            name = _file_path(info.orig_filename)
            mode = stat.S_IFMT(info.external_attr >> 16)
            if (mode not in (0, stat.S_IFREG) or info.external_attr & 0x10 or info.is_dir()
                    or info.extra or info.compress_type not in (ZIP_STORED, ZIP_DEFLATED)):
                raise IntegrityError(f"Not a regular zip-v1 file: {name!r}")
            if name in seen or name not in inventory:
                raise IntegrityError(f"Duplicate or unlisted archive entry: {name!r}")
            expected = inventory[name]
            if info.file_size != expected.size:
                raise IntegrityError(f"Wrong uncompressed size for {name!r}")
            with archive.open(info) as stream:
                _copy(stream, target / name, expected.sha256, size=expected.size)
            seen.add(name)


def read_stamp(path):
    if path.is_symlink() or not _regular(path / STAMP):
        raise IntegrityError(f"Linked or non-regular cache entry: {path}")
    return _mapping(read_json(path / STAMP), "completion stamp")


def _file_stats(root, *, include_reserved=False):
    files = {}
    for path in root.rglob("*"):
        name = path.relative_to(root).as_posix()
        info = path.lstat()
        if stat.S_ISDIR(info.st_mode) and name not in _RESERVED:
            continue
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or not os.access(path, os.R_OK):
            raise IntegrityError(f"Non-regular, linked or unreadable cached file: {name!r}")
        if include_reserved or name not in _RESERVED:
            files[name] = [info.st_size, info.st_mtime_ns]
    return files


def _verify(root, expected):
    for name, digest in expected.items():
        path = root / name
        if path.is_symlink() or any((root / p).is_symlink() for p in PurePosixPath(name).parents):
            raise IntegrityError(f"Linked package file: {name!r}")
        if not path.is_file():
            raise IntegrityError(f"Missing package file: {name!r}")
        with path.open("rb") as stream:
            actual, _ = _hashed(stream)
        if actual != digest:
            raise IntegrityError(f"SHA-256 mismatch for {name!r}")



def _replacement(path):
    return path.with_name(f".{path.name}.repair")


def _backup(path):
    return path.with_name(f".{path.name}.previous")


def installed_names(parent):
    """The stable release lock name is present even during the publication swap."""
    if not parent.is_dir():
        return set()
    return {p.name[1:-5] if p.name.startswith(".") and p.name.endswith(".lock") else p.name
            for p in parent.iterdir()}


def _recover(path):
    # Hold the release lock across recovery and inspection. Recovery files are
    # outside extraction scratch and ignored by expiry; only this lock owns them.
    replacement, backup = _replacement(path), _backup(path)
    if replacement.exists():
        read_stamp(replacement)
        if path.exists() or path.is_symlink():
            path.rename(backup)
        replacement.rename(path)
    elif not (path.exists() or path.is_symlink()) and backup.exists():
        backup.rename(path)
    if backup.exists():
        shutil.rmtree(backup)


def _cached_metadata(path):
    if not (path / STAMP).is_file():
        return None
    stamp = read_stamp(path)
    if not _regular(path / SIDECAR):
        raise IntegrityError(f"Linked or non-regular sidecar: {path}")
    return stamp, _mapping(read_json(path / SIDECAR), "stored metadata")


def cached_metadata(path):
    if not path.parent.is_dir():
        return None
    with lock(entry_lock(path)):
        _recover(path)
        return _cached_metadata(path)


def record_yank(path, yanked):
    with lock(entry_lock(path)):
        _recover(path)
        metadata = _cached_metadata(path)
        if metadata is None or metadata[1].get("yanked", False) == yanked:
            return
        with TemporaryDirectory(dir=path.parent, prefix=".metadata-") as directory:
            pending = Path(directory) / SIDECAR
            pending.write_text(json.dumps({**metadata[1], "yanked": yanked}), encoding="utf-8")
            pending.replace(path / SIDECAR)


def _check_layout_revision(value):
    # Git ref format (allowing single-component names and commit hashes). Do
    # not impose a character allowlist that excludes legal Hub tags like +mirror.
    if (not isinstance(value, str) or value == '@' or value.endswith('.') or '..' in value or '@{' in value
            or any(not part or part.startswith('.') or part.endswith('.lock') for part in value.split('/'))
            or any(ord(c) < 32 or ord(c) == 127 or c in ' ~^:?*[\\' for c in value)):
        raise ValueError('Invalid layout release revision')


def _check_layout_cache(path, stamp, stored, actual):
    """Cache bookkeeping is not part of a layout's released inventory."""
    if stamp.keys() != {'digest', 'files'}:
        raise ValueError('Invalid layout .complete schema')
    files = _mapping(stamp['files'], 'layout .complete files')
    if files.keys() != actual.keys() or any(
            not isinstance(stats, list) or len(stats) != 2 or any(type(x) is not int for x in stats)
            or stats[0] != actual[name][0] for name, stats in files.items()):
        raise ValueError('Invalid layout .complete file records')
    if stored.keys() not in ({'release', 'sidecar'}, {'release', 'sidecar', 'yanked'}) or type(stored.get('yanked', False)) is not bool:
        raise ValueError('Invalid layout .sidecar.json schema')
    if (path / '.last-use').exists() and (path / '.last-use').stat().st_size != 0:
        raise ValueError('Layout .last-use must be empty')


def materialize(path, *, digest, sidecar, inventory, fetch=None, validate, strict=False, layout=False):
    """Publish one version under the same entry lock used by cache eviction."""
    if layout:
        try:
            # Apply the same policy before installing or using an existing entry.
            _check_layout_revision(sidecar.get('release'))
        except ValueError as exc:
            raise IntegrityError(str(exc)) from exc
    with lock(entry_lock(path)):
        _recover(path)
        if path.exists() or path.is_symlink():
            try:
                stamp = read_stamp(path)
                if not _regular(path / SIDECAR):
                    raise IntegrityError(f"Linked or non-regular sidecar: {path}")
                stored = read_json(path / SIDECAR)
                if stamp.get("digest") != digest or stored["sidecar"] != sidecar["sidecar"] or stored["release"] != sidecar["release"]:
                    raise IntegrityError(f"Cached package metadata does not match: {path}")
                try:
                    actual = _file_stats(path)
                except (IntegrityError, OSError):
                    if strict or fetch is None:
                        raise
                    actual = None
                if strict:
                    if actual.keys() != inventory.hashes.keys():
                        raise IntegrityError(f"Unexpected or missing cached files: {sorted(actual.keys() ^ inventory.hashes.keys())}")
                    if layout:
                        _check_layout_cache(path, stamp, stored, actual)
                    _verify(path, inventory.hashes)
                    validate(path)
                elif actual is None or actual != stamp.get("files") or actual.keys() != inventory.hashes.keys():
                    if fetch is None:
                        raise IntegrityError(f"Stored package changed and cannot be repaired offline: {path}")
                    warnings.warn(f"Stored package files changed; re-extracting {path}", RuntimeWarning, stacklevel=2)
                    _install(path, digest, stored, inventory, fetch, validate, replacing=True)
            except (KeyError, TypeError, ValueError, OSError) as exc:
                raise IntegrityError(f"Invalid cached package {path}: {exc}") from exc
        else:
            if fetch is None:
                raise IntegrityError(f"Cached package disappeared: {path}")
            _install(path, digest, sidecar, inventory, fetch, validate)
        mark_used(path)
    start_expiry(cache_home())


def extract_archives(inventory, target, archive_file):
    """Verify and extract the exact archived subset of an inventory."""
    seen = set()
    for name, expected in inventory.archives.items():
        with archive_file(name) as archive, archive.open("rb") as stream:
            actual = _hashed(stream, limit=expected.size)
            if actual != (expected.sha256, expected.size):
                raise IntegrityError(f"SHA-256 or size mismatch for archive {name!r}")
            _extract(archive, target, inventory.files, seen)
    if seen != inventory.files.keys():
        raise IntegrityError(f"Archive is missing entries: {sorted(inventory.files.keys() - seen)}")


def fetch_externals(inventory, target, *, open_file):
    for spec, locked in inventory.external.values():
        for source, dest, expected in external_files(spec, locked):
            with open_file(spec, source) as stream:
                _copy(stream, target / dest, expected)


def _install(path, digest, sidecar, inventory, fetch, validate, *, replacing=False):
    with lock(cache_home() / "packages" / ".extract.lock"):
        tmp = cache_home() / "packages" / ".tmp"
        if tmp.exists():
            shutil.rmtree(tmp)  # any here were abandoned while holding this same lock
        tmp.mkdir()
        with TemporaryDirectory(dir=tmp) as directory:
            work = Path(directory)
            target = work / "extracted"
            target.mkdir()
            @contextmanager
            def archive_file(name):
                archive = fetch(name, work / "download")
                if not archive.resolve().is_relative_to(work / "download") or not _regular(archive):
                    raise IntegrityError("Archive download did not return a temporary regular file")
                yield archive
                archive.unlink()

            try:
                extract_archives(inventory, target, archive_file)
                fetch_externals(inventory, target, open_file=open_external)
                validate(target)
                (target / SIDECAR).write_text(json.dumps(sidecar), encoding="utf-8")
                (target / STAMP).write_text(json.dumps({"digest": digest, "files": _file_stats(target)}), encoding="utf-8")
                # Keep the old public tree during download and validation.
                # Both renames are under the release entry lock.
                if replacing:
                    target.rename(_replacement(path))
                    _recover(path)
                else:
                    target.rename(path)
            except (BadZipFile, KeyError, OSError, RuntimeError, ValueError, ZlibError) as exc:
                raise IntegrityError(f"Invalid package {path.name}: {exc}") from exc
        tmp.rmdir()
