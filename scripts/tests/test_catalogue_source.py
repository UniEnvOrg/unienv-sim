"""Pinned catalogue inputs. No network, installed package or rendered scene required."""

import json
import sys
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile

import pytest

hub = pytest.importorskip("huggingface_hub")
httpx = pytest.importorskip("httpx")
pytest.importorskip("unienv_sim_assets")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _catalogue_source as source
import render_asset_previews as previews
from unienv_sim_assets.spec import package_digest

PID, VERSION = "objects/gso/box", "0.1.0"
REPO = previews.REPOS["public"]
HEAD = "f" * 40


def published(tmp_path, monkeypatch, *, problem=None):
    monkeypatch.setenv("UNIENV_SIM_CACHE", str(tmp_path / "cache"))
    root = tmp_path / "mirror"
    folder = root / "packages" / PID / VERSION
    folder.mkdir(parents=True)
    # Include enough other data that neither requested window covers the whole file.
    package = b'{"description":"My box"}'
    stream = BytesIO()
    with ZipFile(stream, "w") as archive:
        archive.writestr("manifest.json", b"{}")
        if problem != "missing":
            archive.writestr(
                "package.json",
                package if problem != "hash" else package.replace(b"My", b"No"),
            )
        archive.writestr("other", b"X" * 2000)
    data = stream.getvalue()
    (folder / "package.zip").write_bytes(data)

    def file(payload):
        return {"sha256": sha256(payload).hexdigest(), "size": len(payload)}

    files = {
        "package.json": file(package),
        "manifest.json": file(b"{}"),
        "other": file(b"X" * 2000),
    }
    digest = package_digest({name: row["sha256"] for name, row in files.items()})
    if problem == "hash absent":
        del files["package.json"]["sha256"]
    parts = {} if problem != "part" else {"body": f"hf://{REPO}/objects/gso/missing@{VERSION}#{digest}"}
    sidecar = json.dumps(
        {
            "id": PID,
            "version": VERSION,
            "digest": digest,
            "tier": "public",
            "files": files,
            "archives": [dict(name="package.zip", **file(data))],
            "parts": parts,
            "kind": "object",
            "attribution": {},
            "parity": {},
            "file_licenses": {"*": "MIT"},
        }
    ).encode()
    (folder / "sidecar.json").write_bytes(sidecar)
    index = {
        "schema": 1,
        "tier": "public",
        "packages": {PID: {VERSION: {"digest": digest}}},
    }
    (root / "index.json").write_text(json.dumps(index))
    oid = previews._blob_sha(sidecar)
    calls = []

    class API:
        endpoint = "https://example.org"

        def get_paths_info(self, repo, names, *, repo_type, revision):
            assert (repo, repo_type, revision) == (REPO, "dataset", HEAD)
            assert names == [f"packages/{PID}/{VERSION}/sidecar.json"]
            return [SimpleNamespace(path=names[0], blob_id=oid, lfs=None)]

        def repo_info(self, repo, repo_type):
            return SimpleNamespace(sha="a" * 40)

    def request(req):
        assert req.method == "GET" and "authorization" not in req.headers
        lo, hi = map(int, req.headers["range"].split("=")[1].split("-"))
        assert 0 <= lo <= hi < len(data) and hi - lo + 1 < len(data)
        calls.append((req.url.host, lo, hi))
        if req.url.host == "example.org":
            assert HEAD in req.url.path and req.url.path.endswith("/package.zip")
            return httpx.Response(302, headers={"location": "https://storage.example.org/signed"})
        if problem == "no range":
            return httpx.Response(200)
        return httpx.Response(
            206,
            headers={"content-range": f"bytes {lo}-{hi}/{len(data)}"},
            content=data[lo : hi + 1],
        )

    client = httpx.Client(transport=httpx.MockTransport(request))
    monkeypatch.setattr(hub, "get_session", lambda: client)
    monkeypatch.setattr(
        source, "git_blobs", lambda endpoint, repo, ids, revision: [(oid, sidecar)] if ids else []
    )
    return (
        str(root),
        source.HubSource(API(), REPO, HEAD, index),
        {PID: (VERSION, digest)},
        calls,
    )


def test_readers_produce_the_same_card(tmp_path, monkeypatch):
    root, remote, selection, calls = published(tmp_path, monkeypatch)

    def card(reader):
        packages = previews._published([reader], selection=selection)
        return previews._card(*packages[PID, VERSION], packages, None, {})

    assert card(root) == card(remote)
    assert [host for host, *_ in calls] == [
        "example.org",
        "storage.example.org",
        "storage.example.org",
    ]
    assert sum(end - start + 1 for _, start, end in calls[1:]) < 2000
    assert {p.name for p in remote.cache.rglob("*") if p.is_file()} == {
        "sidecar.json",
        "package.json",
    }
    calls.clear()
    assert card(root) == card(remote) and not calls
    next(remote.cache.rglob("package.json")).write_bytes(b"{}")
    with pytest.raises(ValueError, match="hash"):
        card(remote)


