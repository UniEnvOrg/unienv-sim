"""A4 acceptance: no network writes and no simulator startups."""
from contextlib import contextmanager
from hashlib import sha256
import io
from pathlib import Path
import shutil
import subprocess
import sys
from types import SimpleNamespace
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile
import zlib

import pytest

from unienv_sim_assets import external, store
from unienv_sim_assets.cli import main
from unienv_sim_assets.publish import checks, parity, release, stage, verify
from unienv_sim_assets.publish.catalog import Catalog
from unienv_sim_assets.publish.common import REPOS, write
from unienv_sim_assets.publish.pack import LIMIT, pack_tree, partition

ID = "objects/ycb/test"
XML = '<mujoco model="test"><worldbody><body name="base"><geom type="box" size=".02 .02 .02" mass="1"/></body></worldbody></mujoco>'
REV = "f" * 40


class Project:
    def __init__(self, base):
        self.base = base
        self.library = base / "library"
        self.out = base / "staging"
        self.target = base / "published"
        self.uri = f"dir://{self.target}"
        self.rows = [{"backend": b, "status": "passed", "items": [],
                      "evidence": {"asset_selection": {f"{b}:physics": {"source_key": "*"}}}} for b in parity.BACKENDS]

    def run(self, tree, output, *, backends=(), host_env=()):
        payload = {"schema": 1, "reports": [dict(r) for r in self.rows if r["backend"] in backends]}
        write(output, payload)
        return payload

    def author(self, *, id=ID, kind="object", xml=XML, version="1.0.0", license="MIT", name="model.xml",
               extra="", attribution="", sources=None, file_extra=""):
        root = self.library / id
        root.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(xml)
        (root / "package.toml").write_text(f'''id = "{id}"
version = "{version}"
kind = "{kind}"
[sources]
{sources if sources is not None else f'"*" = "{name}"'}
[files]
"{name}" = "repo:{name}"
{file_extra}
[licenses]
"**" = "{license}"
[attribution]
{attribution}
{extra}
''')
        return root

    def catalog(self, tier="public"):
        return Catalog(tier, self.uri)

    def stage(self, *ids, out=None, tier="public"):
        return stage.stage(ids or [ID], library=self.library, intake=None, out=out or self.out, catalog=self.catalog(tier))

    def verify(self, path=None, tier="public", **kwargs):
        return verify.verify(path or self.out, catalog=self.catalog(tier), library=self.library, **kwargs)

    def publish(self, path=None, tier="public", **kwargs):
        return release.publish(path or self.out, catalog=self.catalog(tier), approve=lambda _: True, **kwargs)


@pytest.fixture
def project(tmp_path, monkeypatch):
    prj = Project(tmp_path)
    monkeypatch.setattr(parity, "run", prj.run)
    return prj


def fake_external(prj, monkeypatch):
    content = {"mesh.obj": b"v 0 0 0\n"}
    monkeypatch.setattr(external, "list_external", lambda spec: list(content))

    @contextmanager
    def opened(spec, name):
        assert spec.rev == REV
        yield io.BytesIO(content[name])

    monkeypatch.setattr(external, "open_external", opened)
    return content


def external_spec(url="github:org/test"):
    return f'''[[external]]
name = "source"
url = "{url}"
rev = "{REV}"
path = "upstream"
mount = "vendor"
include = ["*.obj"]
'''


def test_cli_dir_round_trip(project, monkeypatch):
    p = project
    p.author()
    target = ["--target", p.uri]
    assert main(["stage", ID, "--library", str(p.library), "--out", str(p.out), *target]) == 0
    assert main(["verify", str(p.out), "--backends", "all", *target]) == 0
    assert main(["publish", str(p.out), "--dry-run", *target]) == 0
    assert not p.target.exists()
    monkeypatch.setattr("builtins.input", lambda _: "no")
    assert main(["publish", str(p.out), *target]) == 1
    assert not p.target.exists()
    monkeypatch.setattr("builtins.input", lambda _: "yes")
    assert main(["publish", str(p.out), *target]) == 0
    version = p.target / "packages" / ID / "1.0.0"
    assert {f.name for f in version.iterdir()} == {"sidecar.json", "package.zip"}
    sidecar = store.read_json(version / "sidecar.json")
    report = store.read_json(p.out / ID / "1.0.0/verify-report.json")
    assert report["ok"] and report["digest"] == sidecar["digest"]
    assert report["parity"] == sidecar["parity"]
    assert sidecar["file_licenses"]["model.xml"] == "MIT"
    assert set(sidecar["parity"]) == set(parity.BACKENDS)
    assert all(row["variant"] == "*" for row in sidecar["parity"].values())
    assert main(["publish", str(p.out), *target]) == 1
    before = {f.name: f.read_bytes() for f in version.iterdir()}
    assert main(["yank", f"{ID}@1.0.0", "--reason", "superseded", *target]) == 0
    index = store.read_json(p.target / "index.json")
    assert index["packages"][ID]["1.0.0"]["yanked"]["reason"] == "superseded"
    assert before == {f.name: f.read_bytes() for f in version.iterdir()}


