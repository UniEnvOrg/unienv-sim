"""Read catalogue metadata without installing assets or materialising package trees."""

import csv
import json
import os
import re
import subprocess
from collections import deque
from hashlib import sha1, sha256
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from threading import Lock
from time import monotonic, sleep
from zipfile import BadZipFile, ZipFile


def read_pins(path):
    pins = {}
    with Path(path).open(encoding="utf-8", newline="") as stream:
        rows = csv.DictReader(stream)
        fields = rows.fieldnames or []
        if any(fields.count(k) != 1 for k in ("id", "version", "digest")):
            raise ValueError("Expected CSV columns id, version, digest")
        for row in rows:
            pid, version, digest = row["id"], row["version"], row["digest"]
            if (
                not pid
                or not version
                or pid in pins
                or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest or "")
            ):
                raise ValueError(f"Invalid or duplicate pin at line {rows.line_num}")
            pins[pid] = (version, digest)
    if not pins:
        raise ValueError("Empty catalogue selection")
    return pins


class DirectorySource:
    def __init__(self, root):
        self.root = Path(root.removeprefix("dir://")).expanduser()
        self.index = json.loads((self.root / "index.json").read_bytes())

    def folder(self, pid, version):
        return self.root / "packages" / pid / version

    def sidecar(self, pid, version):
        return json.loads((self.folder(pid, version) / "sidecar.json").read_bytes())

    def metadata(self, sidecar):
        folder = self.folder(sidecar["id"], sidecar["version"])
        for archive in sidecar.get("archives") or []:
            with ZipFile(folder / archive["name"]) as bundle:
                if "package.json" in bundle.namelist():
                    return json.loads(bundle.read("package.json"))
        return {}


def _save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as out:
        out.write(data)
    os.replace(out.name, path)


def _blob(data):
    return sha1(b"blob %d\0" % len(data) + data).hexdigest()


class _Meter:
    """One process-local sliding window for the Hub HTTP client and Git subprocesses."""

    CDN_HOSTS = (
        "us.aws.cdn.hf.co",
        "eu.aws.cdn.hf.co",
        "cas-bridge.xethub.hf.co",
        "cdn-lfs.hf.co",
        "cdn-lfs-us-1.hf.co",
        "cdn-lfs-eu-1.hf.co",
    )

    def __init__(self):
        self.timestamps = deque()
        self.lock = Lock()
        self.git_requests = 0

    def reserve(self, count=1):
        with self.lock:
            while True:
                now = monotonic()
                while self.timestamps and now - self.timestamps[0] >= 306:
                    self.timestamps.popleft()
                if len(self.timestamps) + count <= 235:
                    self.timestamps.extend([now] * count)
                    return
                sleep(306 - (now - self.timestamps[0]))

    def request(self, request):
        # LFS upload URLs expire while waiting for the Hub budget. Only the
        # signed storage PUT is exempt, not the Hub's batch or verify POST.
        url = request.url
        if (
            request.method == "PUT"
            and url.scheme == "https"
            and url.host.endswith(".amazonaws.com")
            and url.params.get("X-Amz-Signature")
        ):
            return
        if (
            request.method == "GET"
            and url.scheme == "https"
            and url.host in self.CDN_HOSTS
            and {k.lower() for k in url.params} & {"signature", "x-amz-signature"}
        ):
            return
        self.reserve()


meter = _Meter()


def _uses_lfs(endpoint, repo, revision):
    from huggingface_hub import get_session

    attrs = get_session().get(f"{endpoint}/datasets/{repo}/raw/{revision}/.gitattributes", timeout=30)
    tracked = {s.split()[0] for s in attrs.text.splitlines() if "filter=lfs" in s}
    return attrs.status_code == 200 and {"*.zip", "*.webp", "*.webm"} <= tracked


def git_blobs(endpoint, repo, ids, revision=None):
    """Read public JSON blobs at an exact revision. Never check out files or smudge LFS pointers."""
    ids = sorted(set(ids))
    if not ids:
        return
    if not all(re.fullmatch("[0-9a-f]{40}", oid) for oid in ids):
        raise ValueError("Expected Git blob IDs")
    if (
        len(ids) > 128
        and revision
        and re.fullmatch("[0-9a-f]{40}", revision)
        and _uses_lfs(endpoint, repo, revision)
    ):
        missing = set(ids)
        for oid, data in _fetch_blobs(endpoint, repo, ids, revision):
            missing.remove(oid)
            yield oid, data
        ids = sorted(missing)
    # The Hub did not return a packfile for large lists of wants. Keep each
    # request below 1 KiB and start without refs or negotiation history.
    for start in range(0, len(ids), 16):
        yield from _fetch_blobs(endpoint, repo, ids[start : start + 16])