@pytest.mark.parametrize(
    ("problem", "error"),
    [
        ("hash", "hash"),
        ("missing", "Missing package.json"),
        ("part", "part"),
        ("no range", "HTTP 200"),
        ("hash absent", "SHA"),
    ],
)
def test_refuse_unverified_inputs(tmp_path, monkeypatch, problem, error):
    _, remote, selection, calls = published(tmp_path, monkeypatch, problem=problem)
    with pytest.raises(ValueError, match=error):
        previews._published([remote], selection=selection)
    if problem == "hash absent":
        assert not calls


def test_moved_source_head(tmp_path, monkeypatch):
    _, remote, _, _ = published(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match="HEAD moved"):
        remote.check_head()


def test_csv_must_select_exact_defaults(tmp_path, monkeypatch):
    _, remote, selection, _ = published(tmp_path, monkeypatch)
    csv = tmp_path / "selection.csv"
    line = f"{PID},{VERSION},{selection[PID][1]},x\n"
    csv.write_text("id,version,digest,extra\n" + line)
    assert source.read_pins(csv) == selection
    csv.write_text(csv.read_text() + line)
    with pytest.raises(ValueError, match="duplicate"):
        source.read_pins(csv)
    with pytest.raises(ValueError, match="published pin"):
        previews._published([remote], selection={PID: ("0.3.0", selection[PID][1])})


def test_large_blob_selection_uses_small_exact_batches(monkeypatch):
    batches = []

    def fetch(endpoint, repo, ids):
        batches.append(ids)
        yield from ids

    monkeypatch.setattr(source, "_fetch_blobs", fetch)
    ids = [f"{n:040x}" for n in range(33)]
    assert list(source.git_blobs("https://example.org", REPO, ids[::-1] + ids)) == ids
    assert [len(batch) for batch in batches] == [16, 16, 1]


def test_filtered_pack_fetches_only_missing_blobs_again(monkeypatch):
    calls = []
    ids = [f"{n:040x}" for n in range(200)]

    def fetch(endpoint, repo, batch, revision=None):
        calls.append((revision, len(batch)))
        for oid in batch[17:] if revision else batch:
            yield oid, b"{}"

    monkeypatch.setattr(source, "_uses_lfs", lambda *args: True)
    monkeypatch.setattr(source, "_fetch_blobs", fetch)
    assert sorted(dict(source.git_blobs("https://example.org", REPO, ids, HEAD))) == ids
    assert calls == [(HEAD, 200), (None, 16), (None, 1)]


def test_api_and_git_share_one_rolling_budget(monkeypatch):
    clock = [0]
    monkeypatch.setattr(source, "monotonic", lambda: clock[0])
    monkeypatch.setattr(source, "sleep", lambda seconds: clock.append(clock.pop() + seconds))
    meter = source._Meter()
    meter.reserve(230)
    meter.reserve(5)
    meter.request(httpx.Request("GET", "https://us.aws.cdn.hf.co/a?Signature=signed"))
    assert clock[0] == 0
    meter.request(httpx.Request("GET", "https://huggingface.co/a"))
    assert clock[0] == 306


def test_only_presigned_s3_uploads_are_exempt():
    meter = source._Meter()
    bucket = "https://bucket.s3.amazonaws.com/asset"
    signed = "?X-Amz-Signature=test"
    meter.request(httpx.Request("PUT", bucket + signed))
    assert not meter.timestamps
    for count, (method, url) in enumerate(
        [
            ("POST", "https://huggingface.co/repo.git/info/lfs/verify"),
            ("POST", "https://huggingface.co/api/datasets/org/repo/commit/main"),
            ("PUT", bucket),
            ("PUT", bucket + "?X-Amz-Signature="),
            ("PUT", bucket + "?Signature=test"),
            ("PUT", "https://bucket.amazonaws.com.example.org/asset" + signed),
            ("PUT", "https://notamazonaws.com/asset" + signed),
            ("PUT", "http://bucket.s3.amazonaws.com/asset" + signed),
            ("POST", bucket + signed),
            ("GET", bucket + signed),
        ],
        start=1,
    ):
        meter.request(httpx.Request(method, url))
        assert len(meter.timestamps) == count