@pytest.mark.parametrize("gate", [f"G{i}" for i in range(1, 13)])
def test_one_failing_fixture_per_gate(project, monkeypatch, gate):
    p = project
    kwargs = {}
    if gate == "G2":
        kwargs["xml"] = '<mujoco><include file="missing.xml"/></mujoco>'
    elif gate == "G3":
        kwargs["license"] = "LicenseRef-Unknown"
    elif gate == "G4":
        kwargs["name"] = "wuji.xml"
    elif gate == "G5":
        kwargs["license"] = "Apache-2.0"
    elif gate == "G6":
        kwargs["xml"] = "<broken/>"
    elif gate == "G7":
        for row in p.rows:
            row["status"] = "failed"
    elif gate == "G8":
        kwargs["version"] = "1.1.0"
    elif gate == "G9":
        raw = fake_external(p, monkeypatch)
        kwargs["extra"] = external_spec()
    elif gate == "G10":
        kwargs["xml"] = '<!-- asset exported at /home/alice/secret -->' + XML
    p.author(**kwargs)
    if gate == "G12":
        robot = "robots/assembled/test"
        p.author(id=robot, kind="assembled", sources="", extra=f'''[composition]
root = "part"
parts = {{ part = "{ID}@^1" }}
mounts = []
''')
        envelope = p.stage(ID, robot)[-1]
    else:
        envelope, = p.stage()
    if gate == "G1":
        (envelope / "package.toml").write_text("broken { syntax")
    if gate == "G9":
        raw["mesh.obj"] = b"v 1 0 0\n"
    if gate == "G11":
        with (envelope / "package.zip").open("ab") as stream:
            stream.write(b"changed")
    rows = p.verify()
    row = next(r for r in rows if r["id"] == (robot if gate == "G12" else ID))
    assert not row["ok"]
    assert row["gates"][gate]["status"] == "failed", row["gates"]
    with pytest.raises((ValueError, PermissionError)):
        p.publish()


def fail(row, cause="unexplained", **fields):
    row.update(status="failed", items=[{"check": "native_build", "status": "failed", "cause": cause}], **fields)


@pytest.mark.parametrize("scenario,ok", [("nowhere", False), ("unexplained", False), ("triaged", True),
                                         ("nonrigid", True), ("give_up", True), ("give_up_without_attempts", False),
                                         ("variant_without_provenance", False), ("timeout", False)])
def test_g7_backend_rule(project, monkeypatch, scenario, ok):
    p = project
    kwargs = {}
    if scenario == "variant_without_provenance":
        kwargs.update(sources='"*" = "model.xml"\nmjx = { file = "model.xml", strict = false }')
        p.rows[2]["evidence"]["asset_selection"]["mjx:physics"]["source_key"] = "mjx"
    elif scenario == "nowhere":
        for row in p.rows:
            fail(row)
    elif scenario == "triaged":
        fail(p.rows[2], "upstream", reference="https://github.com/example/project/issues/42")
        fail(p.rows[3], "adapter_refusal", tracking="https://github.com/example/adapter/issues/23")
    elif scenario == "nonrigid":
        monkeypatch.setattr(checks, "physics_class", lambda asset: "nonrigid")
        for row in p.rows[1:]:
            fail(row)
    elif scenario.startswith("give_up"):
        p.rows[2].update(status="gave_up", give_up={"reason": {"kind": "unknown", "detail": "no viable hull"},
                            "attempts": [] if scenario.endswith("without_attempts") else [{"remedy": "convex hull",
                            "variant": "mjx", "params": {}, "result": "did not fit", "evidence": "test/42"}], "hours": 1.5})
    elif scenario == "timeout":
        fail(p.rows[2], "worker_timeout")
    else:
        fail(p.rows[2])
    p.author(**kwargs)
    p.stage()
    report, = p.verify()
    assert report["ok"] is ok, report["gates"]
    assert len(report["parity"]) == 7
    assert all("variant" in row for row in report["parity"].values())
    if scenario == "nonrigid":
        assert report["parity"]["mjx"]["cause"] == "unexplained"