def _fetch_blobs(endpoint, repo, ids, revision=None):
    with TemporaryDirectory() as root:

        def git(*args, data=None):
            result = subprocess.run(
                ["git", *args],
                check=False,
                cwd=root,
                capture_output=True,
                input=data,
                timeout=300,
                env={
                    "HOME": root,
                    "PATH": os.environ["PATH"],
                    "GIT_CONFIG_NOSYSTEM": "1",
                    "GIT_TERMINAL_PROMPT": "0",
                    "GIT_LFS_SKIP_SMUDGE": "1",
                    # Only the method count leaves this process. Do not print or log stderr.
                    "GIT_TRACE_CURL": "1",
                    "GIT_TRACE_CURL_NO_DATA": "1",
                },
            )
            if args[0] == "fetch":
                requests = len(re.findall(rb"=> Send header: (?:GET|POST|HEAD) ", result.stderr))
                meter.git_requests += requests
                if requests > 5:
                    meter.reserve(requests - 5)
            if result.returncode:
                raise ValueError(f"Cannot read pinned JSON blobs from {repo} ({args[0]})")
            return result.stdout

        git("init", "--bare", "--quiet")
        # Charge before starting Git: a smart HTTP fetch normally costs two
        # requests (advertisement and upload-pack). Reserve room for negotiation.
        meter.reserve(5)
        common = (
            "--no-tags",
            "--no-write-fetch-head",
            "--no-auto-maintenance",
            f"{endpoint}/datasets/{repo}.git",
        )
        if revision:
            git("fetch", "--depth=1", "--filter=blob:limit=1m", *common, revision)
            # Do not trigger a lazy fetch for any missing object. Fetch those
            # explicitly in the same metered batches used for small selections.
            local = set(
                git("cat-file", "--batch-all-objects", "--batch-check=%(objectname)").decode().splitlines()
            )
            ids = [oid for oid in ids if oid in local]
        else:
            git("fetch", "--stdin", *common, data=("\n".join(ids) + "\n").encode())
        for oid in ids:
            data = git("cat-file", "blob", oid)
            if _blob(data) != oid:
                raise ValueError(f"Git blob mismatch: {oid}")
            yield oid, data