def test_external_never_archived(project, monkeypatch):
    p = project
    fake_external(p, monkeypatch)
    source = p.author(extra=external_spec("hf://datasets/org/test"))
    envelope, = p.stage()
    lock = store.read_json(source / "package.lock.json")
    assert lock["external"]["source"]["rev"] == REV
    assert (envelope / "tree/vendor/mesh.obj").is_file()
    with ZipFile(envelope / "package.zip") as archive:
        assert not any(name.startswith("vendor/") for name in archive.namelist())
    report, = p.verify()
    assert report["ok"], report["gates"]
    p.publish()
    with pytest.raises(ValueError, match="immutable"):
        p.publish()


def test_race_after_approval(project, monkeypatch):
    p = project
    p.author()
    p.stage()
    assert p.verify()[0]["ok"]

    def approve(_):
        p.target.mkdir()
        index = {"schema": 1, "tier": "public", "packages": {}}
        write(p.target / "index.json", index)
        return True

    with pytest.raises(ValueError, match="Index race"):
        release.publish(p.out, catalog=p.catalog(), approve=approve)
    assert not (p.target / "packages").exists()
    with pytest.raises(ValueError, match="Index race"):
        p.publish()


def test_digest_binding(project):
    p = project
    p.author()
    envelope, = p.stage()
    assert p.verify()[0]["ok"]
    with (envelope / "package.zip").open("ab") as stream:
        stream.write(b"changed")
    with pytest.raises(ValueError, match="archive changed"):
        p.publish()


def test_pack_deterministic(toolchain_paths):
    root, a, b = toolchain_paths
    paths = ["é.obj", "model.XML", "image.PNG"]
    for name in paths:
        (root / name).write_bytes((name * 15).encode())
    assert pack_tree(root, paths, a) == pack_tree(root, reversed(paths), b)
    assert (a / "package.zip").read_bytes() == (b / "package.zip").read_bytes()
    with ZipFile(a / "package.zip") as archive:
        assert archive.namelist() == sorted(paths, key=lambda name: name.encode())
        assert archive.testzip() is None and not archive.comment
        for info in archive.infolist():
            assert info.compress_type == (ZIP_STORED if info.filename.endswith("PNG") else ZIP_DEFLATED)
            assert info.date_time == (1980, 1, 1, 0, 0, 0)
            assert info.create_system == 3 and info.external_attr >> 16 & 0o777 == 0o644
            assert not info.extra and not info.comment
    # Independently runnable on a second machine; same input/toolchain golden.
    expected = sha256((a / "package.zip").read_bytes()).hexdigest()
    if (zlib.ZLIB_VERSION, zlib.ZLIB_RUNTIME_VERSION) == ("1.3.2", "1.3.2"):
        assert expected == "6bdcf1a4f3bfbada31b88faf2b5c38975ea233e085b01c2edd60a5aaef8c17ec"
    code = '''import sys, pathlib
from unienv_sim_assets.publish.pack import pack_tree
root, out = map(pathlib.Path, sys.argv[1:])
print(pack_tree(root, [p.name for p in root.iterdir()], out)[0]['sha256'])
'''
    (b / "package.zip").unlink()
    assert subprocess.check_output([sys.executable, "-c", code, str(root), str(b)], text=True).strip() == expected


@pytest.fixture
def toolchain_paths(tmp_path):
    dirs = [tmp_path / name for name in ("tree", "a", "b")]
    for path in dirs:
        path.mkdir()
    return dirs


def test_pack_split_2_gib_without_allocating_2_gib(toolchain_paths):
    assert list(partition([("a", LIMIT - 100, LIMIT - 100), ("b", 1, 1)])) == [False, True]
    with pytest.raises(ValueError, match="cannot fit"):
        list(partition([("a", LIMIT, LIMIT)]))
    root, a, _ = toolchain_paths
    for name in ("1.png", "2.png", "3.png"):
        (root / name).write_bytes(b"x" * 30)
    volumes = pack_tree(root, ["3.png", "1.png", "2.png"], a, limit=260)
    assert [row["name"] for row in volumes] == ["package.1.zip", "package.2.zip"]
    names = []
    for row in volumes:
        assert row["size"] <= 260
        with ZipFile(a / row["name"]) as archive:
            assert archive.testzip() is None
            names.extend(archive.namelist())
    assert names == ["1.png", "2.png", "3.png"]