class _Ranges:
    """Seekable, in-memory windows for ZipFile. Never fall back to a whole-archive GET."""

    def __init__(self, url, size, headers):
        self.url, self.size, self.headers = url, size, headers
        self.pos = 0
        self.windows = []
        # Usually covers the central directory and often package.json as well.
        self.fetch(size - min(65536, size // 4), size)

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, offset, whence=0):
        pos = (0, self.pos, self.size)[whence] + offset
        if pos < 0:
            raise OSError("Negative archive offset")
        self.pos = pos
        return pos

    def fetch(self, start, end):
        from huggingface_hub import get_session

        if not (0 <= start < end <= self.size) or end - start == self.size:
            raise ValueError("Refusing invalid or entire archive range")
        for offset, data in self.windows:
            if offset <= start and end <= offset + len(data):
                return data[start - offset : end - offset]
        # Even overlapping requests must not add up to the whole archive.
        covered = 0
        spans = [(offset, offset + len(data)) for offset, data in self.windows]
        for lo, hi in sorted([*spans, (start, end)]):
            if lo > covered:
                break
            covered = max(covered, hi)
        if covered == self.size:
            raise ValueError("Refusing to read the entire archive")
        span = f"{start}-{end - 1}"
        headers = {
            **self.headers,
            "Range": "bytes=" + span,
            "Accept-Encoding": "identity",
        }
        with get_session().stream(
            "GET", self.url, headers=headers, follow_redirects=True, timeout=60
        ) as reply:
            if (
                reply.status_code != 206
                or reply.headers.get("content-range") != f"bytes {span}/{self.size}"
                or reply.headers.get("content-length", str(end - start)) != str(end - start)
            ):
                raise ValueError(f"Expected exact archive range {span}, got HTTP {reply.status_code}")
            chunks = bytearray()
            for chunk in reply.iter_bytes():
                if len(chunks) + len(chunk) > end - start:
                    raise ValueError(f"Oversized archive range for {span}")
                chunks.extend(chunk)
            data = bytes(chunks)
            if len(data) != end - start:
                raise ValueError(f"Wrong archive range length for {span}")
            # Reuse a presigned redirect, never forwarding Hub credentials to storage.
            if reply.history:
                self.url, self.headers = reply.url, {}
            self.windows.append((start, data))
            return data

    def read(self, size=-1):
        start = self.pos
        end = self.size if size < 0 else min(start + size, self.size)
        if end <= start:
            return b""
        data = self.fetch(start, end)
        self.pos = end
        return data


def _package_json(source, size):
    with ZipFile(source) as bundle:
        entries = [i for i in bundle.infolist() if i.filename == "package.json"]
        if not entries:
            return None  # Some packages have multiple archives.
        if len(entries) != 1 or entries[0].file_size != size:
            raise ValueError("Invalid package.json member")
        info = entries[0]
        # Coalesce the 30-byte local header, ASCII filename and compressed data.
        # ZipFile itself handles extra fields, decompression and CRC validation.
        source.fetch(
            info.header_offset,
            info.header_offset + 30 + len(info.filename) + info.compress_size,
        )
        return bundle.read(info)


class HubSource:
    def __init__(self, api, repo, revision, index):
        from unienv_sim.assets.cache_store import cache_home

        self.api, self.repo, self.revision, self.index = api, repo, revision, index
        self.cache = cache_home() / "catalogue" / index["tier"]
        self.sidecars = {}

    def check_head(self):
        if self.api.repo_info(self.repo, repo_type="dataset").sha != self.revision:
            raise ValueError(f"Source HEAD moved for {self.repo}; expected {self.revision}")

    def folder(self, pid, version):
        return None  # Published Hub cards take pictures only from the render store.

    def prefetch(self, keys):
        from unienv_sim_assets.store import Inventory

        paths = {f"packages/{p}/{v}/sidecar.json": (p, v) for p, v in keys}
        missing = {}
        names = list(paths)
        for i in range(0, len(names), 999):
            for item in self.api.get_paths_info(
                self.repo,
                names[i : i + 999],
                repo_type="dataset",
                revision=self.revision,
            ):
                pid, version = paths.pop(item.path)
                digest = self.index["packages"][pid][version]["digest"]
                path = self.cache / digest.removeprefix("sha256:") / "sidecar.json"
                if item.lfs:
                    raise ValueError(f"Expected a Git JSON blob: {item.path}")
                if path.is_file() and _blob(path.read_bytes()) == item.blob_id:
                    self.sidecars[pid, version] = (path, item.blob_id)
                else:
                    missing[item.blob_id] = (item.path, path, pid, version, digest)
        if paths:
            raise ValueError(f"Missing published sidecar: {next(iter(paths))}")
        if self.index["tier"] == "public":
            blobs = git_blobs(self.api.endpoint, self.repo, missing, self.revision)
        else:
            # Keep the Hub's normal access checks for gated data.
            blobs = (
                (
                    oid,
                    Path(
                        self.api.hf_hub_download(
                            self.repo,
                            row[0],
                            repo_type="dataset",
                            revision=self.revision,
                        )
                    ).read_bytes(),
                )
                for oid, row in missing.items()
            )
        for oid, data in blobs:
            name, path, pid, version, digest = missing[oid]
            sidecar = json.loads(data)
            if (
                _blob(data) != oid
                or sidecar["digest"] != digest
                or sidecar["tier"] != self.index["tier"]
                or (sidecar["id"], sidecar["version"]) != (pid, version)
            ):
                raise ValueError(f"Incorrect sidecar for {name}")
            Inventory.read(sidecar)
            _save(path, data)
            self.sidecars[pid, version] = (path, oid)

    def blob_id(self, pid, version):
        return self.sidecars[pid, version][1]

    def sidecar(self, pid, version):
        if (pid, version) not in self.sidecars:
            self.prefetch([(pid, version)])
        path, oid = self.sidecars[pid, version]
        data = path.read_bytes()
        if _blob(data) != oid:
            raise ValueError(f"Changed sidecar for {pid}@{version}")
        return json.loads(data)

    def metadata(self, sidecar):
        from huggingface_hub import hf_hub_url
        from huggingface_hub.utils import build_hf_headers
        from unienv_sim_assets.store import Inventory

        inventory = Inventory.read(sidecar)
        expected = inventory.files["package.json"]
        pid, version = sidecar["id"], sidecar["version"]
        path = self.cache / sidecar["digest"].removeprefix("sha256:") / "package.json"
        cached = path.is_file()
        if cached:
            data = path.read_bytes()
        else:
            for name, archive in inventory.archives.items():
                url = hf_hub_url(
                    self.repo,
                    f"packages/{pid}/{version}/{name}",
                    repo_type="dataset",
                    revision=self.revision,
                    endpoint=self.api.endpoint,
                )
                headers = build_hf_headers(token=self.api.token if sidecar["tier"] == "nc" else False)
                try:
                    data = _package_json(_Ranges(url, archive.size, headers), expected.size)
                except BadZipFile as exc:
                    raise ValueError(f"Invalid archive for {pid}@{version}") from exc
                if data is not None:
                    break
            else:
                raise ValueError(f"Missing package.json for {pid}@{version}")
        if len(data) != expected.size or sha256(data).hexdigest() != expected.sha256:
            raise ValueError(f"Wrong package.json hash or size for {pid}@{version}")
        metadata = json.loads(data)
        if not cached:
            _save(path, data)
        return metadata