def test_composition_pins_same_release_and_reuses_published_parts(project):
    p = project
    arm = "robots/parts/arms/test"
    robot = "robots/assembled/test"
    p.author(id=arm, kind="arm", extra='''[interface]
role = "arm"
frames.flange = { link = "base", pose = [0, 0, 0, 1, 0, 0, 0] }
''')
    recipe = f'''[composition]
root = "arm"
parts = {{ arm = "{arm}@^1" }}
mounts = []
'''
    p.author(id=robot, kind="assembled", sources="", extra=recipe)
    # Intentionally request the composite before its part.
    _, recipe_path = p.stage(robot, arm)
    manifest = store.read_json(recipe_path / "tree/composition.json")
    assert manifest["parts"]["arm"].startswith(f"hf://{REPOS['public']}/{arm}@1.0.0#sha256:")
    assert all(r["ok"] for r in p.verify())
    with pytest.raises(FileNotFoundError, match="Part must be published"):
        p.publish(recipe_path)
    p.publish()
    newer = p.base / "newer"
    p.author(id=robot, kind="assembled", sources="", extra=recipe, version="1.0.1")
    p.stage(robot, out=newer)
    rows = p.verify(newer)
    assert all(r["ok"] for r in rows), rows[0]["gates"]
    assert rows[0]["gates"]["G8"]["evidence"]["previous"].startswith(f"hf://{REPOS['public']}/{robot}@1.0.0")


def test_g8_uses_required_bump_on_changed_physics(project):
    p = project
    p.author()
    p.stage()
    assert p.verify()[0]["ok"]
    p.publish()
    out = p.base / "newer"
    p.author(xml=XML.replace('mass="1"', 'mass="2"'), version="1.0.1")
    p.stage(out=out)
    report, = p.verify(out)
    assert report["gates"]["G8"]["status"] == "failed"
    assert "Needs minor bump" in report["gates"]["G8"]["detail"]


def test_nc_repo_and_public_only(project, monkeypatch):
    p = project
    p.author(license="CC-BY-NC-4.0", attribution='text = "Test scene, CC-BY-NC-4.0, by test authors."')
    p.stage()
    assert p.verify()[0]["gates"]["G3"]["status"] == "failed"
    assert p.verify(tier="nc")[0]["ok"]
    monkeypatch.setenv("UNIENV_SIM_ASSETS_POLICY", "public-only")
    with pytest.raises(PermissionError, match="public-only"):
        p.publish(tier="nc")
    with pytest.raises(PermissionError, match="public-only"):
        p.stage(out=p.base / "blocked", tier="nc")
    monkeypatch.delenv("UNIENV_SIM_ASSETS_POLICY")
    p.publish(tier="nc")
    assert store.read_json(p.target / "index.json")["tier"] == "nc"


def test_nonphysics_skips_parity(project, monkeypatch):
    p = project
    asset_id = "hdri/test"
    p.author(id=asset_id, kind="hdri", name="test.hdr", xml="#?RADIANCE")
    p.stage(asset_id)
    monkeypatch.setattr(parity, "run", lambda *a, **kw: pytest.fail("nonphysics parity must not start"))
    report, = p.verify()
    assert report["ok"] and report["gates"]["G7"]["status"] == "skipped" and not report["parity"]


def test_generated_variant_pass_records_selected_key(project):
    p = project
    p.author(sources='"*" = "model.xml"\n"mjx:physics" = { file = "model.xml", strict = false }',
             attribution='modified = ["model.xml"]', extra='''[variants."mjx:physics"]
limit = "Test collision source"
generated = { tool = "fixture", version = "1", params = {} }
''')
    p.rows[2]["evidence"]["asset_selection"]["mjx:physics"]["source_key"] = "mjx:physics"
    p.stage()
    report, = p.verify()
    assert report["ok"], report["gates"]
    assert report["parity"]["mjx"]["variant"] == "mjx:physics"


def test_licenses_reads_c2_parts_without_simulators(project):
    src = project.base / "build_report.json"
    write(src, {"assets_provenance": {"mujoco:physics": {"robot": {"licenses": ["MIT"], "parts": {
        "arm": {"tier": "nc", "licenses": ["CC-BY-NC-4.0"], "attribution": {"text": "Arm by test authors"}}
    }}}}})
    out = project.base / "attribution"
    assert main(["licenses", str(src), "--out", str(out), "--offline"]) == 0
    assert "NON-COMMERCIAL" in (out / "NOTICE").read_text()
    assert "Arm by test authors" in (out / "NOTICE").read_text()
    assert store.read_json(out / "licenses.json")["licenses"] == ["CC-BY-NC-4.0", "MIT"]


class FakeHub:
    """Local fake of the Hub calls used by publishing and A2 resolution."""
    def __init__(self, root):
        self.root, self.head, self.refs, self.gated, self.calls = root, {}, {}, {}, []

    def repo_info(self, repo, *, repo_type, revision):
        from huggingface_hub.errors import RepositoryNotFoundError

        assert repo_type == "dataset" and revision == "main"
        if repo not in self.head:
            raise RepositoryNotFoundError("fake repo missing", response=SimpleNamespace(headers={}, request=None))
        sha = self.head[repo]
        root = self.root / repo / sha
        return SimpleNamespace(sha=sha, gated=self.gated[repo], siblings=[SimpleNamespace(rfilename=p.relative_to(root).as_posix())
                                                                          for p in root.rglob("*") if p.is_file()])

    def create_repo(self, repo, *, repo_type, private, exist_ok):
        assert repo_type == "dataset" and not exist_ok and repo not in self.head
        self.calls.append(("create", repo, private))
        self.gated[repo], self.head[repo] = False, "initial"
        (self.root / repo / "initial").mkdir(parents=True)

    def update_repo_settings(self, repo, *, repo_type, private, gated):
        assert repo_type == "dataset" and private is False
        self.gated[repo] = gated
        self.calls.append(("gate", repo, gated))

    def create_commit(self, repo, operations, *, repo_type, revision, parent_commit, commit_message):
        assert repo_type == "dataset" and revision == "main" and parent_commit == self.head[repo]
        new = f"commit-{len(self.calls)}"
        root = self.root / repo / new
        shutil.copytree(self.root / repo / parent_commit, root)
        for op in operations:
            dest = root / op.path_in_repo
            dest.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(op.path_or_fileobj, bytes):
                dest.write_bytes(op.path_or_fileobj)
            else:
                shutil.copyfile(op.path_or_fileobj, dest)
        self.calls.append(("commit", repo, parent_commit, {op.path_in_repo for op in operations}))
        self.head[repo] = new
        return SimpleNamespace(oid=new)

    def create_tag(self, repo, *, tag, revision, repo_type):
        assert repo_type == "dataset" and revision == self.head[repo]
        self.calls.append(("tag", repo, tag))
        self.refs[repo, tag] = revision

    def download(self, repo, name, *, repo_type, revision, token, local_dir):
        assert repo_type == "dataset"
        rev = self.head[repo] if revision == "main" else self.refs.get((repo, revision), revision)
        dest = Path(local_dir) / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(self.root / repo / rev / name, dest)
        return str(dest)


def test_hf_transport_fake_auto_gates_and_resolver_reads_release(project, monkeypatch):
    import huggingface_hub
    from unienv_sim_assets import resolve

    p = project
    hub = FakeHub(p.base / "hf")
    monkeypatch.setattr(huggingface_hub, "HfApi", lambda: hub)
    monkeypatch.setattr(huggingface_hub, "hf_hub_download", hub.download)
    monkeypatch.setenv("UNIENV_SIM_CACHE", str(p.base / "cache"))
    p.author(license="CC-BY-NC-4.0", attribution='text = "By test authors"')
    p.stage(tier="nc")
    assert verify.verify(p.out, catalog=Catalog("nc"))[0]["ok"]
    args = {"create_repo": True, "approve": lambda _: True}
    release.publish(p.out, catalog=Catalog("nc"), dry_run=True, **args)
    assert hub.calls == []
    plan = release.publish(p.out, catalog=Catalog("nc"), **args)
    repo = REPOS["nc"]
    assert hub.calls[:2] == [("create", repo, True), ("gate", repo, "auto")]
    assert hub.calls[2] == ("commit", repo, "initial", set(plan["paths"]) | {"README.md"})
    assert hub.calls[3] == ("tag", repo, plan["release"])
    materialized = resolve(f"hf://{repo}/{ID}@1.0.0", strict=True)
    assert materialized.tier == "nc" and materialized.release == plan["release"]
    assert (materialized.path / "model.xml").read_text() == XML
