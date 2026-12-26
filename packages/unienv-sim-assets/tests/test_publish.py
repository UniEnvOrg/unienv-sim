"""A4 acceptance: no network writes and no simulator startups."""
from contextlib import contextmanager
from hashlib import sha256
import io
import json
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
from unienv_sim_assets.licenses import LicensePolicyError
from unienv_sim_assets.ref import Version
from unienv_sim_assets.publish import checks, frame_sheet, ovrtx, parity, release, stage, verify
from unienv_sim_assets.publish.catalog import Catalog
from unienv_sim_assets.publish.common import FRAME_SHEET, LOADED_REPORT, REPORT, REPOS, SIDECAR, VERIFY_REPORT_SCHEMA, exact, write
from unienv_sim_assets.publish.pack import LIMIT, pack_tree, partition, record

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
                      "checks": {"native_build": {"passed": 1}, "joints": {"passed": 1}},
                      "evidence": {"asset_selection": {f"{b}:physics": {"source_key": "*"}}}} for b in parity.BACKENDS]

    def run(self, tree, output, *, backends=(), host_env=(), ovphysx_smoke=False):
        payload = {"schema": 1, "reports": [dict(r) for r in self.rows if r["backend"] in backends]}
        if payload["reports"] and (tree / "composition.json").is_file():
            from unienv_sim.assets import Asset

            asset = Asset.load(tree)
            for row in payload["reports"]:
                evidence = row["evidence"]
                if "part_selections" not in evidence and "realization" not in evidence:
                    # Generic fake rows select canonical parts. Synthetic-native
                    # rows below retain exactly what the real hook emitted.
                    row["evidence"] = {**evidence, "part_selections": [
                        {"part": list(path), "source_key": "*", "different": False, "links": links}
                        for path, links in parity._recipe_links(asset, {link.name: link.name for link in asset.ir.links})]}
        write(output, payload)
        return payload

    def author(self, *, id=ID, kind="object", xml=XML, version="0.1.0", license="MIT", name="model.xml",
               extra="", attribution="", sources=None, file_extra=""):
        root = self.library / id
        root.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(xml)
        version_line = f'version = "{version}"\n' if version is not None else ""
        (root / "package.toml").write_text(f'''id = "{id}"
{version_line}kind = "{kind}"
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
        kwargs.setdefault('backends', parity.BACKENDS)  # Exercise the full diagnostic policy in existing fixtures.
        kwargs.setdefault('ovrtx_store', self.base / 'renders')
        return verify.verify(path or self.out, catalog=self.catalog(tier), library=self.library, **kwargs)

    def publish(self, path=None, tier="public", **kwargs):
        return release.publish(path or self.out, catalog=self.catalog(tier), approve=lambda _: True, **kwargs)


@pytest.fixture
def project(tmp_path, monkeypatch):
    prj = Project(tmp_path)
    monkeypatch.setattr(parity, "run", prj.run)
    monkeypatch.setattr(parity, "run_hold", lambda *args, **kwargs: dict(
        passed=True, articulated=False, depth_m=0., lost=False, late_motion_m=0., tip_deg=0.))
    # Acceptance uses a synthetic card artifact, not a simulator startup.
    stock_bind = ovrtx.bind

    def fake_render(render_store, envelope, sidecar, catalog, work, *, asset=None):
        if getattr(prj, "auto_render", True):
            _write_ovrtx(render_store, ovrtx.render_key(sidecar, catalog, work))
        return stock_bind(render_store, envelope, sidecar, catalog, work, asset=asset)

    monkeypatch.setattr(ovrtx, 'bind', fake_render)
    return prj


def _write_ovrtx(root, key):
    from PIL import Image

    folder = Path(root) / key / ovrtx.ROUTE / 'epoch-3/env-test'
    folder.mkdir(parents=True, exist_ok=True)
    image = Image.new('RGB', (2, 2))
    image.putpixel((0, 0), (255, 0, 0))
    image.save(folder / 'still.webp', lossless=True)
    write(folder / 'still.json', {'content_hash': key, 'renderer': ovrtx.ROUTE, 'physics': ovrtx.PHYSICS,
                                  'frames': 1, 'resolution': [2, 2]})
    return folder / 'still.webp'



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
    assert main(["verify", str(p.out), "--backends", "all", "--ovrtx-store", str(p.base / "renders"), *target]) == 0
    assert main(["publish", str(p.out), "--dry-run", *target]) == 0
    assert not p.target.exists()
    monkeypatch.setattr("builtins.input", lambda _: "no")
    assert main(["publish", str(p.out), *target]) == 1
    assert not p.target.exists()
    monkeypatch.setattr("builtins.input", lambda _: "yes")
    assert main(["publish", str(p.out), *target]) == 0
    version = p.target / "packages" / ID / "0.1.0"
    assert {f.name for f in version.iterdir()} == {"sidecar.json", "package.zip"}
    sidecar = store.read_json(version / "sidecar.json")
    report = store.read_json(p.out / ID / "0.1.0/verify-report.json")
    assert report["ok"] and report["digest"] == sidecar["digest"]
    assert report["parity"] == sidecar["parity"]
    assert sidecar["file_licenses"]["model.xml"] == "MIT"
    assert set(sidecar["parity"]) == set(parity.BACKENDS)
    assert all(row["variant"] == "*" for row in sidecar["parity"].values())
    assert main(["publish", str(p.out), *target]) == 1
    before = {f.name: f.read_bytes() for f in version.iterdir()}
    assert main(["yank", f"{ID}@0.1.0", "--reason", "superseded", *target]) == 0
    index = store.read_json(p.target / "index.json")
    assert index["packages"][ID]["0.1.0"]["yanked"]["reason"] == "superseded"
    assert before == {f.name: f.read_bytes() for f in version.iterdir()}


def test_reduced_release_needs_ovrtx_and_measures_both_by_default(project, monkeypatch):
    p = project
    p.author()
    envelope, = p.stage()
    measured = []

    def run(tree, output, *, backends=(), host_env=(), ovphysx_smoke=False):
        if backends:
            assert ovphysx_smoke
            measured.extend(backends)
        return p.run(tree, output, backends=backends, host_env=host_env)

    monkeypatch.setattr(parity, 'run', run)
    target = ['--target', p.uri]
    assert main(['verify', str(p.out), *target]) == 0
    assert measured == list(parity.RELEASE_BACKENDS)
    report = store.read_json(envelope / REPORT)
    assert report['gates']['G7']['status'] == 'deferred' and report['g7_pending_ovrtx'] is True
    assert {b for b, r in report['parity'].items() if r == parity.not_verified()} == set(parity.BACKENDS) - set(measured)
    with pytest.raises(ValueError, match='OVRTX still'):
        p.publish(dry_run=True)
    assert main(['verify', str(p.out), '--ovrtx-store', str(p.base / 'renders'), *target]) == 0
    plan = p.publish(dry_run=True)
    assert plan['g7_cells'][ID]['mjx'] == {'mode': 'not_verified'}
    (envelope / ovrtx.STILL).write_bytes(b'not the verified frame')
    with pytest.raises(ValueError, match='changed bound OVRTX evidence'):
        p.publish(dry_run=True)


def test_ovrtx_store_binding_checks_digest_and_part_closure(tmp_path):
    class Catalog:
        def locate(self, ref, work):
            return None, {'digest': 'sha256:' + ref, 'parts': {}}

    sidecar = {'digest': 'sha256:' + 'a' * 64, 'parts': {'arm': 'b' * 64}}
    catalog = Catalog()
    key = sha256(json.dumps(['a' * 64, 'b' * 64]).encode()).hexdigest()
    store_root = tmp_path / 'renders'
    image = _write_ovrtx(store_root, key)
    envelope = tmp_path / 'envelope'
    (envelope / 'reports').mkdir(parents=True)
    inputs = ovrtx.bind(store_root, envelope, sidecar, catalog, tmp_path)
    ovrtx.check(envelope, sidecar, inputs, catalog)
    with pytest.raises(ValueError, match='render key'):
        ovrtx.check(envelope, {**sidecar, 'parts': {'arm': 'c' * 64}}, inputs, catalog)
    metadata = store.read_json(image.with_suffix('.json'))
    write(image.with_suffix('.json'), {**metadata, 'content_hash': '0' * 64})
    with pytest.raises(ValueError, match='render key'):
        ovrtx.bind(store_root, envelope, sidecar, catalog, tmp_path)


def test_ovphysx_ovrtx_binds_only_the_loaded_renderer_and_physics_pair(tmp_path):
    key = 'a' * 64
    sidecar = {'digest': 'sha256:' + key, 'parts': {}}
    root = tmp_path / 'store'
    image = _write_ovrtx(root, key)
    new_route = root / key / ovrtx.OVPHYSX_ROUTE
    folder = new_route / f'epoch-{ovrtx.OVPHYSX_EPOCH}/env-test'
    folder.parent.mkdir(parents=True)
    image.parent.rename(folder)
    image = folder / image.name
    metadata = image.with_suffix('.json')
    newton = store.read_json(metadata)
    envelope = tmp_path / 'envelope'
    (envelope / 'reports').mkdir(parents=True)

    with pytest.raises(ValueError, match='render key and route'):
        ovrtx.bind(root, envelope, sidecar, None, tmp_path)  # Newton files moved under the OvPhysX directory

    loaded = {**newton, 'renderer': ovrtx.OVPHYSX_ROUTE, 'physics': 'ovphysx',
              'render_mode': 'loaded', 'physics_realized': True, 'render_api': 'ovrtx',
              'render_epoch': ovrtx.OVPHYSX_EPOCH}
    for broken in ({**newton, 'renderer': ovrtx.OVPHYSX_ROUTE, 'physics': 'ovphysx'},
                   {**loaded, 'physics': ovrtx.PHYSICS}, {**loaded, 'render_api': 'warp'},
                   {**loaded, 'physics_realized': False}, {**loaded, 'render_mode': 'visual-only'},
                   {**loaded, 'loaded_route_refusal': {}}, {**loaded, 'frames': 2}):
        write(metadata, broken)
        with pytest.raises(ValueError, match='OVRTX'):
            ovrtx.bind(root, envelope, sidecar, None, tmp_path)

    write(metadata, loaded)
    inputs = ovrtx.bind(root, envelope, sidecar, None, tmp_path)
    assert store.read_json(envelope / ovrtx.METADATA) == loaded
    ovrtx.check(envelope, sidecar, inputs, None)
    tampered = envelope / ovrtx.METADATA
    write(tampered, {**loaded, 'physics': ovrtx.PHYSICS})
    # Reopening rejects even a newly hashed incorrect renderer/backend pairing.
    with pytest.raises(ValueError, match='render key and route'):
        ovrtx.check(envelope, sidecar, {**inputs, ovrtx.METADATA: record(tampered)}, None)


@pytest.mark.parametrize("stamp", ({"options": "custom"}, {"physics_options_sha256": "a" * 64},
                                   {"physics_options": {}}))
def test_g7_refuses_custom_parity_even_if_all_measurements_pass(project, stamp):
    project.author()
    project.stage()
    project.rows[0].update(stamp)
    report, = project.verify()
    assert report["gates"]["G7"]["status"] == "failed"
    assert "custom physics options" in report["gates"]["G7"]["detail"]
    with pytest.raises(ValueError, match="gates must pass"):
        project.publish(dry_run=True)


def test_g7_refuses_in_memory_recipe_even_if_all_measurements_pass(project):
    project.author()
    project.stage()
    row = next(r for r in project.rows if r["backend"] == "isaaclab-newton")
    row["evidence"]["transient_oracle"] = {"canonical_sources": [
        {"part": [], "graft_usd": {}},
        {"part": [], "recipe": {"<in-memory>": "a" * 64}, "recipe_source": "in_memory"},
    ]}
    report, = project.verify()
    assert report["gates"]["G7"]["status"] == "failed"
    assert "in-memory recipe" in report["gates"]["G7"]["detail"]
    with pytest.raises(ValueError, match="gates must pass"):
        project.publish(dry_run=True)
    assert not parity.has_release_pass({r["backend"]: dict(r, admissible=True) for r in project.rows})


def test_historical_loaded_parity_reports_are_readable(tmp_path):
    report = {"reports": [{"backend": "isaaclab", "status": "incomplete",
                            "evidence": {"physx_repx": {"shapes": {}}}}]}
    path = tmp_path / "loaded.json"
    write(path, report)
    assert parity._collect(path, 0) == report
    assert "isaaclab" not in parity.BACKENDS


def test_g7_rejects_stamped_envelopes_and_never_reuses_stamped_rows(project):
    path = project.base / "receipt.json"
    write(path, {"reports": project.rows, "options": "custom"})
    with pytest.raises(ValueError, match="custom physics options"):
        parity._collect(path, 0)
    parent = {"parity": {b: {"status": "passed", "admissible": True} for b in parity.BACKENDS}}
    catalog = SimpleNamespace(locate=lambda *args, **kwargs: (None, parent))
    args = ({"previous": "published", "descriptive_only": True}, catalog, project.base, parity.BACKENDS)
    assert verify._reusable_parent(*args) is parent
    parent["parity"]["mujoco"]["options"] = "custom"
    assert verify._reusable_parent(*args) is None


def test_deferred_g7_cannot_publish(project, monkeypatch):
    project.author()
    envelope, = project.stage()

    def unexpected_parity(*args, **kwargs):
        pytest.fail("--backends none must not start the parity runner")

    monkeypatch.setattr(parity, "run", unexpected_parity)
    assert main(["verify", str(project.out), "--backends", "none", "--target", project.uri]) == 0
    report = store.read_json(envelope / "verify-report.json")
    assert report["ok"] and not report["backends"] and not report["parity"]
    assert report["gates"]["G7"]["status"] == "deferred"
    assert report["gates"]["G13"]["status"] == "reported"
    assert all(row["status"] == "passed" for gate, row in report["gates"].items() if gate not in {"G7", "G13"})
    with pytest.raises(ValueError, match="G7 is deferred"):
        project.publish(dry_run=True)
    assert not project.target.exists()


@pytest.mark.parametrize("overshoot,passes", [(.0001, True), (.00011, False)])
def test_flange_overshoot_blocks_parity_and_preserves_evidence(project, overshoot, passes):
    id = "robots/parts/arms/test"
    xml = XML.replace("</body>", '<body name="tip"><joint name="slide" type="slide"/>'
                                '<geom size=".02" group="2" contype="0" conaffinity="0"/>'
                                f'<geom name="proxy" size="{.02 + overshoot}" group="3"/></body></body>')
    project.author(id=id, kind="arm", xml=xml, extra='[interface]\nrole="arm"\nframes.flange={link="tip"}\n')
    project.stage(id)
    report, = project.verify()
    gate = report["gates"]["G14"]
    assert gate["status"] == ("passed" if passes else "failed")
    row, = gate["evidence"]["colliders"]
    assert row["geom"] == "proxy" and row["overshoot_m"] == pytest.approx(overshoot)
    assert report["ok"] == passes
    assert (report["gates"]["G7"]["status"] == "passed") == passes


def test_staged_controller_defaults_are_hashed(project):
    id = "robots/parts/arms/test"
    xml = (XML.replace("</body>", '<body name="tip"><joint name="slide" type="slide"/>'
                                  '<geom size=".02" mass="1"/></body></body>'))
    base = '[interface]\nrole = "arm"\nframes = {flange = {link = "tip"}}\n'
    project.author(id=id, kind="arm", xml=xml, extra=base + '''[controllers.arm]
links = "flange"
joints = ["slide"]
max_joint_speed = 0.2
''')
    first, = project.stage(id)
    from unienv_sim.assets import Asset
    from unienv_sim_assets.spec import read_lock

    assert Asset.load(first / "tree").ir.controllers["arm"]["max_joint_speed"] == .2
    source = project.library / id / "package.toml"
    source.write_text(source.read_text().replace("0.2", "0.3"))
    second, = project.stage(id, out=project.base / "second")
    assert Asset.load(second / "tree").ir.controllers["arm"]["max_joint_speed"] == .3
    a, b = (read_lock(path / "package.lock.json") for path in (first, second))
    assert a.files["model.xml"] == b.files["model.xml"]
    assert a.files["manifest.json"] != b.files["manifest.json"] and a.digest != b.digest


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
        kwargs["version"] = "0.2.0"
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
parts = {{ part = "{ID}@^0.1" }}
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
    row.update(status="failed", items=[{"check": "native_build", "status": "failed", "cause": cause,
                                        "detail": "runner recorded a build refusal"}], **fields)


@pytest.mark.parametrize("extra,ok", [(None, True), ("failed", False), ("unavailable", False), ("kinematics", False)])
def test_g7_physx_observation_gap(project, extra, ok):
    p = project
    p.author()
    for row in p.rows:
        if row["backend"] != "ovphysx":
            continue
        row.update(status="incomplete", checks={"native_build": {"passed": 1}, "inertia.mass": {"passed": 1},
                                                "collision_geometry": {"unavailable": 1}, "collision_filter": {"unavailable": 1}}, items=[
            {"check": "collision_geometry", "status": "unavailable", "cause": "coverage",
             "detail": "PhysX tensor view does not expose cooked hulls", "ledger_key": "asset_parity.cooked_collision_readback"},
            {"check": "collision_filter", "status": "unavailable", "cause": "coverage",
             "detail": "PhysX tensor view does not expose per-pair cooked filter state",
             "ledger_key": "asset_parity.cooked_collision_readback"},
        ])
        if extra == "kinematics":
            row["items"].append({"check": "kinematics", "status": "unavailable", "cause": "coverage",
                                 "detail": "backend does not expose loaded link poses"})
        elif extra:
            row["items"].append({"check": "actuator_response", "status": extra,
                                 "cause": "unexplained" if extra == "failed" else "coverage"})
    envelope, = p.stage()
    report, = p.verify()
    assert report["ok"] is ok
    row = report["parity"]["ovphysx"]
    assert row["admissible"] is ok
    assert row["status"] == ("passed" if ok else "incomplete")
    if ok:
        assert row["cause"] is None
        assert row["inspection_notes"] == [{k: i[k] for k in ("check", "detail", "ledger_key")}
                                            for i in row["evidence"]["items"]]
    else:
        assert "inspection_notes" not in row
    if ok:
        assert p.publish(dry_run=True)["packages"][0]["parity"]["ovphysx"] == report["parity"]["ovphysx"]
        assert LOADED_REPORT in report["inputs"]
        # Even if normalized metadata remains unchanged, the raw checks must
        # support the pass when the publisher reopens the matrix.
        path = envelope / LOADED_REPORT
        raw = store.read_json(path)
        ov = next(row for row in raw["reports"] if row["backend"] == "ovphysx")
        ov["checks"]["kinematics"] = {"unavailable": 1}
        write(path, raw)
        report["inputs"][LOADED_REPORT] = record(path)
        write(envelope / REPORT, report)
        with pytest.raises(ValueError, match="Raw and normalized parity rows disagree"):
            p.publish(dry_run=True)
    else:
        with pytest.raises(ValueError, match="All verification gates must pass"):
            p.publish(dry_run=True)


@pytest.mark.parametrize("backend,scenario", [
    ("genesis", "matched"), ("isaaclab-newton", "matched"), ("genesis", "wrong_backend"),
    ("genesis", "wrong_check"), ("genesis", "missing_reference"), ("genesis", "unknown_reference"),
    ("genesis", "bad_scope"), ("genesis", "no_native_build"), ("genesis", "no_response"),
    ("genesis", "failed_response"), ("genesis", "approximated_response"),
    ("genesis", "extra_gap"), ("genesis", "unreported_gap"), ("genesis", "no_other_pass"),
    ("genesis", "one_of_two"), ("genesis", "one_skipped"), ("genesis", "extra_response"),
    ("genesis", "empty_items_as_only_pass"),
])
def test_g7_upstream_impedance_requires_scoped_ledger_and_measured_response(project, backend, scenario):
    project.author(xml="""<mujoco model="two_drive"><worldbody><body name="base">
      <body name="a"><joint name="a"/><geom size=".01"/></body>
      <body name="b"><joint name="b"/><geom size=".01"/></body>
      </body></worldbody><actuator><motor joint="a"/><motor joint="b"/></actuator></mujoco>""")
    row = next(row for row in project.rows if row["backend"] == backend)
    gap = dict(check="actuator_response.impedance", subject="asset", status="unavailable",
               cause="upstream_observation_unavailable", coverage="documented_limitation",
               limitation=f"docs/backends/upstream/{backend}.yaml:asset_parity.live_constraint_rows")
    checks = {"native_build": {"passed": 1}, "actuator_response": {"passed": 2}, gap["check"]: {"unavailable": 1}}
    row.update(status="passed_with_documented_gaps", items=[gap], checks=checks)
    if scenario == "wrong_backend":
        gap["limitation"] = gap["limitation"].replace("/genesis.yaml:", "/isaaclab-newton.yaml:")
    if scenario == "wrong_check":
        checks["collision_filter"] = checks.pop(gap["check"])
        gap["check"] = "collision_filter"
    if scenario == "missing_reference":
        gap.pop("limitation")
    if scenario == "unknown_reference":
        gap["limitation"] += "_unregistered"
    if scenario == "bad_scope":
        gap["limitation"] = f"docs/backends/upstream/{backend}.yaml:asset_parity.collision_pair_readback"
    if scenario == "no_native_build":
        checks.pop("native_build")
    if scenario == "no_response":
        checks.pop("actuator_response")
    if scenario in {"failed_response", "approximated_response"}:
        status = scenario.split("_")[0]
        checks["actuator_response"][status] = 1
        row["items"].append(dict(check="actuator_response", subject="drive", status=status, cause="unexplained"))
    if scenario in {"extra_gap", "unreported_gap"}:
        checks[gap["check"]]["unavailable"] = 2
        if scenario == "extra_gap":
            row["items"].append({**gap, "subject": "other", "limitation": "not in the ledger"})
    if scenario in {"one_of_two", "one_skipped"}:
        checks["actuator_response"]["passed"] = 1
    if scenario == "one_skipped":
        checks["actuator_response"]["skipped"] = 1
        row["items"].append(dict(check="actuator_response", subject="b", status="skipped"))
    if scenario == "extra_response":
        checks["actuator_response"]["passed"] = 3
    if scenario == "empty_items_as_only_pass":
        row.update(items=[], checks={})
    if scenario in {"no_other_pass", "empty_items_as_only_pass"}:
        for other in project.rows:
            if other is not row:
                fail(other, "upstream_limitation", upstream="https://example.org/unit-test")
    project.stage()
    report, = project.verify()
    observed = report["parity"][row["backend"]]
    if scenario in {"matched", "no_other_pass"}:
        assert observed["admissible"] and observed["status"] == "passed" and observed["cause"] is None
        assert [n["ledger_key"] for n in observed["inspection_notes"]] == ["asset_parity.live_constraint_rows"]
        assert observed["evidence"]["items"] == [gap]
        assert observed["evidence"]["documented_coverage"] == {"raw_status": row["status"], "checks": checks}
    else:
        assert not observed["admissible"]
    assert report["ok"] == (scenario == "matched")
    if scenario in {"no_other_pass", "empty_items_as_only_pass"}:
        assert "No backend passed loaded parity" in report["gates"]["G7"]["detail"]


@pytest.mark.parametrize("scenario", ["matched", "wrong_value", "missing_witness", "missing_drive", "failed_drive",
                                      "generated", "unchecked", "extra_gap", "no_other_pass", "both_sides", "missing_pin",
                                      "wrong_pin", "wrong_route_marker", "wrong_key", "wrong_part_key", "supplied_spoof"])
def test_g7_newton_referenced_equality_is_pass_with_inspection_notes(project, monkeypatch, scenario):
    from copy import deepcopy

    from unienv_sim.assets import Asset
    from unienv_sim.assets._soft_equality_probe import REFERENCED_EQ, REFERENCED_SIGNATURE, pinned_referenced_signature
    from unienv_sim.assets.composition import Composition

    p = project
    arm, robot = "robots/parts/arms/test", "robots/assembled/test"
    part = p.author(id=arm, kind="arm", xml="""<mujoco><worldbody><body name="base"><geom size=".1"/>
      <body name="left"><joint name="left"/><geom size=".01"/></body>
      <body name="right"><joint name="right"/><geom size=".01"/></body></body>
      </worldbody><equality><joint joint1="right" joint2="left" solref=".005 1"/></equality>
      <actuator><motor joint="left"/></actuator></mujoco>""", extra="""[interface]
role = "arm"
frames.flange = { link = "base", pose = [0, 0, 0, 1, 0, 0, 0] }
""")
    recipe = f"""[composition]
root = "arm"
parts = {{ arm = "{arm}@0.1.0" }}
mounts = []
"""
    if scenario == "supplied_spoof":
        pytest.importorskip("pxr")
        (part / "manifest.json").write_text('{"sources":{"*":"model.xml"},"interface":{"role":"arm","frames":{"flange":{"link":"base"}}}}')
        asset = Asset.compose(Composition("arm", {"arm": Asset.load(part)}, ()), name="test")
        usd = asset.export("usd", p.base / "supplied", role="physics").path
        p.author(id=robot, kind="assembled", name="asset.usda", xml=usd.read_text(),
                 sources='"*" = "asset.usda"', extra=recipe)
    else:
        p.author(id=robot, kind="assembled", sources="", extra=recipe)
    p.stage(arm, robot)
    backend = "isaaclab-newton"

    def run(tree, output, *, backends=(), host_env=()):
        payload = p.run(tree, output, backends=backends, host_env=host_env)
        if backends and (tree / "composition.json").is_file():
            row = next(r for r in payload["reports"] if r["backend"] == backend)
            asset = Asset.load(tree)
            if scenario == "supplied_spoof":
                assert asset.handle(backend, "physics").composition.realization == "supplied"
            expected, sources = pinned_referenced_signature(asset, step=.002)
            evidence = row["evidence"]
            evidence.update(realization={"status": "passed", "differences": [], "native_differences": []},
                            transient_oracle={"mode": "hard_tangent", "solver": "SolverMuJoCo"})
            witness = evidence[REFERENCED_SIGNATURE] = {
                "canonical_sources": sources, "expected": expected, "actual": deepcopy(expected),
            }
            choice = {"source_key": "*", "target": "usd", "native": True, "path": None,
                      "decisions": [{"rule_id": "asset.composition.verbatim"}]}
            evidence["asset_selection"] = {f"{backend}:physics": choice}
            checks = {"native_build": {"passed": 1}, "actuator_response": {"passed": 1},
                      "equality_parameters": {"unavailable": 1}, "actuator_response.impedance": {"unavailable": 1},
                      REFERENCED_SIGNATURE: {"passed": 1}}
            items = [{"check": "equality_parameters", "status": "unavailable", "cause": "coverage", "ledger_key": REFERENCED_EQ},
                     {"check": "actuator_response.impedance", "status": "unavailable", "cause": "upstream_observation_unavailable",
                      "coverage": "documented_limitation", "limitation": f"docs/backends/upstream/{backend}.yaml:asset_parity.live_constraint_rows"}]
            row.update(status="incomplete", checks=checks, items=items)
            if scenario == "wrong_value":   # A claimed pass cannot hide changed tuning.
                witness["actual"]["#0"]["eq_solref"][0] = .02
            elif scenario == "both_sides":
                for rows in (witness["expected"], witness["actual"]):
                    rows["#0"].update(eq_solref=[.02, 1.], objects=["nonexistent_1", "nonexistent_2"])
            elif scenario == "missing_pin":
                del witness["canonical_sources"]
            elif scenario == "wrong_pin":
                witness["canonical_sources"][1]["files"]["model.xml"] = "0" * 64
            elif scenario == "wrong_route_marker":
                del choice["decisions"]
            elif scenario == "wrong_key":
                choice["source_key"] = "imaginary"
            elif scenario == "wrong_part_key":
                evidence["part_selections"][0]["source_key"] = None
            elif scenario == "missing_witness":
                del evidence[REFERENCED_SIGNATURE]
            elif scenario == "missing_drive":
                del checks["actuator_response"]
            elif scenario == "failed_drive":
                row["status"] = "failed"
                checks["actuator_response"] = {"failed": 1}
                items.append({"check": "actuator_response", "status": "failed", "cause": "unexplained"})
            elif scenario == "generated":
                evidence["asset_selection"][f"{backend}:physics"].update(native=False, path="asset.usdc")
            elif scenario == "unchecked":
                evidence["realization"]["status"] = "not_run"
            elif scenario == "extra_gap":
                checks["kinematics"] = {"unavailable": 1}
                items.append({"check": "kinematics", "status": "unavailable", "cause": "unexplained"})
            elif scenario == "no_other_pass":
                for other in payload["reports"]:
                    if other is not row:
                        fail(other, "upstream_limitation", upstream="https://example.org/unit-test")
            write(output, payload)
        return payload

    monkeypatch.setattr(parity, "run", run)
    report = next(row for row in p.verify() if row["id"] == robot)
    assert report["gates"]["G7"]["status"] in {"failed", "passed"}, report["gates"]
    observed = report["parity"][backend]
    if scenario == "supplied_spoof":
        assert report["gates"]["G7"]["detail"] == "isaaclab-newton: incomplete (unexplained) is not admissible"
    assert observed["admissible"] == (scenario in {"matched", "no_other_pass"})
    if observed["admissible"]:
        assert (observed["status"], observed["cause"]) == ("passed", None)
        assert [n["ledger_key"] for n in observed["inspection_notes"]] == [REFERENCED_EQ, "asset_parity.live_constraint_rows"]
    assert report["ok"] == (scenario == "matched"), report["gates"]["G7"]
    if scenario == "no_other_pass":
        assert "No backend passed loaded parity" in report["gates"]["G7"]["detail"]
    if scenario == "matched":
        # Re-evaluate exactly the same receipt against a new Catalog scratch
        # directory (the part paths in its composition.json will differ).
        saved_run = parity.run
        captured = {}

        def capture(tree, output, *, backends=(), host_env=()):
            payload = saved_run(tree, output, backends=backends, host_env=host_env)
            if backends and (tree / "composition.json").is_file():
                captured.update(tree=tree, receipt=deepcopy(payload))
            return payload

        monkeypatch.setattr(parity, "run", capture)
        assert next(row for row in p.verify() if row["id"] == robot)["ok"]

        def reuse(tree, output, *, backends=(), host_env=()):
            if backends and (tree / "composition.json").is_file():
                assert tree != captured["tree"]
                write(output, captured["receipt"])
                return captured["receipt"]
            return saved_run(tree, output, backends=backends, host_env=host_env)

        monkeypatch.setattr(parity, "run", reuse)
        assert next(row for row in p.verify() if row["id"] == robot)["ok"]


@pytest.mark.parametrize("scenario,ok", [("matched", True), ("no_control", False),
                                         ("wrong_subject", False), ("hold_failed", False), ("other_failure", False),
                                         ("false_control", False), ("no_travel", False), ("bad_gap", False),
                                         ("false_travel", False), ("no_real_pass", False)])
def test_g7_requires_measured_sustained_travel_for_unverified_loop_transient(project, scenario, ok):
    from unienv_sim.assets._closed_chain_probe import HOLD_SECONDS, TRANSIENT_CAUSE

    project.author(xml="""<mujoco model="loop"><worldbody><body name="base">
      <body name="left"><joint name="q1" type="slide"/><geom size=".01"/></body>
      <body name="right"><joint name="q2" type="slide"/><geom size=".01"/></body>
      </body></worldbody><equality><connect body1="left" body2="right" anchor="0 0 0"/>
      </equality><actuator><motor name="drive" joint="q1"/></actuator></mujoco>""")
    checks = {"native_build": {"passed": 1}, "closed_chain_sustained": {"passed": 1},
              "actuator_response": {"unavailable": 1}}
    item = dict(check="actuator_response", subject="drive", status="unavailable", cause=TRANSIENT_CAUSE,
                expected=[.1, .1], actual=[.1, .02])
    actual = project.rows[0]
    actual.update(status="incomplete", items=[item], checks=checks)
    evidence = actual["evidence"]
    subject = "other" if scenario == "wrong_subject" else "drive"
    evidence["closed_chain_sustained"] = {subject: dict(horizon_s=HOLD_SECONDS, status="passed",
        expected_travel=[.03, .03], native_travel=[.03, .03], max_point_gap_m=1e-6, max_affine_gap=0.)}
    if scenario != "no_control":
        evidence[TRANSIENT_CAUSE] = {"actuator_response": {"drive": dict(matched_control="rk4",
            expected=item["expected"], observed=item["actual"], controls={"loaded": item["actual"], "rk4": item["expected"]})}}
    if scenario == "hold_failed":
        checks["closed_chain_sustained"] = {"failed": 1}
    if scenario == "false_control":
        evidence[TRANSIENT_CAUSE]["actuator_response"]["drive"]["controls"] = {"loaded": [99., 99.], "rk4": [99., 99.]}
    if scenario == "no_travel":
        evidence["closed_chain_sustained"][subject] = dict(horizon_s=HOLD_SECONDS, status="passed")
    if scenario == "bad_gap":
        evidence["closed_chain_sustained"][subject]["max_point_gap_m"] = .0002
    if scenario == "false_travel":
        evidence["closed_chain_sustained"][subject]["native_travel"] = [99., 99.]
    if scenario == "no_real_pass":
        from copy import deepcopy

        for other in project.rows[1:]:
            other.update(status="incomplete", items=deepcopy(actual["items"]), checks=deepcopy(checks))
            other["evidence"].update({k: deepcopy(v) for k, v in evidence.items() if k != "asset_selection"})
    if scenario == "other_failure":
        actual["items"].append(dict(check="inertia.mass", status="failed", cause="unexplained"))
    project.stage()
    report, = project.verify()
    row = report["parity"][actual["backend"]]
    assert report["ok"] is ok and row["admissible"] is (ok or scenario == "no_real_pass")
    assert row["status"] == "incomplete"
    if scenario == "no_real_pass":
        assert all(r["admissible"] for r in report["parity"].values())
        assert "No backend passed loaded parity" in report["gates"]["G7"]["detail"]


@pytest.mark.parametrize("scenario,ok", [("nowhere", False), ("unexplained", False), ("triaged", True),
                                         ("nonrigid", True), ("give_up", True), ("give_up_without_attempts", False),
                                         ("variant_without_provenance", False), ("timeout", False),
                                         ("legacy_rule", True), ("item_rules", True), ("item_missing", False),
                                         ("item_duplicate", False), ("item_no_reference", False),
                                         ("item_asset_defect", False), ("item_timeout", False), ("item_no_pass", False),
                                         ("item_ambiguous", False), ("item_row_defect", False), ("item_missing_cause", False),
                                         ("item_missing_report_item", False), ("item_missing_counters", False),
                                         ("item_missing_unavailable", False), ("item_missing_incomplete", False)])
def test_g7_backend_rule(project, monkeypatch, scenario, ok):
    p = project
    kwargs = {}
    if scenario == "variant_without_provenance":
        kwargs.update(name="model.urdf", xml=_box_urdf(.04), sources='"*" = "model.urdf"\nmjx = "variant.urdf"',
                      file_extra='"variant.urdf" = "repo:variant.urdf"')
        source = p.library / ID
        source.mkdir(parents=True)
        (source / "variant.urdf").write_text(_box_urdf(.0404))
        p.rows[2]["evidence"]["asset_selection"]["mjx:physics"]["source_key"] = "mjx"
    elif scenario == "nowhere":
        for row in p.rows:
            fail(row)
    elif scenario == "triaged":
        fail(p.rows[2], "upstream", reference="https://github.com/example/project/issues/42")
        fail(p.rows[3], "adapter_refusal", tracking="https://github.com/example/adapter/issues/23")
    elif scenario == "nonrigid":
        monkeypatch.setattr(checks, "physics_class", lambda asset: "nonrigid")
        for row in p.rows:
            if row["backend"] not in parity.RELEASE_BACKENDS:
                fail(row)
    elif scenario.startswith("give_up"):
        p.rows[2].update(status="gave_up", give_up={"reason": {"kind": "unknown", "detail": "no viable hull"},
                            "attempts": [] if scenario.endswith("without_attempts") else [{"remedy": "convex hull", "backend": "mjx",
                            "variant": "mjx", "params": {}, "result": "did not fit", "evidence": {"reference": "test/42"}}], "hours": 1.5})
    elif scenario == "timeout":
        fail(p.rows[2], "worker_timeout")
    elif scenario == "legacy_rule":
        fail(p.rows[2])
        kwargs["extra"] = '''[parity.triage.mjx]
check = "native_build"
cause = "upstream"
reference = "issue.md"
'''
    elif scenario.startswith("item_"):
        fail(p.rows[2])
        p.rows[2]["items"] = [
            {"check": "closed_chain_sustained", "subject": subject, "status": "failed", "cause": "unexplained"}
            for subject in ("asset", "gripper")
        ]
        first = '{check = "closed_chain_sustained", subject = "asset", cause = "upstream", reference = "asset-repro.md"}'
        second = '{check = "closed_chain_sustained", subject = "gripper", cause = "upstream", reference = "gripper-repro.md"}'
        if scenario == "item_missing":
            second = second.replace('subject = "gripper"', 'subject = "different_gripper"')
        elif scenario == "item_duplicate":
            second = first
        elif scenario == "item_no_reference":
            second = second.replace(', reference = "gripper-repro.md"', '')
        elif scenario in ("item_asset_defect", "item_timeout"):
            p.rows[2]["items"][1]["cause"] = "asset_defect" if scenario == "item_asset_defect" else "worker_timeout"
        elif scenario == "item_ambiguous":
            p.rows[2]["items"].append({**p.rows[2]["items"][1], "detail": "sampled at another configuration"})
        elif scenario == "item_row_defect":
            p.rows[2]["cause"] = "asset_defect"
        elif scenario == "item_missing_cause":
            del p.rows[2]["items"][1]["cause"]
            p.rows[2]["cause"] = "unexplained"
        if scenario != "item_missing_counters":
            p.rows[2]["checks"] = {"closed_chain_sustained": {"failed": len(p.rows[2]["items"])}}
        if scenario == "item_missing_report_item":
            p.rows[2]["items"].pop()
        elif scenario in ("item_missing_unavailable", "item_missing_incomplete"):
            p.rows[2]["checks"]["physics_timestep"] = {scenario.rsplit("_", 1)[1]: 1}
        rule = f"items = [{first}, {second}]"
        kwargs["extra"] = f"[parity.triage.mjx]\n{rule}\n"
        if scenario == "item_no_pass":
            for row in p.rows:
                row.update(status="failed", items=p.rows[2]["items"], checks=p.rows[2]["checks"])
            kwargs["extra"] = "\n".join(f"[parity.triage.{b}]\n{rule}" for b in parity.BACKENDS)
    else:
        fail(p.rows[2])
    p.author(**kwargs)
    envelope, = p.stage()
    if scenario.startswith("give_up"):
        sidecar = store.read_json(envelope / SIDECAR)
        p.rows[2]["package"] = {key: sidecar[key] for key in ("id", "version", "digest")}
        p.rows[2]["evidence"] = {}
        p.rows[2].pop("checks", None)
    report, = p.verify()
    assert report["ok"] is ok, report["gates"]
    invalid = {"item_duplicate": "duplicate parity triage item", "item_no_reference": "requires an upstream reference"}
    if scenario in invalid:
        assert invalid[scenario] in report["gates"]["G7"]["detail"]
        return
    assert len(report["parity"]) == len(parity.BACKENDS)
    assert all("variant" in row for row in report["parity"].values())
    if scenario == "nonrigid":
        assert report["parity"]["mjx"]["cause"] == "unexplained"
    if scenario == "variant_without_provenance":
        assert "without variant provenance" in report["gates"]["G7"]["detail"]
    if scenario == "item_rules":
        result = report["parity"]["mjx"]
        assert result["status"] == "failed" and result["cause"] == "upstream" and result["admissible"]
        assert result["evidence"]["items"] == p.rows[2]["items"]
        assert [rule["reference"] for rule in result["evidence"]["item_triage"]] == ["asset-repro.md", "gripper-repro.md"]
    if scenario == "item_no_pass":
        assert all(r["admissible"] and r["status"] == "failed" for r in report["parity"].values())
        assert "No backend passed loaded parity" in report["gates"]["G7"]["detail"]


@pytest.mark.parametrize("scenario", ["valid", "no_binding", "wrong_id", "wrong_version", "restaged",
                                     "measured_failure", "duplicate", "claims_measurement", "missing",
                                     "resource_budget", "worker_interrupted"])
def test_g7_authored_give_up_is_bound_and_does_not_hide_loaded_rows(project, scenario):
    p = project
    triage = '''[parity.triage.mjx]
status = "gave_up"
give_up.reason = {kind = "upstream", detail = "No supported hull fit", reference = "local-repro.py"}
give_up.attempts = [{remedy = "hull fit", variant = "mjx", params = {}, result = "out of budget", evidence = {peak_rss_bytes = 23000000000}}]
'''
    p.author(extra=triage)
    envelope, = p.stage()
    sidecar = store.read_json(envelope / SIDECAR)
    package = {key: sidecar[key] for key in ("id", "version", "digest")}
    admin = {"backend": "mjx", "status": "gave_up", "cause": "upstream", "evidence": {}, "items": [], "package": package}
    index = next(i for i, row in enumerate(p.rows) if row["backend"] == "mjx")
    if scenario in {"measured_failure", "duplicate"}:
        fail(p.rows[index], "asset_defect")
        if scenario == "duplicate":
            p.rows.insert(index, admin)  # A failure must not be masked even when the administrative row comes first.
    elif scenario in {"resource_budget", "worker_interrupted"}:
        p.rows[index].update(status="incomplete", cause=scenario)
    elif scenario == "missing":
        del p.rows[index]
    else:
        p.rows[index] = admin
        if scenario == "no_binding":
            del admin["package"]
        elif scenario == "wrong_id":
            package["id"] = "objects/ycb/other"
        elif scenario == "wrong_version":
            package["version"] = "0.2.0"
        elif scenario == "restaged":
            p.author(xml=XML.replace('size=".02 .02 .02"', 'size=".03 .02 .02"'), extra=triage)
            envelope, = p.stage(out=p.base / "restaged")
            assert store.read_json(envelope / SIDECAR)["digest"] != package["digest"]
        elif scenario == "claims_measurement":
            fail(admin, "asset_defect")
            admin.update(status="gave_up", cause="upstream")

    report, = p.verify(envelope)
    assert report["ok"] is (scenario == "valid"), report["gates"]
    detail = report["gates"]["G7"].get("detail", "")
    if scenario == "missing":
        assert "mjx" not in report["parity"] and "Missing loaded parity rows for mjx" in detail
        return
    row = report["parity"]["mjx"]
    assert row["admissible"] is (scenario == "valid")
    if scenario in {"measured_failure", "duplicate"}:
        assert (row["status"], row["cause"], row["give_up"]) == ("failed", "asset_defect", None)
    elif scenario in {"resource_budget", "worker_interrupted"}:
        assert (row["status"], row["cause"]) == ("incomplete", scenario)
    elif scenario in {"no_binding", "wrong_id", "wrong_version", "restaged"}:
        assert "must match the staged package id, version and digest" in detail
    elif scenario == "claims_measurement":
        assert "must not contain loaded measurements" in detail
    else:
        assert row["status"] == "gave_up" and row["evidence"]["package"] == package
        attempt, = row["give_up"]["attempts"]
        assert "backend" not in attempt  # Legacy no-flag triage inherits the digested table key.
        assert attempt["evidence"]["peak_rss_bytes"] == 23000000000
        assert p.publish(envelope, dry_run=True)["packages"][0]["parity"]["mjx"] == row


def _disposition(envelope):
    sidecar = store.read_json(envelope / SIDECAR)
    return {"backend": "mjx", "status": "gave_up", "cause": "upstream", "items": [],
            "package": {key: sidecar[key] for key in ("id", "version", "digest")},
            "evidence": {"kind": "authored_disposition", "native_measurement": False},
            "give_up": {"reason": {"kind": "upstream", "detail": "Cold compile crossed the RSS guard",
                                    "reference": "repro.md"},
                        "attempts": [{"remedy": "Bound the audit compile", "backend": "mjx", "variant": "JAX, bounded audit", "params": {},
                                      "result": "Step compile still exceeded the guard",
                                      "evidence": {"peak_rss_bytes": 23613886464}}]}}


@pytest.mark.parametrize('backend,reason_kind,inspection', [('mujoco', 'upstream', False),
                                                           ('mujoco', 'unsupported_physics', False),
                                                           ('ovphysx', 'unsupported_physics', False),
                                                           ('mujoco', 'upstream', True)])
def test_reduced_release_one_disposition(project, monkeypatch, backend, reason_kind, inspection):
    p = project
    p.author()
    envelope, = p.stage()
    admin = _disposition(envelope)
    admin['backend'] = admin['give_up']['attempts'][0]['backend'] = backend
    detail = ('The backend cannot represent the spatial tendon cable' if reason_kind == 'unsupported_physics'
              else 'Native constraint drift exceeds the probe bound')
    reason = admin['give_up']['reason'] = {'kind': reason_kind, 'detail': detail, 'reference': 'native-repro.md'}
    if reason_kind == 'unsupported_physics':
        reason.update(feature='spatial tendon', elements=['cable'])
        invalid = {**admin, 'give_up': {**admin['give_up'], 'reason': {**reason, 'elements': ['other_cable']}}}
        with pytest.raises(ValueError, match='must name the feature and its source elements'):
            p.verify(backends=parity.RELEASE_BACKENDS, disposition_rows=[invalid])
    admin['give_up']['attempts'][0].update(remedy='Load pinned source', variant='canonical source', result=detail)
    if inspection:
        ov = next(row for row in p.rows if row['backend'] == 'ovphysx')
        ov.update(status='incomplete', items=[dict(check='collision_geometry', status='unavailable', cause='coverage',
                                                 ledger_key='asset_parity.cooked_collision_readback',
                                                 detail='PhysX tensor view does not expose cooked hulls')])
        ov['checks']['collision_geometry'] = {'unavailable': 1}
    calls = []

    def run(tree, output, *, backends=(), host_env=(), ovphysx_smoke=False):
        if backends:
            calls.extend(backends)
        return p.run(tree, output, backends=backends, host_env=host_env)

    monkeypatch.setattr(parity, 'run', run)
    options = {'backends': parity.RELEASE_BACKENDS, 'disposition_rows': [admin]}
    report, = p.verify(**options, ovrtx_store=None)
    assert report['ok'] and calls == [b for b in parity.RELEASE_BACKENDS if b != backend]
    assert report['parity'][backend]['admissible'] and report['parity'][backend]['status'] == 'gave_up'
    assert report['parity'][backend]['give_up']['reason']['detail'] == detail
    assert not report.get('g7_cells')
    assert report['gates']['G7']['status'] == 'deferred'
    with pytest.raises(ValueError, match='OVRTX still'):
        p.publish(dry_run=True)
    report, = p.verify(**options)
    assert report['gates']['G7']['status'] == 'passed'
    plan = p.publish(dry_run=True)
    assert plan['g7_cells'][ID][backend] == {'mode': 'disposition'}
    if inspection:
        observed = plan['packages'][0]['parity']['ovphysx']
        assert observed['status'] == 'passed' and observed['inspection_notes']


def test_reduced_release_both_dispositions_refused(project):
    p = project
    p.author()
    envelope, = p.stage()
    admins = []
    for backend in parity.RELEASE_BACKENDS:
        admin = _disposition(envelope)
        admin['backend'] = admin['give_up']['attempts'][0]['backend'] = backend
        admins.append(admin)
    with pytest.raises(ValueError, match='at least one measured backend'):
        p.verify(disposition_rows=admins, backends=parity.RELEASE_BACKENDS)

    report, = p.verify(disposition_rows=admins[:1], backends=parity.RELEASE_BACKENDS)
    # Even a matching report/sidecar and green gate status cannot override the pass rule.
    other = admins[1]['backend']
    report['parity'][other] = report['parity'][admins[0]['backend']]
    sidecar = store.read_json(envelope / SIDECAR)
    sidecar['parity'] = report['parity']
    write(envelope / SIDECAR, sidecar)
    report['inputs'][SIDECAR] = record(envelope / SIDECAR)
    write(envelope / REPORT, report)
    with pytest.raises(ValueError, match='at least one measured pass'):
        p.publish(dry_run=True)


@pytest.mark.parametrize('reason', ['', '  ', 'failed', 'TODO.'])
def test_reduced_release_disposition_requires_specific_reason(project, reason):
    p = project
    p.author()
    envelope, = p.stage()
    admin = _disposition(envelope)
    admin['backend'] = admin['give_up']['attempts'][0]['backend'] = 'ovphysx'
    options = {'backends': parity.RELEASE_BACKENDS, 'disposition_rows': [admin]}
    assert p.verify(**options)[0]['ok']
    admin['give_up']['reason']['detail'] = reason
    with pytest.raises(ValueError, match='specific and non-empty'):
        p.verify(**options)
    path = envelope / LOADED_REPORT
    raw = store.read_json(path)
    raw['reports'] = [admin if row['backend'] == 'ovphysx' else row for row in raw['reports']]
    write(path, raw)
    report = store.read_json(envelope / REPORT)
    report['inputs'][LOADED_REPORT] = record(path)
    write(envelope / REPORT, report)
    with pytest.raises(ValueError, match='specific and non-empty'):
        p.publish(dry_run=True)


@pytest.mark.parametrize("scenario, error", [("valid", None), ("wrong_digest", "must match the staged package"),
                                             ("passed", "Expected one gave_up row"),
                                             ("wrong_backend", "same stock backend"),
                                             ("mixed_attempts", "same stock backend"),
                                             ("noncanonical_backend", "same stock backend"),
                                             ("variant", "requires a reason and evidenced attempts"),
                                             ("params", "requires a reason and evidenced attempts"),
                                             ("evidence", "requires a reason and evidenced attempts"),
                                             ("null_evidence", "requires a reason and evidenced attempts"),
                                             ("measured", "must not contain loaded measurements"),
                                             ("duplicate", "Repeated disposition")])
def test_cli_disposition_row(project, monkeypatch, capsys, scenario, error):
    p = project
    p.author()
    envelope, = p.stage()
    admin = _disposition(envelope)
    if scenario == "wrong_digest":
        admin["package"]["digest"] = "sha256:" + "0" * 64
    elif scenario == "passed":
        admin["status"] = "passed"
    elif scenario == "wrong_backend":
        admin["backend"] = "mujoco"
    elif scenario in {"mixed_attempts", "noncanonical_backend"}:
        attempts = admin["give_up"]["attempts"]
        attempts.append({**attempts[0], "backend": "mujoco" if scenario == "mixed_attempts" else "mjx-jax"})
    elif scenario in {"variant", "params", "evidence"}:
        admin["give_up"]["attempts"][0][scenario] = True if scenario == "evidence" else None
    elif scenario == "null_evidence":
        admin["give_up"]["attempts"][0]["evidence"] = {"reference": None}
    elif scenario == "measured":
        admin["evidence"]["native_measurement"] = True
    calls = []

    def run(tree, output, *, backends=(), host_env=()):
        calls.append(tuple(backends))
        return p.run(tree, output, backends=backends, host_env=host_env)

    monkeypatch.setattr(parity, "run", run)
    path = p.base / "disposition.json"
    write(path, {"row": admin})
    args = ["--disposition-row", str(path)]
    if scenario == "duplicate":
        args *= 2
    assert main(["verify", str(p.out), "--backends", "all", "--ovrtx-store", str(p.base / "renders"), "--target", p.uri, *args]) == int(error is not None)
    if error:
        assert not calls
        assert error in capsys.readouterr().err
        return
    assert calls == [tuple(backend for backend in parity.BACKENDS if backend != "mjx")]
    raw = store.read_json(envelope / LOADED_REPORT)["reports"]
    assert [row for row in raw if row["backend"] == "mjx"] == [admin]
    report = store.read_json(envelope / REPORT)
    assert report["gates"]["G7"]["status"] == "passed"
    assert report["inputs"][LOADED_REPORT] == record(envelope / LOADED_REPORT)
    assert report["parity"]["mjx"]["status"] == "gave_up"
    assert set(report["backends"]) == set(parity.BACKENDS)
    assert main(["publish", str(p.out), "--dry-run", "--target", p.uri]) == 0
    assert not p.target.exists()


@pytest.mark.parametrize("tamper, error", [("digest", "must match the staged package"),
                                          ("status", "Raw and normalized gave_up backends disagree"),
                                          ("duplicate", "repeated backend row"),
                                          ("no_measured_rows", "exactly one row per backend"),
                                          ("unmeasured", "expected a native measured row"),
                                          ("contradictory_status", "disagrees with audit outcome 'failed'"),
                                          ("no_raw_pass", "No backend passed loaded parity"),
                                          ("tracking", "Raw and normalized parity rows disagree"),
                                          ("reason", "Raw and normalized parity rows disagree"),
                                          ("measured_drift", "Raw and normalized parity rows disagree"),
                                          ("attempts", "requires a reason and evidenced attempts"),
                                          ("rehash_absent", "changed since verification")])
def test_publish_revalidates_raw_disposition(project, tamper, error):
    p = project
    p.author()
    envelope, = p.stage()
    assert p.verify(disposition_rows=[_disposition(envelope)])[0]["ok"]
    assert p.publish(dry_run=True)["packages"][0]["parity"]["mjx"]["admissible"]
    path = envelope / LOADED_REPORT
    payload = store.read_json(path)
    admin = next(row for row in payload["reports"] if row["backend"] == "mjx")
    if tamper == "status":
        admin["status"] = "passed"
    elif tamper == "duplicate":
        payload["reports"].append({"backend": "mjx", "status": "failed"})
    elif tamper == "attempts":
        admin["give_up"]["attempts"] = []
    elif tamper == "no_measured_rows":
        payload["reports"] = [admin]
    elif tamper == "unmeasured":
        next(row for row in payload["reports"] if row is not admin).pop("checks")
    elif tamper == "contradictory_status":
        next(row for row in payload["reports"] if row is not admin)["checks"]["joints"] = {"failed": 1}
    elif tamper == "no_raw_pass":
        for row in payload["reports"]:
            if row is not admin:
                row["status"] = "incomplete"
                row["checks"]["joints"] = {"unavailable": 1}
                row["items"] = [{"check": "joints", "status": "unavailable"}]
    elif tamper == "tracking":
        admin["tracking"] = "changed-repro.md"
    elif tamper == "reason":
        admin["evidence"]["reason"] = "changed explanation"
    elif tamper == "measured_drift":
        next(row for row in payload["reports"] if row is not admin)["evidence"]["clock"] = 0.02
    else:
        admin["package"]["digest"] = "sha256:" + "0" * 64
    write(path, payload)
    if tamper != "rehash_absent":
        # Even when the stored receipt hash is internally consistent, a forged
        # native status, mismatched identity or unsupported disposition fails.
        report = store.read_json(envelope / REPORT)
        report["inputs"][LOADED_REPORT] = record(path)
        write(envelope / REPORT, report)
    with pytest.raises(ValueError, match=error):
        p.publish(dry_run=True)
    assert not p.target.exists()


@pytest.fixture
def copy_hub(monkeypatch, tmp_path):
    from hashlib import sha1
    from huggingface_hub import HfApi, RepoFile

    data = {"upstream/lfs.obj": b"v 1 2 3\n", "upstream/git.obj": b"v 0 0 0\n"}
    hub = SimpleNamespace(files=data, missing=set(), queries=[], downloads=[], info_calls=[],
                          info=SimpleNamespace(sha=REV, private=False, gated=False))

    def info(self, repo, *, revision, repo_type, token):
        assert (repo, revision, repo_type, token) == ("org/test", REV, "dataset", False)
        hub.info_calls.append(revision)
        return hub.info

    def paths_info(self, repo, paths, *, revision, repo_type, token):
        assert (repo, revision, repo_type, token) == ("org/test", REV, "dataset", False)
        hub.queries.append(paths)
        rows = []
        for path in reversed(paths):
            if path not in hub.missing:
                content = data[path]
                size = len(content)
                oid = sha1(f"blob {size}\0".encode() + content, usedforsecurity=False).hexdigest()
                lfs = {"oid": sha256(content).hexdigest(), "size": size, "pointerSize": 133}
                rows.append(RepoFile(path=path, size=size, oid="pointer" if "lfs" in path else oid,
                                     lfs=lfs if "lfs" in path else None))
        return rows

    def download(repo, path, *, revision, repo_type, token, local_dir):
        assert (repo, revision, repo_type, token) == ("org/test", REV, "dataset", False)
        hub.downloads.append(path)
        if path in hub.missing:
            raise FileNotFoundError(path)
        dest = Path(local_dir) / "payload"
        dest.write_bytes(data[path])
        return dest

    monkeypatch.setattr("huggingface_hub.get_token", lambda: None)
    monkeypatch.setattr(HfApi, "repo_info", info)
    monkeypatch.setattr(HfApi, "get_paths_info", paths_info)
    monkeypatch.setattr("huggingface_hub.hf_hub_download", download)
    monkeypatch.setattr(external, "list_external", lambda spec: [Path(name).name for name in data])
    external._require_public_hf_revision.cache_clear()
    yield hub
    external._require_public_hf_revision.cache_clear()


@pytest.fixture
def copies(project, copy_hub):
    p = project
    p.author(extra=external_spec("hf://datasets/org/test"))
    envelope, = p.stage()
    assert len(copy_hub.downloads) == 2 and not copy_hub.queries
    copy_hub.downloads.clear()
    src, out = envelope / "tree", p.base / "copies"
    assert main(["fill-local-copies", "--library", str(p.library), "--out", str(out), str(src)]) == 0
    assert len(list(out.glob("*/*"))) == 2  # not the authored XML or generated files
    for name, data in copy_hub.files.items():
        digest = sha256(data).hexdigest()
        dest = out / digest[:2] / digest
        assert store._regular(dest) and not dest.samefile(src / "vendor" / Path(name).name)
        assert dest.read_bytes() == data
    return out


def test_local_copies_reuse_pins_in_stage_verify_and_g8(project, copies, copy_hub):
    p = project
    report, = p.verify()
    assert report["ok"] and "external_reads" not in report
    p.publish()  # local dir:// fixture
    copy_hub.downloads.clear()
    p.author(version="0.1.1", xml=XML.replace('model="test"', 'model="new"'),
             extra=external_spec("hf://datasets/org/test"))
    out = p.base / "next"
    opts = ["--target", p.uri, "--local-copies", str(copies), "--max-downloads", "0"]
    assert main(["stage", ID, "--library", str(p.library), "--out", str(out), *opts]) == 0
    assert main(["verify", str(out), "--backends", "all", "--ovrtx-store", str(p.base / "renders"), *opts]) == 0
    report, = store.read_json(out / REPORT)["packages"]
    assert report["external_reads"] == {"downloaded": 0, "metadata_proven": 4}
    assert main(["publish", str(out), "--dry-run", *opts]) == 0
    assert not copy_hub.downloads and copy_hub.info_calls == [REV]
    assert [set(paths) for paths in copy_hub.queries] == [set(copy_hub.files)] * 2


@pytest.mark.parametrize("problem", ["corrupt", "missing_local", "missing_remote", "wrong_git", "wrong_lfs"])
def test_local_copies_fallback_still_checks_bytes(project, copies, copy_hub, problem):
    from contextlib import nullcontext

    name = "upstream/lfs.obj" if problem == "wrong_lfs" else "upstream/git.obj"
    digest = sha256(copy_hub.files[name]).hexdigest()
    local = copies / digest[:2] / digest
    if problem == "corrupt":
        local.write_bytes(b"v 9 9 9\n")
    elif problem == "missing_local":
        local.unlink()
    elif problem == "missing_remote":
        copy_hub.missing.add(name)
    else:
        copy_hub.files[name] = b"v 9 9 9\n"
    with nullcontext() if problem == "missing_local" else pytest.warns(UserWarning, match="cannot use local copy"):
        report, = verify.verify(project.out, catalog=Catalog("public", project.uri, local_copies=copies), backends=())
    assert copy_hub.downloads == [name]
    ok = problem in ("corrupt", "missing_local")
    assert report["gates"]["G9"]["status"] == ("passed" if ok else "failed")
    if ok:
        assert report["external_reads"] == {"metadata_proven": 1, "downloaded": 1}


@pytest.mark.parametrize("field,value", [("sha", "a" * 40), ("private", True), ("gated", "auto")])
def test_local_copies_require_exact_public_revision(project, copies, copy_hub, field, value):
    setattr(copy_hub.info, field, value)
    with pytest.raises(ValueError, match="public and ungated"):
        verify.verify(project.out, catalog=Catalog("public", project.uri, local_copies=copies), backends=())
    assert not copy_hub.downloads and not copy_hub.queries


def test_local_copies_batching_and_download_budget(copies, copy_hub, monkeypatch):
    from unienv_sim_assets.spec import ExternalLock, ExternalSpec

    monkeypatch.setattr(external, "_PATHS_PER_REQUEST", 2)
    specs = []
    for i in range(5):
        name = f"folder{i}"
        data = copy_hub.files[f"{name}/file.obj"] = copy_hub.files["upstream/git.obj"]
        spec = ExternalSpec(name, "hf://org/test", REV, name, "vendor", ("*.obj",))
        specs.append((spec, ExternalLock(REV, {"file.obj": sha256(data).hexdigest()})))
    external.LocalCopies(copies, specs + specs)
    assert list(map(len, copy_hub.queries)) == [2, 2, 1]
    absent = ExternalLock(REV, {f"{i}.obj": "0" * 64 for i in range(101)})
    with pytest.raises(external.DownloadLimit, match="101 external downloads .*missing local copy: 101"):
        external.LocalCopies(copies, [(spec, absent)])
    assert not copy_hub.downloads
    external.LocalCopies(copies, [(spec, absent)], max_downloads=101)
    with pytest.raises(external.DownloadLimit, match="outside lock batch"):
        external.LocalCopies(copies, [], max_downloads=0).lookup(spec, "file.obj")


def test_local_copies_cli_download_limit(project, copies, copy_hub, capsys):
    empty = project.base / "empty"
    empty.mkdir()
    opts = ["--target", project.uri, "--max-downloads", "0"]
    args = ["verify", str(project.out), "--backends", "none", *opts]
    assert main(args) == 1
    assert "requires --local-copies" in capsys.readouterr().err
    assert main([*args, "--local-copies", str(empty)]) == 1
    assert "2 external downloads (missing local copy: 2)" in capsys.readouterr().err
    assert not copy_hub.downloads
    assert main(["stage", ID, "--out", str(project.base / "next"), "--library", str(project.library),
                 "--target", project.uri, "--max-downloads", "2", "--local-copies", str(empty)]) == 0
    assert len(copy_hub.downloads) == 2


def test_local_copies_batch_error_stops_before_downloads(project, copies, copy_hub, monkeypatch):
    def unavailable(*args, **kwargs):
        raise OSError("metadata unavailable")

    monkeypatch.setattr("huggingface_hub.HfApi.get_paths_info", unavailable)
    catalog = Catalog("public", project.uri, local_copies=copies)
    with pytest.raises(OSError, match="metadata unavailable"):
        verify.verify(project.out, catalog=catalog, backends=())
    assert not copy_hub.downloads and not catalog.local


def test_local_copies_non_hub_files_need_downloads(copies, copy_hub):
    from unienv_sim_assets.spec import ExternalLock, ExternalSpec

    digest = sha256(copy_hub.files["upstream/git.obj"]).hexdigest()
    specs = [ExternalSpec("git", "github:org/test", REV, "upstream", "vendor", ("*.obj",)),
             ExternalSpec("url", "https://test.example/git.obj", None, "git.obj", "vendor", ("*.obj",), digest)]
    pairs = [(spec, ExternalLock(spec.rev, {"git.obj": digest})) for spec in specs]
    local = external.LocalCopies(copies, pairs)
    assert all(local.lookup(spec, "git.obj") is None for spec in specs)
    assert not copy_hub.queries and not copy_hub.info_calls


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


def test_plain_url_external_is_hash_locked_at_stage_verify_and_fetch(project, monkeypatch, tmp_path):
    p = project
    original = b"v 0 0 0\n"
    current = b"v 0 0 1\n"
    url = "https://example.org/assets/source.obj"
    p.author(extra=f'''[[external]]
name = "source"
url = "{url}"
path = "mesh.obj"
mount = "external"
sha256 = "{sha256(original).hexdigest()}"
''')
    checked = []
    def open_url(value, *, timeout):
        assert value == url and timeout == 30
        return io.BytesIO(current)
    monkeypatch.setattr(external, "_public_https", checked.append)
    monkeypatch.setattr(external, "build_opener", lambda redirect: SimpleNamespace(open=open_url))
    with pytest.raises(ValueError, match="differs from its lock"):
        p.stage()
    current = original
    envelope, = p.stage()
    assert p.verify()[0]["ok"]
    assert checked == [url, url, url]
    with ZipFile(envelope / "package.zip") as archive:
        assert "external/mesh.obj" not in archive.namelist()
    inventory = store.Inventory.read(store.read_json(envelope / "sidecar.json"))
    store.fetch_externals(inventory, tmp_path / "resolved", open_file=external.open_external)
    assert (tmp_path / "resolved/external/mesh.obj").read_bytes() == original
    current = b"v 0 0 2\n"
    report, = p.verify()
    assert report["gates"]["G9"]["status"] == "failed"
    with pytest.raises(store.IntegrityError, match="SHA-256 or size mismatch"):
        store.fetch_externals(inventory, tmp_path / "changed", open_file=external.open_external)


@pytest.mark.parametrize("kind", ["datasets", "models"])
@pytest.mark.parametrize("login", [None, "test-token"])
def test_hub_external_pins_type_commit_file_and_public_download(monkeypatch, tmp_path, kind, login):
    from huggingface_hub import HfApi, RepoFile
    from unienv_sim_assets.spec import _external

    expected = "dataset" if kind == "datasets" else "model"
    remote = "upstream/mesh.obj"
    src = tmp_path / "mesh.obj"
    src.write_bytes(b"v 0 0 0\n")
    checked = []
    def info(self, repo_id, *, revision, repo_type, token):
        assert (repo_id, revision, repo_type, token) == ("org/test", REV, expected, False)
        checked.append(revision)
        return SimpleNamespace(sha=revision, private=False, gated=False)
    def tree(self, repo_id, *, path_in_repo, revision, repo_type, recursive, token):
        assert (repo_id, path_in_repo, revision, repo_type, recursive, token) == ("org/test", "upstream", REV, expected, True, login or False)
        return [RepoFile(path=remote, size=src.stat().st_size, oid="fixture", lfs=None)]
    def download(repo_id, filename, *, repo_type, revision, local_dir, token):
        assert (repo_id, filename, repo_type, revision, token) == ("org/test", remote, expected, REV, login or False)
        assert Path(local_dir).is_dir()
        return src
    external._require_public_hf_revision.cache_clear()
    monkeypatch.setattr("huggingface_hub.get_token", lambda: login)
    monkeypatch.setattr(HfApi, "repo_info", info)
    monkeypatch.setattr(HfApi, "list_repo_tree", tree)
    monkeypatch.setattr("huggingface_hub.hf_hub_download", download)
    spec = _external({"name": "source", "url": f"hf://{kind}/org/test", "rev": REV,
                      "path": "upstream", "mount": "vendor", "include": ["mesh.obj"]})
    assert external.list_external(spec) == ["mesh.obj"]
    with external.open_external(spec, "mesh.obj") as stream:
        assert stream.read() == src.read_bytes()
    assert checked == ([REV] if login else [])
    external._require_public_hf_revision.cache_clear()


@pytest.mark.parametrize("private,gated", [(True, False), (False, "auto"), (False, "manual")])
def test_hub_external_login_cannot_read_restricted_revision(monkeypatch, private, gated):
    from unienv_sim_assets.spec import _external

    def info(self, repo_id, *, revision, repo_type, token):
        assert token is False
        return SimpleNamespace(sha=revision, private=private, gated=gated)

    external._require_public_hf_revision.cache_clear()
    monkeypatch.setattr("huggingface_hub.get_token", lambda: "test-token")
    monkeypatch.setattr("huggingface_hub.HfApi.repo_info", info)
    spec = _external({"name": "source", "url": "hf://datasets/org/test", "rev": REV, "path": "upstream", "include": ["mesh.obj"]})
    with pytest.raises(ValueError, match="public and ungated"):
        with external.open_external(spec, "mesh.obj"):
            pytest.fail("Restricted transfer was opened")
    with pytest.raises(ValueError, match="public and ungated"):
        external.list_external(spec)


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
    assert p.publish()["packages"][0]["id"] == ID


def test_publish_uses_current_index_without_reverifying_unrelated_packages(project):
    p = project
    other = "objects/ycb/another"
    p.author()
    p.author(id=other)
    first, second = p.stage(ID, other)
    assert all(row["ok"] for row in p.verify())
    catalog = p.catalog()
    catalog.snapshot("public")  # Even a reused catalog must plan against the live index.
    release.publish(first, catalog=catalog, approve=lambda _: True)
    release.publish(second, catalog=catalog, approve=lambda _: True)
    with pytest.raises(ValueError, match="Version is immutable"):
        p.publish(second)
    assert set(p.catalog().snapshot("public").index["packages"]) == {ID, other}


@pytest.mark.parametrize("change", ["changed", "yanked"])
def test_publish_refuses_a_part_changed_since_verification(project, change):
    p = project
    arm = "robots/parts/arms/test"
    robot = "robots/assembled/test"
    p.author(id=arm, kind="arm", extra='[interface]\nrole = "arm"\nframes.flange = {link = "base", pose = [0, 0, 0, 1, 0, 0, 0]}\n')
    part, = p.stage(arm)
    assert p.verify(part)[0]["ok"]
    p.publish(part)
    p.author(id=robot, kind="assembled", sources="", extra=f'''[composition]
root = "arm"
parts = {{ arm = "{arm}@^0.1" }}
mounts = []
''')
    assembly, = p.stage(robot, out=p.base / "assembly")
    assert p.verify(assembly)[0]["ok"]
    if change == "yanked":
        release.yank(f"{arm}@0.1.0", "fixture", catalog=p.catalog(), approve=lambda _: True)
    else:
        index_file = p.target / "index.json"
        index = store.read_json(index_file)
        index["packages"][arm]["0.1.0"]["digest"] = "sha256:" + "b" * 64
        write(index_file, index)
    with pytest.raises(FileNotFoundError, match="Part must be published"):
        p.publish(assembly)


@pytest.mark.parametrize("metadata, fast", [('tags = ["mug", "cup"]\ngraspable = true', True),
                                            ('tags = ["mug"]\ngraspable = false', False)])
def test_g8_skips_asset_comparison_when_only_descriptive_metadata_changes(project, monkeypatch, metadata, fast):
    p = project
    first, second = p.base / "first", p.base / "second"
    p.author(extra='[metadata]\ntags = ["mug"]\ngraspable = true')
    p.stage(out=first)
    assert p.verify(first)[0]["ok"]
    p.publish(first)
    calls, real = [], verify.bump.required_bump
    monkeypatch.setattr(verify.bump, "required_bump", lambda *a, **k: calls.append(1) or real(*a, **k))
    p.author(version="0.1.1", extra=f"[metadata]\n{metadata}")
    p.stage(out=second)
    row, = p.verify(second)
    assert row["ok"], row["gates"]
    assert row["gates"]["G8"]["evidence"].get("descriptive_only", False) is fast
    assert "support_hold" not in row["gates"]["G7"]
    assert (not calls) is fast
    p.publish(second)


def test_publish_rechecks_g8_when_the_predecessor_changes(project, monkeypatch):
    p = project
    first, intermediate, later = (p.base / name for name in ("first", "intermediate", "later"))
    p.author()
    p.stage(out=first)
    assert p.verify(first)[0]["ok"]
    p.publish(first)
    from unienv_sim_assets.bump import BumpReport

    checks_run = []

    def compare(previous, current, *, tolerances):
        checks_run.append((previous.name, current.name))
        return BumpReport("major" if previous.name == "intermediate" else "none", ())

    monkeypatch.setattr(verify.bump, "required_bump", compare)
    p.author(version="0.1.1", xml=XML.replace('model="test"', 'model="intermediate"'))
    p.stage(out=intermediate)
    assert p.verify(intermediate)[0]["ok"]
    p.author(version="0.1.2", xml=XML.replace('model="test"', 'model="later"'))
    p.stage(out=later)
    assert p.verify(later)[0]["ok"]
    p.publish(intermediate)
    with pytest.raises(ValueError, match="Needs minor bump from 0.1.1"):
        p.publish(later)
    assert checks_run[-1] == ("intermediate", "later")


def test_stable_release_compares_against_previous_stable_not_prerelease():
    versions = {"0.1.0": {}, "0.1.1-lod.1": {}}
    assert checks.version_transition(versions, Version.parse("0.1.1")) == (Version.parse("0.1.0"), "revision")
    assert checks.version_transition(versions, Version.parse("0.1.1-lod.2")) == (Version.parse("0.1.1-lod.1"), "none")
    assert checks.version_transition({"0.1.0-rc.1": {}}, Version.parse("0.1.0")) == (Version.parse("0.1.0-rc.1"), "none")
    with pytest.raises(ValueError, match="must be newer than published 0.1.1-lod.1"):
        checks.version_transition(versions, Version.parse("0.1.0"))


def test_digest_binding(project):
    p = project
    p.author()
    envelope, = p.stage()
    assert p.verify()[0]["ok"]
    with (envelope / "package.zip").open("ab") as stream:
        stream.write(b"changed")
    with pytest.raises(ValueError, match="archive changed"):
        p.publish()


def test_publish_does_not_require_raw_report_for_ordinary_passes(project):
    p = project
    p.author()
    envelope, = p.stage()
    report, = p.verify()
    assert report["ok"] and report["reports"]["loaded"] == "reports/loaded.json"
    loaded = envelope / report["reports"]["loaded"]
    assert report["reports"]["loaded"] not in report["inputs"]
    loaded.unlink()
    assert p.publish()["packages"][0]["id"] == ID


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


@pytest.mark.parametrize("disposed", [False, True])
def test_composition_pins_same_release_and_reuses_published_parts(project, disposed):
    p = project
    arm = "robots/parts/arms/test"
    robot = "robots/assembled/test"
    p.author(id=arm, kind="arm", extra='''[interface]
role = "arm"
frames.flange = { link = "base", pose = [0, 0, 0, 1, 0, 0, 0] }
''')
    recipe = f'''[composition]
root = "arm"
parts = {{ arm = "{arm}@^0.1" }}
mounts = []
'''
    p.author(id=robot, kind="assembled", sources="", extra=recipe)
    # Intentionally request the composite before its part.
    _, recipe_path = p.stage(robot, arm)
    manifest = store.read_json(recipe_path / "tree/composition.json")
    assert manifest["parts"]["arm"].startswith(f"hf://{REPOS['public']}/{arm}@0.1.0#sha256:")
    assert all(r["ok"] for r in p.verify(disposition_rows=[_disposition(recipe_path)] if disposed else []))
    assert p.publish(dry_run=True)["packages"]
    with pytest.raises(FileNotFoundError, match="Part must be published"):
        p.publish(recipe_path)
    p.publish()
    newer = p.base / "newer"
    p.author(id=robot, kind="assembled", sources="", extra=recipe, version="0.1.1")
    p.stage(robot, out=newer)
    rows = p.verify(newer)
    assert all(r["ok"] for r in rows), rows[0]["gates"]
    assert rows[0]["gates"]["G8"]["evidence"]["previous"].startswith(f"hf://{REPOS['public']}/{robot}@0.1.0")


def test_stage_preserves_published_lock_and_verify_flags_frame_drift(project):
    p = project
    package = 'fixtures/ours/simple_drawer_1'
    author = p.author(id=package, kind='fixture')
    old, = p.stage(package)
    assert p.verify()[0]['ok']
    p.publish()
    old_sidecar = store.read_json(old / SIDECAR)
    lock = author / 'package.lock.json'
    published_lock = lock.read_bytes()

    # Same content can still be staged to reproduce its lock.
    p.stage(package, out=p.base / 'reproduce')
    assert lock.read_bytes() == published_lock

    p.author(id=package, kind='fixture', extra=FRAME)
    rejected = p.base / 'rejected'
    with pytest.raises(ValueError, match=r'fixtures/ours/simple_drawer_1@0\.1\.0 is immutable: indexed digest .* differs'):
        p.stage(package, out=rejected)
    assert lock.read_bytes() == published_lock
    assert not (rejected / package / '0.1.0').exists()

    # An empty registry cannot detect drift. Checking the resulting envelope
    # against the real registry still fails G8, before loaded parity can pass.
    isolated, = stage.stage((package,), library=p.library, intake=None, out=p.base / 'isolated',
                            catalog=Catalog('public', f'dir://{p.base}/empty'))
    report, = p.verify(isolated)
    assert not report['ok'] and report['gates']['G8']['status'] == 'failed'
    assert old_sidecar['digest'] in report['gates']['G8']['detail']
    assert report['digest'] in report['gates']['G8']['detail']
    assert report['gates']['G7']['status'] == 'blocked'

    p.author(id=package, kind='fixture', version='0.1.1', extra=FRAME)
    revision, = p.stage(package, out=p.base / 'revision')
    report, = p.verify(revision)
    assert report['ok'], report['gates']
    assert report['gates']['G8']['evidence']['declared'] == 'revision'
    assert store.read_json(p.target / 'index.json')['packages'][package]['0.1.0']['digest'] == old_sidecar['digest']


def test_g8_pre1_patch_covers_a_minor_physics_change(project):
    p = project
    p.author()
    p.stage()
    assert p.verify()[0]["ok"]
    p.publish()
    out = p.base / "newer"
    p.author(xml=XML.replace('mass="1"', 'mass="2"'), version="0.1.1")
    p.stage(out=out)
    report, = p.verify(out)
    assert report["ok"], report["gates"]
    evidence = report["gates"]["G8"]["evidence"]
    assert evidence["compatibility_required"] == "minor"
    assert evidence["required"] == evidence["declared"] == "revision"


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


def test_generated_variant_still_refuses_inertial_changes_with_package_controllers(project):
    p = project
    xml = XML.replace("</body>", '<body name="tip"><joint name="slide" type="slide"/>'
                                '<geom size=".02" mass="1"/></body></body>')
    authored = p.author(xml=xml, sources='"*" = "model.xml"\n"mjx" = { file = "variant.xml", strict = false }',
                        file_extra='"variant.xml" = "repo:variant.xml"', attribution='modified = ["variant.xml"]',
                        extra='''[controllers.arm]
links = "tip"
joints = ["slide"]
[variants.mjx]
limit = "Test generated variant"
generated = { tool = "fixture", version = "1", params = {} }
''')
    (authored / "variant.xml").write_text(xml.replace('<geom size=".02" mass="1"', '<geom size=".02" mass="2"'))
    p.stage()
    report, = p.verify(backends=("mujoco",))
    g7 = report["gates"]["G7"]
    assert g7["status"] == "failed" and "Generated variant 'mjx' changes visuals, inertials" in g7["detail"]


@pytest.mark.parametrize("family, kind", [("arms/marvin_ccs_696_left", "arm"), ("mounts/marvin_ccs_696_base", "mount"),
                                          ("mounts/marvin_ccs_696_stand", "mount"),
                                          ("mounts/marvin_ccs_696_pedestal", "mount")])
def test_marvin_ccs_696_cannot_publish_to_public(project, family, kind):
    id = f"robots/parts/{family}"
    project.author(id=id, kind=kind, license="LicenseRef-Tianji-Marvin", attribution='text = "Tianji Marvin CCS 696"')
    project.stage(id, tier="nc")
    with pytest.raises(LicensePolicyError, match=f"{id} requires the gated NC lane; refusing tier 'public'"):
        project.publish(tier="public", dry_run=True)
    assert not (project.target / "index.json").exists()


def test_marvin_ccs_696_cannot_be_relabelled_public(project):
    id = "robots/parts/arms/marvin_ccs_696_right"
    project.author(id=id, kind="arm", license="MIT")
    with pytest.raises(LicensePolicyError, match="requires the gated NC lane"):
        project.stage(id)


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
        self.branches = {}
        self.fail_step = None
        self.downloads = []
        self.copied_to_main = set()

    def repo_info(self, repo, *, repo_type, revision, files_metadata=False):
        from huggingface_hub.errors import RepositoryNotFoundError

        assert repo_type == "dataset"
        if repo not in self.head:
            raise RepositoryNotFoundError("fake repo missing", response=SimpleNamespace(headers={}, request=None))
        sha = self.head[repo] if revision == "main" else self.refs[repo, revision]
        root = self.root / repo / sha
        siblings = []
        for path in root.rglob("*"):
            if path.is_file():
                row = SimpleNamespace(rfilename=path.relative_to(root).as_posix())
                if files_metadata:
                    row.lfs = SimpleNamespace(**record(path)) if path.suffix == ".zip" else None
                siblings.append(row)
        return SimpleNamespace(sha=sha, gated=self.gated[repo], siblings=siblings)

    def create_repo(self, repo, *, repo_type, private, exist_ok):
        assert repo_type == "dataset" and not exist_ok and repo not in self.head
        self.calls.append(("create", repo, private))
        self.gated[repo], self.head[repo] = False, "initial"
        (self.root / repo / "initial").mkdir(parents=True)

    def update_repo_settings(self, repo, *, repo_type, private, gated):
        assert repo_type == "dataset" and private is False
        self.gated[repo] = gated
        self.calls.append(("gate", repo, gated))

    def list_repo_refs(self, repo, *, repo_type):
        assert repo_type == "dataset"
        return SimpleNamespace(tags=[SimpleNamespace(name=tag) for owner, tag in self.refs if owner == repo])

    def create_branch(self, repo, *, branch, revision, repo_type):
        assert repo_type == "dataset" and (repo, branch) not in self.branches
        self.branches[repo, branch] = revision

    def create_commit(self, repo, operations, *, repo_type, revision, parent_commit, commit_message):
        assert repo_type == "dataset"
        main = revision == "main"
        head = self.head[repo] if main else self.branches[repo, revision]
        assert parent_commit == head
        if self.fail_step == "index" and main:
            raise RuntimeError("injected index commit failure")
        new = f"commit-{len(self.calls)}"
        root = self.root / repo / new
        shutil.copytree(self.root / repo / parent_commit, root)
        for op in operations:
            dest = root / op.path_in_repo
            dest.parent.mkdir(parents=True, exist_ok=True)
            if hasattr(op, "src_revision"):
                if main:
                    self.copied_to_main.add(op.path_in_repo)
                shutil.copyfile(self.root / repo / op.src_revision / op.src_path_in_repo, dest)
            elif isinstance(op.path_or_fileobj, bytes):
                dest.write_bytes(op.path_or_fileobj)
            else:
                shutil.copyfile(op.path_or_fileobj, dest)
        if main:
            if (root / "index.json").is_file():
                index = store.read_json(root / "index.json")
                for id, versions in index["packages"].items():
                    for ver, version in versions.items():
                        target = self.refs[repo, version["release"]]
                        assert (self.root / repo / target / "packages" / id / ver / "sidecar.json").is_file()
            self.head[repo] = new
        else:
            self.branches[repo, revision] = new
        self.calls.append(("commit" if main else "prepare", repo, parent_commit, {op.path_in_repo for op in operations}))
        return SimpleNamespace(oid=new)

    def create_tag(self, repo, *, tag, revision, repo_type):
        assert repo_type == "dataset" and revision in self.branches.values() and (repo, tag) not in self.refs
        if self.fail_step == "tag":
            raise RuntimeError("injected tag creation failure")
        self.calls.append(("tag", repo, tag))
        self.refs[repo, tag] = revision

    def download(self, repo, name, *, repo_type, revision, token, local_dir):
        assert repo_type == "dataset"
        self.downloads.append((name, revision))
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
    assert verify.verify(p.out, catalog=Catalog("nc"), backends=parity.BACKENDS, ovrtx_store=p.base / "renders")[0]["ok"]
    args = {"create_repo": True, "approve": lambda _: True}
    release.publish(p.out, catalog=Catalog("nc"), dry_run=True, **args)
    assert hub.calls == []
    plan = release.publish(p.out, catalog=Catalog("nc"), **args)
    repo = REPOS["nc"]
    assert hub.calls[:2] == [("create", repo, True), ("gate", repo, "auto")]
    assert hub.calls[2] == ("commit", repo, "initial", {"README.md"})
    assert hub.calls[3] == ("prepare", repo, "commit-2", set(plan["paths"]) - {"index.json"})
    assert hub.calls[4] == ("tag", repo, plan["release"])
    assert hub.calls[5] == ("commit", repo, "commit-2", set(plan["paths"]))
    assert not hub.downloads  # Preparation checks metadata, not stored package bodies.
    assert hub.copied_to_main == {name for name in plan["paths"] if name.endswith(".zip")}
    materialized = resolve(f"hf://{repo}/{ID}@0.1.0", strict=True)
    assert materialized.tier == "nc" and materialized.release == plan["release"]
    assert (materialized.path / "model.xml").read_text() == XML


@pytest.mark.parametrize("step", ["tag", "index"])
def test_hf_failure_never_exposes_index_and_can_retry(project, monkeypatch, step):
    import huggingface_hub

    p = project
    hub = FakeHub(p.base / "hf")
    repo = REPOS["public"]
    hub.create_repo(repo, repo_type="dataset", private=False, exist_ok=False)
    monkeypatch.setattr(huggingface_hub, "HfApi", lambda: hub)
    monkeypatch.setattr(huggingface_hub, "hf_hub_download", hub.download)
    p.author()
    p.stage()
    assert verify.verify(p.out, catalog=Catalog("public"), backends=parity.BACKENDS, ovrtx_store=p.base / "renders")[0]["ok"]
    approve = lambda _: True
    hub.fail_step = step
    with pytest.raises(RuntimeError, match="injected"):
        release.publish(p.out, catalog=Catalog("public"), approve=approve)
    assert hub.head[repo] == "initial"
    assert not (hub.root / repo / "initial/index.json").exists()
    unindexed = set(hub.refs)
    hub.fail_step = None
    plan = release.publish(p.out, catalog=Catalog("public"), approve=approve)
    assert (repo, plan["release"]) not in unindexed
    assert (hub.root / repo / hub.head[repo] / "index.json").is_file()


def test_directory_resumes_after_install_before_index_swap(project, monkeypatch):
    from unienv_sim_assets.publish.transport import Directory

    p = project
    p.author()
    p.stage()
    assert p.verify()[0]["ok"]
    real_replace = Path.replace

    def fail_index(path, dest):
        if dest == p.target / "index.json":
            raise InterruptedError("injected interruption before commit point")
        return real_replace(path, dest)

    with monkeypatch.context() as ctx:
        ctx.setattr(Path, "replace", fail_index)
        with pytest.raises(InterruptedError):
            p.publish()
    assert Directory("public", p.target).snapshot().parent is None
    version = p.target / f"packages/{ID}/0.1.0"
    inode = (version / "sidecar.json").stat().st_ino
    p.publish()
    assert (version / "sidecar.json").stat().st_ino == inode
    with pytest.raises(ValueError, match="immutable"):
        p.publish()


@pytest.mark.parametrize("scenario,ok", [("truncated", False), ("unreasoned", False), ("reasoned", True),
                                         ("infra", False), ("mixed", False)])
def test_g7_requires_attributable_runner_rows(project, monkeypatch, scenario, ok):
    p = project
    attribution = ''
    if scenario in {"truncated", "unreasoned", "reasoned"}:
        monkeypatch.setattr(checks, "physics_class", lambda _: "nonrigid")
    if scenario == "truncated":
        del p.rows[1:]
    elif scenario in {"unreasoned", "reasoned"}:
        p.rows[2]["status"] = "not_run"
        if scenario == "reasoned":
            p.rows[2]["reason"] = "runner does not implement a soft-body probe"
    else:
        fail(p.rows[2], "infrastructure" if scenario == "infra" else "upstream")
        if scenario == "mixed":
            p.rows[2]["items"].append({"check": "model", "status": "failed", "cause": "unexplained"})
        attribution = '''[parity.triage.mjx]
cause = "upstream"
reference = "https://github.com/example/upstream/issues/10"
'''
    p.author(extra=attribution)
    p.stage()
    report, = p.verify()
    assert report["ok"] is ok, report["gates"]
    if scenario == "truncated":
        assert list(report["parity"]) == ["mujoco"]
    elif scenario == "infra":
        assert report["parity"]["mjx"]["status"] == "incomplete"
        assert report["parity"]["mjx"]["cause"] == "infrastructure"


def test_verify_uses_archive_snapshot_and_snapshot_of_same_release_part(project, monkeypatch):
    p = project
    arm = "robots/parts/arms/test"
    robot = "robots/assembled/test"
    p.author(id=arm, kind="arm", extra='''[interface]
role = "arm"
frames.flange = { link = "base", pose = [0, 0, 0, 1, 0, 0, 0] }
''')
    p.author(id=robot, kind="assembled", sources="", extra=f'''[composition]
root = "arm"
parts = {{ arm = "{arm}@^0.1" }}
mounts = []
''')
    part, recipe = p.stage(arm, robot)
    live = part / "tree/model.xml"
    package_toml = part / "package.toml"
    original_toml = package_toml.read_bytes()
    seen = []

    def runner(tree, output, *, backends=(), host_env=()):
        live.write_text(XML.replace('mass="1"', 'mass="20"'))
        if (tree / "composition.json").is_file():
            ref = store.read_json(tree / "composition.json")["parts"]["arm"]
            source = Path(ref).parent / "model.xml"
        else:
            source = tree / "model.xml"
        assert source != live and source.read_text() == XML
        seen.append(source)
        if backends and tree.name == "tree":
            package_toml.write_text("tampered metadata after verification started")
        return p.run(tree, output, backends=backends, host_env=host_env)

    monkeypatch.setattr(parity, "run", runner)
    assert all(r["ok"] for r in p.verify())
    assert len(seen) == 2
    live.write_text(XML)
    with pytest.raises(ValueError, match="package.toml changed"):
        p.publish()
    package_toml.write_bytes(original_toml)
    p.publish()


def test_sandbox_recipe_rewrite_stays_pinned_for_the_native_equality_oracle(project):
    from unienv_sim.assets import Asset
    from unienv_sim.assets._soft_equality_probe import SourceChanged, _pin

    arm = "robots/parts/arms/test"
    robot = "robots/assembled/test"
    project.author(id=arm, kind="arm", extra='''[interface]
role = "arm"
frames.flange = { link = "base", pose = [0, 0, 0, 1, 0, 0, 0] }
''')
    project.author(id=robot, kind="assembled", sources="", extra=f'''[composition]
root = "arm"
parts = {{ arm = "{arm}@^0.1" }}
mounts = []
''')
    part, envelope = project.stage(arm, robot)
    catalog = project.catalog()
    catalog.add(part, store.read_json(part / SIDECAR))
    tree = envelope / "tree"
    original = (tree / "composition.json").read_bytes()
    original_manifest = (tree / "manifest.json").read_bytes()
    sidecar = store.read_json(envelope / SIDECAR)
    sandbox = catalog.recipe_tree(tree, sidecar, project.base)
    recipe = sandbox / "composition.json"
    assert store.read_json(recipe)["parts"] == {"arm": str(part / "tree/manifest.json")}
    assert recipe.read_bytes() != original
    asset = Asset.load(sandbox)
    native = asset.handle("mujoco", "physics")
    inputs, checks = [], []
    _pin(asset, native, (), inputs, checks)
    assert inputs[0] == {"part": [], "recipe": {recipe.name: record(recipe)["sha256"]}}
    assert inputs[1] == {"part": ["arm"], "files": {"model.xml": record(part / "tree/model.xml")["sha256"]}}
    assert (tree / "composition.json").read_bytes() == original
    assert (tree / "manifest.json").read_bytes() == original_manifest

    # A byte-only change is still a change to the pinned canonical recipe.
    recipe.write_bytes(recipe.read_bytes() + b"\n")
    with pytest.raises(SourceChanged, match="canonical recipe does not match"):
        checks[0]()
    with pytest.raises(ValueError, match="SHA-256 mismatch for 'composition.json'"):
        Asset.load(sandbox)
    (tree / "composition.json").write_bytes(original + b"\n")
    with pytest.raises(ValueError, match="SHA-256 mismatch for 'composition.json'"):
        catalog.recipe_tree(tree, sidecar, project.base)


@pytest.mark.parametrize("constraint", ["local://", f"hf://{REPOS['nc']}/"])
def test_g12_rejects_a_pin_from_a_different_authored_repo(project, constraint):
    p = project
    arm = "robots/parts/arms/test"
    robot = "robots/assembled/test"
    p.author(id=arm, kind="arm", extra='''[interface]
role = "arm"
frames.flange = { link = "base", pose = [0, 0, 0, 1, 0, 0, 0] }
''')
    p.author(id=robot, kind="assembled", sources="", extra=f'''[composition]
root = "arm"
parts = {{ arm = "{arm}@0.1.0" }}
mounts = []
''')
    _, recipe = p.stage(arm, robot)
    toml = recipe / "package.toml"
    toml.write_text(toml.read_text().replace(f'"{arm}@0.1.0"', f'"{constraint}{arm}@0.1.0"'))
    report = next(r for r in p.verify() if r["id"] == robot)
    assert report["gates"]["G12"]["status"] == "failed"
    assert "does not match its authored selector" in report["gates"]["G12"]["detail"]


def test_g10_allows_dot_include_but_refuses_private_evidence(project, monkeypatch):
    p = project
    root = p.author(xml='<mujoco model="test"><include file="./piece.xml"/></mujoco>',
                    file_extra='"piece.xml" = "repo:piece.xml"')
    (root / "piece.xml").write_text(XML.replace('<mujoco model="test">', '<mujocoinclude>').replace('</mujoco>', '</mujocoinclude>'))
    p.stage()
    report, = p.verify()
    assert report["ok"], report["gates"]
    monkeypatch.setattr(checks.socket, "gethostname", lambda: "private-test-machine")
    monkeypatch.setattr(checks.getpass, "getuser", lambda: "private-test-author")
    p.rows[0]["evidence"]["detail"] = "ran on private-test-machine for private-test-author"
    report, = p.verify()
    assert report["gates"]["G10"]["status"] == "failed"
    assert "sidecar.json" in report["gates"]["G10"]["detail"]
    with pytest.raises(ValueError, match="gates must pass"):
        p.publish()


def _box_urdf(width):
    return f'''<robot name="test"><link name="base">
<inertial><mass value="1"/><inertia ixx=".002" iyy=".002" izz=".002" ixy="0" ixz="0" iyz="0"/></inertial>
<visual><geometry><box size=".04 .04 .04"/></geometry></visual>
<collision><geometry><box size="{width} .04 .04"/></geometry></collision>
</link></robot>'''


@pytest.mark.parametrize("width,matches,other,expected", [(.0404, True, False, "passed"),
                                                             (.06, True, False, "passed_with_approximation"),
                                                             (.06, False, False, "failed"),
                                                             (.06, True, True, "failed")])
def test_g7_uses_measured_selected_collision_and_retains_other_failures(project, monkeypatch, width, matches, other, expected):
    from unienv_sim.assets import Asset
    from unienv_sim.assets.asset import _read
    from unienv_sim.assets.loaded_parity import Audit, ParityTolerances, _collisions, _publication_evidence

    p = project
    key = "mjx:physics"
    author = p.author(name="model.urdf", xml=_box_urdf(.04), attribution='modified = ["variant.urdf"]',
                      sources=f'"*" = "model.urdf"\n"{key}" = {{file = "variant.urdf", strict = false}}',
                      file_extra='"variant.urdf" = "repo:variant.urdf"', extra=f'''[variants."{key}"]
limit = "Collision limit"
generated = {{tool = "fixture", version = "1", params = {{}}}}
''')
    (author / "variant.urdf").write_text(_box_urdf(width))
    p.stage()

    def runner(tree, output, *, backends=(), host_env=()):
        if backends:
            ir = Asset.load(tree).ir
            selected = _read(tree / "variant.urdf", cached=True).ir
            handle = SimpleNamespace(source_key=key, selected_part_ir=lambda: selected)
            size = ((width if matches else .08) / 2, .02, .02)
            model = {"geoms": {"base": [{"type": "box", "size": size, "position": (0., 0., 0.),
                                        "quaternion": (1., 0., 0., 0.)}]}}
            audit = Audit("mjx", ir, ParityTolerances())
            _collisions(audit, model, seed=0)
            _publication_evidence(audit, handle, model, 0, assembled=False)
            if other:
                audit.item("inertia.mass", "base", "failed")
            audit.evidence["asset_selection"] = {key: {"source_key": key}}
            p.rows[2] = audit.result()
        return p.run(tree, output, backends=backends, host_env=host_env)

    monkeypatch.setattr(parity, "run", runner)
    report, = p.verify()
    row = report["parity"]["mjx"]
    assert row["status"] == expected, report["gates"]["G7"]
    assert report["ok"] is (expected != "failed"), report["gates"]
    observed = row["evidence"]["selected_representation"]
    metric = next(m for m in observed["canonical"]["measurements"] if m["check"] == "collision_geometry.volume")
    assert metric["expected"] != metric["actual"] and metric["rtol"] == .05


def test_g12_reports_native_composition_check_differences_under_g7(project, monkeypatch):
    from unienv_sim.assets import Asset
    from unienv_sim.assets.loaded_parity import Audit, ParityTolerances, _publication_evidence

    p = project
    arm = "robots/parts/arms/test"
    robot = "robots/assembled/test"
    p.author(id=arm, kind="arm", extra='''[interface]
role = "arm"
frames.flange = { link = "base", pose = [0, 0, 0, 1, 0, 0, 0] }
''')
    p.author(id=robot, kind="assembled", sources="", extra=f'''[composition]
root = "arm"
parts = {{ arm = "{arm}@0.1.0" }}
mounts = []
strict = false
''')
    p.stage(arm, robot)

    def runner(tree, output, *, backends=(), host_env=()):
        payload = p.run(tree, output, backends=backends, host_env=host_env)
        if backends and (tree / "composition.json").is_file():
            asset = Asset.load(tree)
            audit = Audit("mujoco", asset.ir, ParityTolerances())
            native = {"status": "failed", "differences": ["flange differs from graft"], "native_differences": []}
            handle = SimpleNamespace(selected_part_ir=lambda: asset.ir)
            _publication_evidence(audit, handle, {"realization": native}, 0, assembled=True)
            audit.evidence["part_selections"] = payload["reports"][0]["evidence"]["part_selections"]
            payload["reports"][0] = audit.result()
            write(output, payload)
        return payload

    monkeypatch.setattr(parity, "run", runner)
    report = next(row for row in p.verify() if row["id"] == robot)
    assert report["gates"]["G12"]["status"] == "passed"
    assert report["gates"]["G7"]["status"] == "failed"
    realization = report["parity"]["mujoco"]["evidence"]["realization"]
    assert realization["status"] == "failed" and realization["differences"] == ["flange differs from graft"]
    assert report["parity"]["mjx"]["evidence"]["realization"]["status"] == "not_run"


@pytest.mark.parametrize("scenario", ["variant", "within_tolerance", "missing_provenance",
                                      "unrelated_geometry", "unattributed_geometry", "missing_near_part", "empty_links"])
def test_g7_assembled_part_variant_is_scoped_to_its_graft_links(project, monkeypatch, scenario):
    """Real AssetHandle selection with a synthetic native snapshot (no simulator)."""
    from unienv_sim.assets import Asset
    from unienv_sim.assets.loaded_parity import Audit, ParityTolerances, _collisions, _publication_evidence

    p = project
    arm = "robots/parts/arms/test"
    eef = "robots/parts/eefs/test"
    robot = "robots/assembled/test"
    key = "mjx:physics"
    provenance = f'''[variants."{key}"]
limit = "Collision limit"
generated = {{tool = "fixture", version = "1", params = {{}}}}
''' if scenario != "missing_provenance" else ""
    part = p.author(id=arm, kind="arm", name="model.urdf", xml=_box_urdf(.04), attribution='modified = ["variant.urdf"]',
                    sources=f'"*" = "model.urdf"\n"{key}" = {{file = "variant.urdf", strict = false}}',
                    file_extra='"variant.urdf" = "repo:variant.urdf"', extra='''[interface]
role = "arm"
frames.flange = { link = "base", pose = [0, 0, 0, 1, 0, 0, 0] }
''' + provenance)
    width = .0404 if scenario in {"within_tolerance", "empty_links"} else .06
    (part / "variant.urdf").write_text(_box_urdf(width))
    alternate_eef = scenario in {"unattributed_geometry", "missing_near_part"}
    eef_width = .0404 if scenario == "missing_near_part" else .08 if alternate_eef else .04
    include_eef = scenario != "empty_links"
    eef_variant = ({"attribution": 'modified = ["variant.urdf"]', "file_extra": '"variant.urdf" = "repo:variant.urdf"',
                    "sources": f'"*" = "model.urdf"\n"{key}" = {{file = "variant.urdf", strict = false}}'} if alternate_eef else {})
    eef_part = p.author(id=eef, kind="eef", name="model.urdf", xml=_box_urdf(.04), **eef_variant, extra='''[interface]
role = "eef"
frames.mount = { link = "base", pose = [0, 0, 0, 1, 0, 0, 0] }
frames.tcp = { link = "base", pose = [0, 0, 0, 1, 0, 0, 0] }
''' + (provenance if alternate_eef else ""))
    if alternate_eef:
        (eef_part / "variant.urdf").write_text(_box_urdf(eef_width))
    other = f', gripper = "{eef}@0.1.0"' if include_eef else ''
    mounts = '{ child = "gripper", parent = "arm", at = "flange", prefix = "g_" }' if include_eef else ''
    p.author(id=robot, kind="assembled", sources="", extra=f'''[composition]
root = "arm"
parts = {{ arm = "{arm}@0.1.0"{other} }}
mounts = [{mounts}]
''')
    p.stage(arm, eef, robot) if include_eef else p.stage(arm, robot)

    def runner(tree, output, *, backends=(), host_env=()):
        if backends:
            asset = Asset.load(tree)
            handle = asset.handle("mjx", "physics")
            handle.prepare()
            sizes = {link.name: link.collisions[0].geometry.size for link in handle.selected_part_ir().links if link.collisions}
            if asset.composition is not None:
                assert sizes["base"][0] == width
                if include_eef:
                    assert sizes["g_base"][0] == eef_width
                if scenario == "unrelated_geometry":
                    sizes["g_base"] = (.08, .04, .04)
            model = {"geoms": {name: [{"type": "box", "size": tuple(x / 2 for x in size), "position": (0., 0., 0.),
                                       "quaternion": (1., 0., 0., 0.)}] for name, size in sizes.items()}}
            audit = Audit("mjx", asset.ir, ParityTolerances())
            _collisions(audit, model, seed=0)
            _publication_evidence(audit, handle, model, 0, assembled=asset.composition is not None)
            if alternate_eef and asset.composition is not None:
                # A complete geometry witness cannot explain a deviation whose source was not recorded.
                audit.evidence["part_selections"] = [part for part in audit.evidence["part_selections"] if part["part"] == ["arm"]]
            if scenario == "empty_links" and asset.composition is not None:
                audit.evidence["part_selections"][0]["links"] = {}
            if handle.provenance is not None:
                audit.evidence["asset_selection"] = {key: handle.provenance.to_metadata()}
            p.rows[2] = audit.result()
        return p.run(tree, output, backends=backends, host_env=host_env)

    monkeypatch.setattr(parity, "run", runner)
    reports = {report["id"]: report for report in p.verify()}
    assembly = reports[robot]
    row = assembly["parity"]["mjx"]
    assert row["variant"] in {None, "*"} and not assembly["variants"]
    if scenario in {"variant", "within_tolerance"}:
        expected = "passed_with_approximation" if scenario == "variant" else "passed"
        assert reports[arm]["parity"]["mjx"]["status"] == expected
        assert assembly["ok"] and row["status"] == expected and row["admissible"]
        used, = row["evidence"]["part_variants"]
        assert used["part"] == ["arm"] and used["variant"] == key and used["links"] == ["base"]
        assert used["ref"].startswith(f"hf://{REPOS['public']}/{arm}@0.1.0#sha256:")
        assert used["provenance"]["generated"]["tool"] == "fixture"
        observed = row["evidence"]["selected_representation"]
        assert observed["selected"]["status"] == "passed"
        assert observed["canonical"]["status"] == ("failed" if scenario == "variant" else "passed")
        p.publish()
        published = store.read_json(p.target / "packages" / robot / "0.1.0/sidecar.json")
        assert published["parity"]["mjx"]["evidence"]["part_variants"] == [used]
    else:
        assert not assembly["ok"] and assembly["gates"]["G7"]["status"] == "failed" and not row["admissible"]
        if scenario == "missing_provenance":
            assert "without variant provenance" in assembly["gates"]["G7"]["detail"]
        else:
            observed = row["evidence"]["selected_representation"]
            expected_selected = "passed" if alternate_eef or scenario == "empty_links" else "failed"
            assert observed["selected"]["status"] == expected_selected
            if scenario == "missing_near_part":
                assert reports[eef]["parity"]["mjx"]["status"] == "passed"
                assert "Missing part_selections for gripper" in assembly["gates"]["G7"]["detail"]
                with pytest.raises(ValueError, match="verification gates"):
                    p.publish()
            if scenario == "empty_links":
                assert observed["canonical"]["status"] == "passed"
                assert "non-empty graft links" in assembly["gates"]["G7"]["detail"]
                with pytest.raises(ValueError, match="verification gates"):
                    p.publish()


FRAME = '[frame]\nup = "+z"\nfront = "+x"\norigin = "base"'
FLOOR_BOX = XML.replace('size=".02 .02 .02"', 'size=".02 .02 .02" pos="0 0 .02"')


@pytest.fixture
def frame_preview(monkeypatch):
    # Gate/attestation integration needs only stable image bytes. Real
    # renderer and annotation are exercised separately with software MuJoCo.
    monkeypatch.setattr(frame_sheet, "generate", lambda asset, evidence, work, dest, **kwargs:
                        dest.write_bytes(b"synthetic frame-sheet evidence"))


@pytest.mark.parametrize("declaration,xml,expected", [
    ("", FLOOR_BOX, "missing"),
    (FRAME, XML, "failed"),
    (FRAME.replace('front = "+x"', 'front = "-x"') + '\nreason = "Legacy fixture"', FLOOR_BOX, "deviation"),
])
def test_frame_gate_advisory_then_blocks_graduation(project, frame_preview, declaration, xml, expected):
    p = project
    p.author(xml=xml, extra=declaration)
    p.stage()
    report, = p.verify()
    g13 = report["gates"]["G13"]
    assert report["ok"] and g13["status"] == "reported" and g13["evidence"]["outcome"] == expected
    p.publish()
    p.author(xml=xml, extra=declaration, version="1.0.0")
    stable = p.base / "stable"
    p.stage(out=stable)
    report, = p.verify(stable)
    assert not report["ok"] and report["gates"]["G13"]["status"] == "failed"
    with pytest.raises(ValueError, match="G13 frame verification"):
        p.publish(stable, human_validated=True, approver="UniEnvOrg maintainers")


@pytest.mark.parametrize("when", ["before", "during"])
def test_major_release_refuses_a_replaced_frame_sheet(project, frame_preview, when):
    p = project
    p.author(xml=FLOOR_BOX, extra=FRAME)
    p.stage()
    assert p.verify()[0]["ok"]
    p.publish()
    stable = p.base / "stable"
    p.author(xml=FLOOR_BOX, extra=FRAME, version="1.0.0")
    envelope, = p.stage(out=stable)
    report, = p.verify(stable)
    assert report["ok"] and report["frame_check"]["sheet"]["sha256"] == record(envelope / FRAME_SHEET)["sha256"]

    def approve(_):
        if when == "during":
            (envelope / FRAME_SHEET).write_bytes(b"replaced")
        return True

    if when == "before":
        (envelope / FRAME_SHEET).write_bytes(b"replaced")
    with pytest.raises(ValueError, match="frame-sheet.png changed"):
        release.publish(stable, catalog=p.catalog(), approve=approve, human_validated=True, approver="Maintainers")
    assert not (p.target / f"packages/{ID}/1.0.0").exists()


def test_major_release_requires_explicit_public_attestation(project, monkeypatch, capsys, frame_preview):
    p = project
    p.author(xml=FLOOR_BOX, extra=FRAME, version=None)
    envelope, = p.stage()
    assert envelope.name == "0.1.0"
    assert p.verify()[0]["ok"]
    p.publish()
    pre1 = p.target / f"packages/{ID}/0.1.0/sidecar.json"
    assert "human_validated" not in store.read_json(pre1)

    p.author(xml=FLOOR_BOX, extra=FRAME, version="1.0.1")
    skip = p.base / "skip-validation"
    p.stage(out=skip)
    assert "requires an explicit, human-validated 1.0.0" in p.verify(skip)[0]["gates"]["G8"]["detail"]

    p.author(xml=FLOOR_BOX, extra=FRAME, version="1.0.0")
    stable = p.base / "stable"
    envelope, = p.stage(out=stable)
    assert p.verify(stable)[0]["ok"]
    version = p.target / f"packages/{ID}/1.0.0/sidecar.json"
    cmd = ["publish", str(stable), "--target", p.uri]
    approval = ["--human-validated", "--approver", "UniEnvOrg maintainers"]
    monkeypatch.setattr("builtins.input", lambda _: pytest.fail("must refuse before confirmation"))
    assert main(cmd) == 1
    assert "requires --human-validated" in capsys.readouterr().err
    assert main([*cmd, "--human-validated"]) == 1
    assert not version.exists()
    assert main([*cmd, *approval, "--dry-run"]) == 0
    assert "UniEnvOrg maintainers" in capsys.readouterr().out
    assert not version.exists()
    monkeypatch.setattr("builtins.input", lambda _: "no")
    assert main([*cmd, *approval]) == 1
    assert not version.exists()
    monkeypatch.setattr("builtins.input", lambda _: "yes")
    assert main([*cmd, *approval]) == 0
    assert store.read_json(version)["human_validated"] is True
    assert store.read_json(version)["approver"] == "UniEnvOrg maintainers"
    assert "approver" not in store.read_json(envelope / "sidecar.json")
    assert store.read_json(version)["frame_sheet_confirmed"] == {"sha256": record(envelope / FRAME_SHEET)["sha256"]}

    for later_version in ("2.0.0", "2.0.0-rc1"):
        p.author(xml=FLOOR_BOX, extra=FRAME, version=later_version)
        later = p.base / later_version
        p.stage(out=later)
        assert p.verify(later)[0]["ok"]
        assert main(["publish", str(later), "--target", p.uri]) == 1
        assert "requires --human-validated" in capsys.readouterr().err
        assert not (p.target / f"packages/{ID}/{later_version}").exists()


@pytest.mark.parametrize("prior,proposed,expected", [
    (None, "1.0.0", "First published version must be 0.1.0"),
    ("0.1.0", "2.0.0", "Leaving 0.x requires"),
    ("0.1.0", "1.0.0-rc1", "Leaving 0.x requires"),
])
def test_publish_refuses_legacy_report_and_rechecks_current_index(project, monkeypatch, prior, proposed, expected, frame_preview):
    p = project
    if prior:
        p.author(version=prior, xml=FLOOR_BOX, extra=FRAME)
        p.stage()
        assert p.verify()[0]["ok"]
        p.publish()
    parent = p.catalog().snapshot("public").parent
    out = p.base / "legacy-verify"
    p.author(version=proposed, xml=FLOOR_BOX, extra=FRAME)
    envelope, = p.stage(out=out)
    # Emulate the reports produced before pre-1.0: a first 1.0.0 was mandatory,
    # and any later monotonic major jump was allowed without a graduation rule.
    with monkeypatch.context() as old:
        old.setattr(verify, "VERIFY_REPORT_SCHEMA", 1)
        old.setattr(checks, "version_transition", lambda versions, new:
                    (Version.parse(prior), "major") if prior else (None, "none"))
        report, = p.verify(out)
    assert report["ok"] and report["schema"] == 1 and report["index_parent"] == parent
    attestation = {"human_validated": True, "approver": "UniEnvOrg maintainers"}
    with pytest.raises(ValueError, match="Unsupported verify report schema"):
        p.publish(out, **attestation)
    # Even a report bearing the current schema cannot replace the index policy.
    write(envelope / REPORT, {**report, "schema": VERIFY_REPORT_SCHEMA})
    with pytest.raises(ValueError, match=expected):
        p.publish(out, **attestation)
    assert p.catalog().snapshot("public").parent == parent
    assert not (p.target / f"packages/{ID}/{proposed}").exists()


@pytest.mark.parametrize("mutation", ["plan", "catalog", "sidecar", "sidecar_and_report"])
def test_approval_callback_cannot_rebind_nested_sidecar_metadata(project, mutation, frame_preview):
    p = project
    credit = 'text = "Original attribution"'
    p.author(xml=FLOOR_BOX, extra=FRAME, attribution=credit)
    p.stage()
    assert p.verify()[0]["ok"]
    p.publish()
    parent = p.catalog().snapshot("public").parent

    stable = p.base / "stable"
    p.author(xml=FLOOR_BOX, extra=FRAME, version="1.0.0", attribution=credit)
    envelope, = p.stage(out=stable)
    assert p.verify(stable)[0]["ok"]

    catalog = p.catalog()
    before = (envelope / SIDECAR).read_bytes()
    mutate_staging = mutation in {"sidecar", "sidecar_and_report"}

    def approve(plan):
        candidate, = plan["packages"]
        if mutation == "catalog":
            _, candidate = catalog.locate(exact(candidate), p.base)
        candidate["attribution"]["text"] = "Replacement attribution"
        if mutate_staging:
            sidecar = store.read_json(envelope / SIDECAR)
            write(envelope / SIDECAR, {**sidecar, "attribution": candidate["attribution"]})
        if mutation == "sidecar_and_report":
            report = store.read_json(envelope / REPORT)
            report["inputs"][SIDECAR] = record(envelope / SIDECAR)
            report["attribution"] = candidate["attribution"]
            write(envelope / REPORT, report)
        return True

    publish = lambda: release.publish(stable, catalog=catalog, approve=approve,
                                      human_validated=True, approver="UniEnvOrg maintainers")
    version = p.target / f"packages/{ID}/1.0.0/{SIDECAR}"
    if mutate_staging:
        with pytest.raises(ValueError, match=r"sidecar\.json changed during approval"):
            publish()
        assert not version.exists()
        assert p.catalog().snapshot("public").parent == parent
    else:
        plan = publish()
        assert (envelope / SIDECAR).read_bytes() == before
        sidecar = store.read_json(version)
        assert sidecar["attribution"] == plan["packages"][0]["attribution"] == {"text": "Original attribution"}
        assert sidecar["approver"] == "UniEnvOrg maintainers" and sidecar["human_validated"] is True


@pytest.mark.parametrize("hosted", (False, True))
def test_supervised_stock_commands_and_dispatch_snapshot(project, monkeypatch, hosted):
    p = project
    p.author()
    p.stage()
    calls = []
    original = Path.cwd()
    foreign = p.base / "foreign"
    foreign.mkdir()
    monkeypatch.setenv("PYTHONPATH", "expected-path")
    host_python = str(foreign / "host-python")
    Path(host_python).symlink_to(sys.executable)

    def popen(command, *, cwd, env, stdout, stderr, start_new_session):
        backend = command[command.index("--backends") + 1]
        assert command[:5] == [sys.executable, "-m", "unienv_sim", "assets", "parity"]
        assert command[-4:] == ["--device", "cpu", "--timeout", "120.0"]
        if hosted and backend == "ovphysx":
            assert command[-6:-4] == ["--host-python", f"ovphysx={host_python}"]
        else:
            assert "--host-python" not in command
        assert cwd == original and env["PYTHONPATH"] == "expected-path"
        assert env["CUDA_VISIBLE_DEVICES"] == ""
        calls.append(backend)
        p.run(Path(command[5]), Path(command[command.index("--out") + 1]), backends=(backend,))
        class Child:
            pid = 12345
            polls = 0

            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

            def poll(self):
                self.polls += 1
                return 0 if self.polls > 1 else None

        return Child()

    monkeypatch.setattr(parity.subprocess, "Popen", popen)
    monkeypatch.setattr(parity, "sleep", lambda _: None)
    observed = []
    cells = dict.fromkeys(parity.BACKENDS, parity.Cell(sys.executable, "cpu", (("CUDA_VISIBLE_DEVICES", ""),)))
    if hosted:
        from dataclasses import replace

        cells["ovphysx"] = replace(cells["ovphysx"], host_python=host_python)

    def before(backend):
        monkeypatch.chdir(foreign)
        monkeypatch.setenv("PYTHONPATH", str(foreign))
        policy.cells = {}

    policy = parity.SupervisedRunner(cells, before=before, observe=lambda *args: observed.append(args))
    first, = p.verify(supervisor=policy)
    monkeypatch.chdir(original)
    monkeypatch.setenv("PYTHONPATH", "expected-path")
    assert first["ok"]
    assert all(cell == {'mode': 'fresh'} for cell in p.publish(dry_run=True)['g7_cells'][ID].values())
    assert calls == list(parity.BACKENDS) and observed == [(b, 12345) for b in calls]


def test_supervisor_cannot_supply_a_launcher_or_accept_rows_after_a_stop(project, monkeypatch):
    p = project
    p.author()
    p.stage()
    cells = dict.fromkeys(parity.BACKENDS, parity.Cell(sys.executable, "cpu"))
    with pytest.raises(TypeError):
        parity.SupervisedRunner(cells, lambda *args: 0)  # Former replacement launcher.
    stopped = []

    class Child:
        pid = 12345
        returncode = None

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def poll(self):
            return self.returncode

        def terminate(self):
            stopped.append(self.pid)
            self.returncode = -15

        def wait(self, **kwargs):
            return self.returncode

    def popen(command, **kwargs):
        # Valid-looking rows already hit disk, then the supervisor stops the
        # process. Verification must discard them rather than cache a pass.
        p.run(Path(command[5]), Path(command[command.index("--out") + 1]),
              backends=(command[command.index("--backends") + 1],))
        return Child()

    monkeypatch.setattr(parity.subprocess, "Popen", popen)
    result, = p.verify(supervisor=parity.SupervisedRunner(cells, observe=lambda backend, pid: True))
    assert stopped == [12345] and not result["ok"]
    assert "stopped its child" in result["gates"]["G7"]["detail"]


@pytest.mark.parametrize("scenario", ["strict", "no_declaration", "wrong_lock", "wrong_worker", "changed_collision", "changed_pair",
                                      "ignored_filter", "native_geom", "native_material", "bad_response"])
def test_g7_strict_supplied_usd_requires_locked_worker_proof(project, monkeypatch, scenario):
    pytest.importorskip("pxr")
    import json
    from hashlib import sha256

    from pxr import Sdf, Usd, UsdGeom, UsdPhysics, UsdShade
    from unienv_sim.assets import Asset
    from unienv_sim.assets.composition import Composition

    p = project
    arm, robot = "robots/parts/arms/test", "robots/assembled/test"
    key = "ovphysx:physics"
    extra_box = '<collision name="other"><origin xyz="0 .15 0"/><geometry><box size=".04 .04 .04"/></geometry></collision>'
    base = _box_urdf(.04).replace('</link></robot>', extra_box + '</link>')
    tip = _box_urdf(.04).split('<link name="base">', 1)[1].replace('</robot>', '')
    # Use siblings so the pair is eligible even with the default adjacent-link filter.
    urdf = base.replace('<robot name="test">', '<robot name="test"><link name="root"/>')
    urdf += '<link name="tip">' + tip + ''.join(
        f'<joint name="slide_{link}" type="prismatic"><parent link="root"/><child link="{link}"/>'
        f'<origin xyz="0 0 {z}"/><axis xyz="1 0 0"/><limit lower="-.3" upper=".3"/></joint>'
        for link, z in (("base", 0), ("tip", .15))) + '</robot>'
    part = p.author(id=arm, kind="arm", name="model.urdf", xml=urdf, extra='''[interface]
role = "arm"
frames.flange = { link = "base", pose = [0, 0, 0, 1, 0, 0, 0] }
''')
    (part / 'manifest.json').write_text(json.dumps({"sources": {"*": "model.urdf"}, "interface": {
        "role": "arm", "frames": {"flange": {"link": "base"}}}}))
    asset = Asset.compose(Composition("arm", {"arm": Asset.load(part)}, ()), name="test")
    usd = asset.export("usd", p.base / "supplied", role="physics").path
    stage = Usd.Stage.Open(str(usd))
    shapes = [prim for prim in stage.Traverse() if prim.HasAPI(UsdPhysics.CollisionAPI)]
    assert len(shapes) == 3
    if scenario == "changed_collision":
        cube = UsdGeom.Cube(shapes[0])
        cube.GetSizeAttr().Set(cube.GetSizeAttr().Get() * 2)
    elif scenario in {"changed_pair", "ignored_filter"}:
        target = shapes[2].GetPath() if scenario == "changed_pair" else Sdf.Path("/NoCollider")
        UsdPhysics.FilteredPairsAPI.Apply(shapes[0]).CreateFilteredPairsRel().AddTarget(target)
    elif scenario == "native_geom":
        shapes[0].AddAppliedSchema("MjcGeomAPI")
        shapes[0].CreateAttribute("mjc:solref", Sdf.ValueTypeNames.Double2, custom=False).Set((-.05, -.02))
    elif scenario == "native_material":
        material = UsdShade.Material.Define(stage, "/NativeContactMaterial")
        material.GetPrim().CreateAttribute("physxMaterial:frictionCombineMode", Sdf.ValueTypeNames.Token).Set("multiply")
        UsdShade.MaterialBindingAPI.Apply(shapes[0]).Bind(material, materialPurpose="physics")
    stage.GetRootLayer().Save()
    files = {"asset.usda": sha256(usd.read_bytes()).hexdigest()}
    digest = "0" * 64 if scenario == "wrong_lock" else files["asset.usda"]
    declaration = '' if scenario == "no_declaration" else f'''
[variants."{key}".realization]
tool = "fixture"
version = "1"
recipe = "strict USD transport"
author = "UniEnv"
license = "MIT"
files = {{ "asset.usda" = "{digest}" }}
'''
    authored = p.author(id=robot, kind="assembled", name="asset.usda", xml=usd.read_text(),
                        sources=f'"{key}" = "asset.usda"', extra=f'''[composition]
root = "arm"
parts = {{ arm = "{arm}@0.1.0" }}
mounts = []
''' + declaration)
    # The supplied file is the only physics USD; all recipe part pins are intact.
    assert (authored / usd.name).read_bytes() == usd.read_bytes()
    p.stage(arm, robot)

    def runner(tree, output, *, backends=(), host_env=()):
        payload = p.run(tree, output, backends=backends, host_env=host_env)
        if backends and (tree / "composition.json").is_file():
            row = next(r for r in payload['reports'] if r['backend'] == 'ovphysx')
            evidence = row['evidence']
            evidence['asset_selection'] = {key: {'source_key': key, 'native': True}}
            evidence['part_selections'][0]['source_key'] = None
            worker_files = {"asset.usda": "1" * 64} if scenario == "wrong_worker" else files
            evidence['realization'] = {'status': 'passed', 'differences': [], 'native_differences': [],
                                       'supplied': {'source_key': key, 'files': worker_files}}
            row['checks'] = {'native_build': {'passed': 1}, 'actuator_response': {'passed': 1},
                             'collision_geometry': {'unavailable': 1}}
            row['status'] = 'incomplete'
            row['items'] = [{'check': 'collision_geometry', 'status': 'unavailable', 'cause': 'coverage',
                             'detail': 'PhysX tensor view does not expose cooked hulls',
                             'ledger_key': 'asset_parity.cooked_collision_readback'}]
            if scenario == 'bad_response':
                row.update(status='failed', items=[{'check': 'actuator_response', 'status': 'failed', 'cause': 'unexplained'}])
            write(output, payload)
        return payload

    monkeypatch.setattr(parity, 'run', runner)
    report = next(row for row in p.verify() if row['id'] == robot)
    assert report['gates']['G7']['status'] == ('passed' if scenario == 'strict' else 'failed'), report['gates']
    row = report['parity']['ovphysx']
    if scenario == 'strict':
        assert row['admissible'] and row['status'] == 'passed' and row['inspection_notes']
        assert row['evidence']['realization_provenance']['files'] == files
    else:
        assert {
            'no_declaration': 'without variant provenance',
            'wrong_lock': 'do not match the supplied USD closure',
            'wrong_worker': 'lacks matching native proof',
            'changed_collision': 'changes canonical collider geometry',
            'changed_pair': 'changes canonical collider geometry, contact parameters, or pair eligibility',
            'ignored_filter': 'cannot certify collision equivalence: usd_filtered_pair',
            'native_geom': 'unverified native collision/contact API',
            'native_material': 'unverified native collision/contact opinion',
            'bad_response': 'failed (unexplained) is not admissible',
        }[scenario] in report['gates']['G7']['detail']


def test_locked_mdl_shader_closure_is_text_screened_and_never_archived(project, monkeypatch):
    pytest.importorskip("pxr")
    p = project
    p.author(name="model.usda", xml='''#usda 1.0
(
    defaultPrim = "Box"
)
def Cube "Box" {
    string prim = "/RootNode"
    asset info:mdl:sourceAsset = @shaders/OmniPBR.mdl@
}
''', extra=external_spec("hf://datasets/org/test").replace('mount = "vendor"', 'mount = "shaders"').replace('*.obj', '*.mdl'))
    content = {"OmniPBR.mdl": b"/* locked shader */\nimport Helper::*;\n", "Helper.mdl": b"mdl 1.5;\n"}
    monkeypatch.setattr(external, "list_external", lambda spec: sorted(content))

    @contextmanager
    def opened(spec, name):
        assert spec.rev == REV
        yield io.BytesIO(content[name])

    monkeypatch.setattr(external, "open_external", opened)
    envelope, = p.stage()
    report, = p.verify(backends=())
    assert report["gates"]["G2"]["status"] == report["gates"]["G10"]["status"] == "passed"
    with ZipFile(envelope / "package.zip") as archive:
        assert not any(name.endswith(".mdl") for name in archive.namelist())
    tree = envelope / "tree"
    with pytest.raises(ValueError, match="File type or name"):
        checks.privacy(tree, ["shaders/OmniPBR.mdl"])
    from unienv_sim.assets.manifest import read_manifest

    manifest = read_manifest(tree)
    (tree / "shaders/Helper.mdl").write_text('string source = "/home/vendor/private.png";')
    with pytest.raises(ValueError, match="Private path"):
        checks.privacy(tree, ["shaders/Helper.mdl"], external={"shaders/Helper.mdl"})
    (tree / "shaders/Helper.mdl").unlink()
    with pytest.raises(ValueError, match="Missing dependency shaders/Helper.mdl"):
        checks.closure(manifest, report["file_licenses"])


def test_layout_pins_and_resolves_parts_without_running_g7(project, monkeypatch):
    import huggingface_hub
    from unienv_sim_assets import IntegrityError, resolve
    from unienv_sim_assets.layout import read_layout

    p = project
    shell, fixture, room = 'scenes/test', 'fixtures/test', 'layouts/test'
    p.author(id=shell, kind='scene')
    p.author(id=fixture, kind='fixture')
    folder = p.author(id=room, kind='layout', name='layout.json', xml='''{
      "version": 1, "shell": {"ref": "scenes/test@0.1.0"},
      "fixtures": {"cabinet": {"ref": "fixtures/test@^0.1"}},
      "receptacles": {"top": {"entity": "cabinet", "size": [1, 1, 0.05]}}
    }''', attribution='notices = ["NOTICE.md", "LICENSE-MIT", "NOTICE.txt"]',
                      file_extra='"NOTICE.md" = "repo:NOTICE.md"\n"LICENSE-MIT" = "repo:LICENSE-MIT"\n'
                                 '"NOTICE.txt" = "repo:NOTICE.txt"')
    (folder / 'NOTICE.md').write_text('[UniEnv](https://example.org) room attribution.\n')
    (folder / 'LICENSE-MIT').write_text('MIT licence notice.\n')
    (folder / 'NOTICE.txt').write_text('v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n')  # Inert, not format-sniffed.
    *_, envelope = p.stage(room, shell, fixture)
    locked = read_layout(envelope / 'tree/layout.json', pinned=True)
    assert locked.parts == store.read_json(envelope / 'sidecar.json')['parts']
    assert all('@0.1.0#sha256:' in ref for ref in locked.parts.values())
    with pytest.raises(FileNotFoundError, match='Part must be published'):
        p.stage(room, out=p.base / 'missing')

    def run(tree, *args, **kwargs):
        assert not (tree / 'layout.json').exists(), 'layout G7 must not run'
        return p.run(tree, *args, **kwargs)

    monkeypatch.setattr(parity, 'run', run)
    hub = FakeHub(p.base / 'hf')
    tag = 'release/2026-12-08+mirror'
    monkeypatch.setattr(release, '_release', lambda *_: tag)
    monkeypatch.setattr(huggingface_hub, 'HfApi', lambda: hub)
    monkeypatch.setattr(huggingface_hub, 'hf_hub_download', hub.download)
    monkeypatch.setenv('UNIENV_SIM_CACHE', str(p.base / 'cache'))
    rows = verify.verify(p.out, catalog=Catalog('public'), backends=parity.BACKENDS, ovrtx_store=p.base / 'renders')
    assert all(row['ok'] for row in rows)
    report, = [row for row in rows if row['id'] == room]
    assert report['gates']['G7']['status'] == 'skipped' and report['parity'] == {}
    with pytest.raises(FileNotFoundError, match='Part must be published'):
        release.publish(envelope, catalog=Catalog('public'), create_repo=True, approve=lambda _: True)
    release.publish(p.out, catalog=Catalog('public'), create_repo=True, approve=lambda _: True)
    pkg = resolve(f'hf://{REPOS["public"]}/{room}@0.1.0', strict=True)
    assert pkg.release == tag and read_layout(pkg.path / 'layout.json', pinned=True) == locked
    assert resolve(pkg.ref, offline=True, strict=True) == pkg
    assert all(resolve(ref, offline=True, strict=True).id in {shell, fixture} for ref in locked.parts.values())
    local = p.base / 'local'
    shutil.copytree(envelope / 'tree', local / room)
    monkeypatch.setenv('UNIENV_SIM_ASSETS_LOCAL', str(local))
    assert resolve(f'local://{room}@0.1.0', offline=True, strict=True).digest == pkg.digest

    # A revision rejected in an existing cache must not install fresh either.
    repo = REPOS['public']
    bad_tag = '<mujoco model="embedded"/>'
    hub.refs[repo, bad_tag] = hub.refs[repo, tag]
    path = hub.root / repo / hub.head[repo] / 'index.json'
    index = store.read_json(path)
    index['packages'][room]['0.1.0']['release'] = bad_tag
    write(path, index)
    monkeypatch.setenv('UNIENV_SIM_CACHE', str(p.base / 'fresh-cache'))
    with pytest.raises(IntegrityError, match='Invalid layout release revision'):
        resolve(pkg.ref, strict=True)
    assert not (store.repo_store(repo) / room / '0.1.0').exists()


@pytest.mark.parametrize('invalid, detail', [
    ('"initial_open": {"not_a_joint": 0.4}', 'bounded scalar joint'),
    ('"pose": {"quat": [2, 0, 0, 0]}', 'unit wxyz'),
    ('"initial_open": {"hinge": 1.1}', r'\[0, 1\]'),
])
def test_layout_rejects_invalid_placements(project, invalid, detail):
    p = project
    p.author(id='scenes/test', kind='scene')
    p.author(id='fixtures/test', kind='fixture')
    p.author(id='layouts/test', kind='layout', name='layout.json', xml='''{
      "version": 1, "shell": {"ref": "scenes/test@0.1.0"},
      "fixtures": {"cabinet": {"ref": "fixtures/test@0.1.0", ''' + invalid + '}}}')
    ids = ('layouts/test', 'scenes/test', 'fixtures/test')
    if invalid.startswith('"initial_open": {"not_a_joint"'):
        *_, room = p.stage(*ids)
        rows = p.verify()
        report, = [row for row in rows if row['id'] == 'layouts/test']
        assert not report['ok'] and detail in report['gates']['G12']['detail']
    else:
        with pytest.raises(ValueError, match=detail):
            p.stage(*ids)


def test_legacy_layout_baking_is_explicit_and_preserves_placement(tmp_path):
    from unienv_sim_assets.layout import read_layout

    script = Path(__file__).resolve().parents[3] / 'tools/scripts/bake_room_layouts.py'
    layout, mapping, output = [tmp_path / f'{name}.json' for name in ('legacy', 'mapping', 'layout')]
    write(layout, {'shell_id': None, 'room_size': [3, 2.5, 1.6], 'furniture': [
        {'source': 'procedural', 'object_id': 'drawer', 'pos': [.2, -.1, 0], 'yaw': 1.25,
         'initial_open': {'drawer_slide': .4}}]})
    write(mapping, {'shells': {'procedural': 'scenes/room_shell@0.1.0'}, 'fixtures': {}})
    command = [sys.executable, str(script), str(layout), str(mapping), str(output)]
    result = subprocess.run(command, capture_output=True, text=True)
    assert result.returncode != 0 and 'procedural/drawer' in result.stderr and not output.exists()
    write(mapping, {'shells': {'procedural': 'scenes/room_shell@0.1.0'},
                    'fixtures': {'procedural/drawer': 'fixtures/ours/simple_drawer_1@0.1.0'}})
    subprocess.run(command, check=True)
    recipe = read_layout(output)
    drawer, = recipe.fixtures
    assert drawer.pose.position == (.2, -.1, 0.) and drawer.yaw == 1.25
    assert drawer.initial_open == {'drawer_slide': .4}


def test_layout_resolver_refuses_part_pin_not_in_inventory(project):
    from unienv_sim_assets import IntegrityError
    from dataclasses import replace
    from unienv_sim_assets.licenses import LicensePolicy
    from unienv_sim_assets.ref import parse_ref
    from unienv_sim_assets.resolver import _remote_candidate, _validate_tree

    p = project
    p.author(id='scenes/test', kind='scene')
    p.author(id='layouts/test', kind='layout', name='layout.json',
             xml='{"version": 1, "shell": {"ref": "scenes/test@0.1.0"}, "fixtures": {}}')
    *_, layout = p.stage('layouts/test', 'scenes/test')
    sidecar = store.read_json(layout / 'sidecar.json')
    ref = parse_ref(exact(sidecar))
    candidate = _remote_candidate(ref.repo, ref, Version.parse(ref.spec), 'test', ref.digest, sidecar, LicensePolicy(True))
    candidate = replace(candidate, sidecar={'sidecar': sidecar})
    _validate_tree(layout / 'tree', candidate)
    with pytest.raises(IntegrityError, match='Recipe parts do not match'):
        _validate_tree(layout / 'tree', replace(candidate, parts={}))


_LAYOUT_RECIPE = '{"version": 1, "shell": {"ref": "scenes/test@0.1.0"}, "fixtures": {}}'


@pytest.mark.parametrize('name, notice, extra, detail', [
    ('extra.xml', '', '', 'only layout.json'),
    ('extra.xml', 'notices = ["extra.xml"]', '', 'plain root-level license or notice files'),
    ('NOTICE.txt', 'notices = ["NOTICE.txt"]', '', 'must not begin with markup'),
    ('NOTICE.md', 'notices = ["NOTICE.md"]', '', 'without control characters'),
    ('LICENSE-MIT', 'notices = ["LICENSE-MIT"]', '', 'exceeds 64 KiB'),
    (None, '', external_spec(), 'cannot contain external payloads'),
])
def test_layout_stage_rejects_physics_payload(project, name, notice, extra, detail):
    p = project
    p.author(id='scenes/test', kind='scene')
    author = p.author(id='layouts/test', kind='layout', name='layout.json', xml=_LAYOUT_RECIPE,
                      attribution=notice, extra=extra, file_extra=f'"{name}" = "repo:{name}"' if name else '')
    if name:
        contents = {'NOTICE.txt': '\ufeff \n' + XML, 'NOTICE.md': 'broken\x00notice', 'LICENSE-MIT': 'a' * 65537}
        (author / name).write_text(contents.get(name, XML))
    with pytest.raises(ValueError, match=detail):
        p.stage('layouts/test', 'scenes/test')


@pytest.mark.parametrize('name', ['extra.xml', 'NOTICE.txt', 'package.json', 'raw package.json', 'manifest.json'])
def test_verify_and_resolve_refuse_preexisting_layout_with_invalid_payload(project, monkeypatch, name):
    from unienv_sim_assets import IntegrityError, resolve
    from unienv_sim_assets.spec import _json_bytes, package_digest

    p = project
    p.author(id='scenes/test', kind='scene')
    room = 'layouts/test'
    author = p.author(id=room, kind='layout', name='layout.json', xml=_LAYOUT_RECIPE,
                      attribution='notices = ["NOTICE.txt"]', file_extra='"NOTICE.txt" = "repo:NOTICE.txt"')
    (author / 'NOTICE.txt').write_text('Copyright 2026 UniEnv contributors. Licensed under MIT.\n')
    shell, envelope = p.stage(room, 'scenes/test')
    report, = [row for row in p.verify() if row['id'] == room]
    assert report['ok'] and report['gates']['G7']['status'] == 'skipped', report['gates']
    tree = envelope / 'tree'
    # Simulate an already-staged package from the old pipeline, with valid hashes
    # and a deterministic archive. The semantic payload policy must still reject it.
    if name == 'extra.xml':
        for folder in (author, envelope):
            toml = folder / 'package.toml'
            toml.write_text(toml.read_text().replace('[files]\n', '[files]\n"extra.xml" = "repo:extra.xml"\n'))
    manifest = store.read_json(tree / 'manifest.json')
    meta = store.read_json(tree / 'package.json')
    if name in ('extra.xml', 'NOTICE.txt'):
        (tree / name).write_text('\ufeff \n' + XML if name == 'NOTICE.txt' else XML)
        manifest['hashes'][name] = record(tree / name)['sha256']
        manifest['licenses'][name] = meta['licenses'][name] = 'MIT'
    elif name == 'package.json':
        meta['unexpected'] = XML
    elif name == 'manifest.json':
        # Old core accepted an arbitrary manifest package provenance object.
        manifest['package'] = {'unexpected': XML}
    (tree / 'package.json').write_bytes(XML.encode() if name == 'raw package.json' else _json_bytes(meta))
    manifest['hashes']['package.json'] = record(tree / 'package.json')['sha256']
    write(tree / 'manifest.json', manifest)
    sidecar = store.read_json(envelope / SIDECAR)
    files = sidecar['files'] = {f.name: record(f) for f in tree.iterdir()}
    hashes = {key: row['sha256'] for key, row in files.items()}
    sidecar['digest'] = package_digest(hashes)
    sidecar['file_licenses'] = meta['licenses']
    sidecar['manifest'] = stage.sidecar_manifest(manifest, sidecar)
    (envelope / 'package.zip').unlink()
    sidecar['archives'] = pack_tree(tree, files, envelope)
    write(envelope / SIDECAR, sidecar)
    write(envelope / 'package.lock.json', {'digest': sidecar['digest'], 'files': hashes,
                                           'external': {}, 'parts': sidecar['parts']})
    gate, detail = {
        'extra.xml': ('G11', 'only layout.json'),
        'NOTICE.txt': ('G1', 'must not begin with markup'),
        'package.json': ('G1', 'layout package.json:.*unknown fields'),
        'raw package.json': ('G1', 'Expecting value'),
        'manifest.json': ('G1', 'layout manifest.json:.*unknown fields'),
    }[name]
    # A previously passing, input-bound report is not enough to publish it now.
    report.update(digest=sidecar['digest'], file_licenses=sidecar['file_licenses'],
                  inputs={n: record(envelope / n) for n in (SIDECAR, 'package.lock.json', 'package.toml')})
    write(envelope / REPORT, report)
    with pytest.raises(ValueError, match=detail):
        p.publish(envelope, dry_run=True)
    report, = [row for row in p.verify() if row['id'] == room]
    assert not report['ok'] and report['gates'][gate]['status'] == 'failed'
    import re

    assert re.search(detail, report['gates'][gate]['detail'])
    assert report['gates']['G7']['status'] == 'blocked'

    # The resolver must independently reject the same package, including in an
    # offline cache populated by the old installer and with strict=False.
    from unienv_sim_assets.ref import parse_ref

    monkeypatch.setenv('UNIENV_SIM_CACHE', str(p.base / 'cache'))
    ref = parse_ref(exact(sidecar))
    for package in (shell, envelope):
        row = store.read_json(package / SIDECAR)
        pin = parse_ref(exact(row))
        installed = store.repo_store(pin.repo) / pin.id / pin.spec
        shutil.copytree(package / 'tree', installed)
        write(installed / store.SIDECAR, {'release': 'old-install', 'sidecar': row})
        write(installed / store.STAMP, {'digest': pin.digest, 'files': store._file_stats(installed)})
    with pytest.raises(IntegrityError, match=detail):
        resolve(str(ref), offline=True, strict=False)
    local = p.base / 'local'
    shutil.copytree(tree, local / room)
    monkeypatch.setenv('UNIENV_SIM_ASSETS_LOCAL', str(local))
    with pytest.raises(IntegrityError, match=detail):
        resolve(f'local://{room}@0.1.0', offline=True)


@pytest.mark.parametrize('name, detail', [
    (store.STAMP, 'Invalid layout .complete schema'),
    (store.SIDECAR, 'Invalid layout .sidecar.json schema'),
    ('.last-use', 'Layout .last-use must be empty'),
    ('embedded sidecar', 'layout sidecar:.*unknown fields'),
    ('invalid release', 'Invalid layout release revision'),
])
def test_layout_cache_rejects_payload_in_bookkeeping(project, monkeypatch, name, detail):
    from unienv_sim_assets import IntegrityError, resolve
    from unienv_sim_assets.ref import parse_ref

    p = project
    room = 'layouts/test'
    p.author(id='scenes/test', kind='scene')
    p.author(id=room, kind='layout', name='layout.json', xml=_LAYOUT_RECIPE)
    monkeypatch.setenv('UNIENV_SIM_CACHE', str(p.base / 'cache'))
    for envelope in p.stage(room, 'scenes/test'):
        sidecar = store.read_json(envelope / SIDECAR)
        ref = parse_ref(exact(sidecar))
        installed = store.repo_store(ref.repo) / ref.id / ref.spec
        shutil.copytree(envelope / 'tree', installed)
        write(installed / store.SIDECAR, {'release': 'test', 'sidecar': sidecar})
        write(installed / store.STAMP, {'digest': ref.digest, 'files': store._file_stats(installed)})
        if ref.id == room:
            layout_ref, root = ref, installed
    assert resolve(str(layout_ref), offline=True, strict=True).path == root
    if name == '.last-use':
        (root / name).write_text(XML)
    else:
        path = root / (store.SIDECAR if name in ('embedded sidecar', 'invalid release') else name)
        record = store.read_json(path)
        if name == 'invalid release':
            record['release'] = '<mujoco model="embedded"/>'
        else:
            (record['sidecar'] if name == 'embedded sidecar' else record)['surprise'] = XML
        write(path, record)
    with pytest.raises(IntegrityError, match=detail):
        resolve(str(layout_ref), offline=True, strict=True)

    # A local source tree is not a store entry: no hidden bookkeeping is allowed.
    local = p.base / 'local'
    shutil.copytree(root, local / room)
    monkeypatch.setenv('UNIENV_SIM_ASSETS_LOCAL', str(local))
    with pytest.raises(IntegrityError, match='only layout.json'):
        resolve(f'local://{room}@0.1.0', offline=True, strict=True)


@pytest.mark.parametrize('name', ['LICENSE.rst', 'NOTICE.rst'])
def test_non_layout_legal_basename_accepts_rst(project, name):
    author = project.author(file_extra=f'"{name}" = "repo:{name}"', attribution=f'notices = ["{name}"]')
    (author / name).write_text('Copyright 2026 UniEnv contributors. Licensed under MIT.\n')
    project.stage()
    report, = project.verify()
    assert report['ok'], report['gates']


def test_g6_reuses_already_read_sources_but_checks_unselected_ranked_options(tmp_path, monkeypatch):
    from unienv_sim.assets import asset as asset_mod

    for file in ("canonical.urdf", "alternate.urdf"):
        (tmp_path / file).write_text('<robot name="test"><link name="root"/></robot>')
    write(tmp_path / "manifest.json", {"sources": {"*": {"options": [
        {"priority": 0, "file": "canonical.urdf"}, {"priority": 1, "file": "alternate.urdf"},
    ]}}})
    original = asset_mod._read
    parsed = []

    def read(path, **kwargs):
        parsed.append(path.name)
        return original(path, **kwargs)

    monkeypatch.setattr(asset_mod, "_read", read)
    monkeypatch.setattr(checks, "_read", read)
    checks.canonical(tmp_path, "object", {})
    assert sorted(parsed) == ["alternate.urdf", "canonical.urdf"]


ALIAS = 'objects/ycb/half'


def _alias(project, name=ALIAS, *, target=ID, scale=.5, mass=None, kind='object'):
    root = project.library / name
    root.mkdir(parents=True)
    (root / 'DERIVATION.md').write_text('Uniform duplicate of the original.')
    (root / 'package.toml').write_text(f'''id = "{name}"
kind = "{kind}"
version = "0.1.0"
[alias]
of = "hf://{REPOS['public']}/{target}@0.1.0"
scale = {scale}
{f"mass = {mass}" if mass is not None else ""}
[files]
"DERIVATION.md" = "repo:DERIVATION.md"
[licenses]
"**" = "MIT"
[metadata]
scale = 1.0
''')


def test_alias_flow(project, monkeypatch):
    from unienv_sim_assets import resolver
    from unienv_sim_assets.errors import IntegrityError, PackageNotFound
    from unienv_sim_assets.spec import package_digest

    p = project
    p.author()
    _alias(p)
    with pytest.raises(PackageNotFound):
        p.stage(ID, ALIAS, out=p.base / 'unpublished')
    original, = p.stage()
    p.verify()
    p.publish()
    target = store.read_json(original / SIDECAR)
    pin = exact(target)
    other = 'objects/ycb/duplicate'
    _alias(p, other, scale=1.)
    out = p.base / 'aliases'
    weighed_id = 'objects/ycb/weighed'
    _alias(p, weighed_id, mass=.3)
    half, same, weighed = p.stage(ALIAS, other, weighed_id, out=out)
    sidecar = store.read_json(half / SIDECAR)
    assert sidecar['parts'] == {'alias': pin}
    assert sidecar['manifest']['alias'] == {'of': pin, 'scale': .5}
    assert 'sources' not in sidecar['manifest'] and 'model.xml' not in sidecar['files']
    hashes = store.Inventory.read(sidecar).hashes
    assert package_digest(hashes, alias_parts={'alias': pin}) == sidecar['digest']
    wrong = pin.split('#')[0] + '#sha256:' + '0' * 64
    assert package_digest(hashes, alias_parts={'alias': wrong}) != sidecar['digest']
    with pytest.raises(ValueError, match='digest'):
        package_digest(hashes, alias_parts={'alias': pin.split('#')[0]})
    assert ovrtx.render_key(sidecar, p.catalog(), p.base) == target['digest'][7:]
    for report in p.verify(out):
        assert report['ok'], {k: v for k, v in report['gates'].items() if v['status'] == 'failed'}
        assert all(report['gates'][k]['status'] == 'passed' for k in ('G1', 'G12', 'G6', 'G7', 'G8'))
        assert report['gates']['G13']['status'] in ('passed', 'reported')
        bound = .02 if report['id'] == other else .01
        assert report['gates']['G13']['evidence']['bounds_m'] == [[-bound] * 3, [bound] * 3]
    p.publish(out, dry_run=True)
    p.publish(out)
    chain = 'objects/ycb/chain'
    _alias(p, chain, target=ALIAS)
    with pytest.raises(ValueError, match='chains'):
        p.stage(chain, out=p.base / 'chain')
    _alias(p, 'fixtures/ycb/mismatch', kind='fixture')
    with pytest.raises(ValueError, match='kind'):
        p.stage('fixtures/ycb/mismatch', out=p.base / 'mismatch')
    monkeypatch.setattr(store, 'cache_home', lambda: p.base / 'cache')

    def download(repo, filename, revision, token, destination):
        destination.mkdir(exist_ok=True, parents=True)
        return shutil.copyfile(p.target / filename, destination / Path(filename).name)

    monkeypatch.setattr(resolver, '_download', download)
    ref = exact(sidecar)
    alias = resolver.load(ref, offline=False, strict=True)
    assert alias.intrinsic_scale == .5
    assert alias.manifest.package['ref'] == ref
    assert alias.manifest.package['alias_of'] == pin
    assert resolver.load(ref, offline=True, strict=True).intrinsic_scale == .5
    plain = resolver.load(pin, offline=True, strict=True)
    duplicate = resolver.load(exact(store.read_json(same / SIDECAR)), offline=False, strict=True)
    assert duplicate.intrinsic_scale == plain.intrinsic_scale == 1.
    assert duplicate.sources == plain.sources and duplicate.ir == plain.ir
    with pytest.raises(IntegrityError):
        resolver.load(wrong, offline=False, strict=True)
    listed = resolver.load(exact(store.read_json(weighed / SIDECAR)), offline=False, strict=True)
    assert listed.intrinsic_mass == .3 and alias.intrinsic_mass is plain.intrinsic_mass is None
    _check_alias_size(alias, duplicate, listed)
    from unienv_sim_assets.bump import required_bump

    assert required_bump(plain, duplicate).required == 'none'
    assert required_bump(plain, alias).required != 'none'
    assert required_bump(alias, listed).required != 'none'

    # A local recipe cannot bypass the same policy by pinning a second alias or a wrong digest.
    local = p.base / 'local'
    monkeypatch.setenv('UNIENV_SIM_ASSETS_LOCAL', str(local))
    tree = shutil.copytree(half / 'tree', local / chain)
    meta, manifest = (store.read_json(tree / name) for name in ('package.json', 'manifest.json'))
    meta['id'] = chain
    for invalid, match in ((ref, 'chains'), (wrong, 'digest')):
        meta['alias']['of'] = manifest['alias']['of'] = invalid
        write(tree / 'package.json', meta)
        manifest['hashes']['package.json'] = record(tree / 'package.json')['sha256']
        write(tree / 'manifest.json', manifest)
        with pytest.raises(IntegrityError, match=match):
            resolver.load(f'local://{chain}@0.1.0', offline=True, strict=True)


def _check_alias_size(alias, duplicate, listed):
    from contextlib import closing

    from unienv_sim import (
        Asset,
        ObjectSlot,
        ObjectSpec,
        RobotSpec,
        SceneSpec,
        make_world,
    )
    from unienv_sim.assets.loaded_parity import run_loaded
    from unienv_sim.conformance.scenes import initialize
    from unienv_sim.scene.dist import Fixed

    assert Asset.from_dict(alias.to_dict()).intrinsic_scale == .5
    assert alias.intrinsic_ir.links[-1].inertial.mass == pytest.approx(.125)
    assert listed.intrinsic_ir.links[-1].inertial.mass == pytest.approx(.3)
    for asset, scale, mass, size, expected in ((alias, 2., None, .02, 1.), (alias, 1., None, .01, .125),
                                                (alias, 1., 7., .01, 7.), (duplicate, 1., None, .02, 1.),
                                                (listed, 1., None, .01, .3), (listed, 2., None, .02, 2.4),
                                                (listed, 1., 2., .01, 2.)):
        scene = SceneSpec(.01, objects=[ObjectSpec('box', asset, scale=scale, mass=mass)])
        with closing(make_world(scene, physics='mujoco', render=False, device='cpu')) as world:
            initialize(world, seed=0)
            model, _ = world.native
            assert model.body_mass.sum() == pytest.approx(expected)
            assert model.geom_size[-1] == pytest.approx([size] * 3)
            row = world.build_report()['assets_provenance']['mujoco:physics']['box']
            assert row['intrinsic_scale'] == asset.intrinsic_scale and row['object_scale'] == scale
            assert row['effective_scale'] == scale * asset.intrinsic_scale
            assert row['alias_of'] == asset.manifest.package['alias_of']
            assert row['mass_source'] == ('object_spec' if mass else 'alias_listing' if asset is listed else 'density_scaled')
            assert model.body_inertia[-1] == pytest.approx([expected * (size * 2) ** 2 / 6] * 3)
            assert scene.objects[0].scale == scale and scene.objects[0].mass == mass
            recorded, = world.recorded_scene().objects
            assert recorded.scale == scale and recorded.mass == mass
    choice = ObjectSpec('box', alias, scale=Fixed(2.))
    scene = SceneSpec(.01, slots=[ObjectSlot('slot', [choice], mode='reload')])
    with closing(make_world(scene, physics='mujoco', render=False, device='cpu')) as world:
        initialize(world, seed=0)
        assert world.native[0].geom_size[-1] == pytest.approx([.02] * 3)
        row = world.build_report()['assets_provenance']['mujoco:physics']['slot/box']
        assert row['intrinsic_scale'] == .5 and row['effective_scale'] == 1.
    with pytest.raises(ValueError, match='RobotSpec'):
        scene = SceneSpec(.01, robots=[RobotSpec('robot', alias)])
        make_world(scene, physics='mujoco', render=False, device='cpu').freeze_scene()
    for asset in (alias, listed):
        result = run_loaded(asset, 'mujoco', device='cpu')
        assert result['status'] == 'passed', result
        if asset is listed:
            # A listing mass makes this a loose object. Only the physical
            # base must be measured, not the source's empty world wrapper.
            assert result['checks']['inertia.mass'] == {'passed': 1}
            assert result['checks']['kinematics.position'] == {'passed': 4}
        assert not {'publication_evidence_error', 'selected_representation'} & result['evidence'].keys()


@pytest.mark.parametrize('fixed', ['target', 'alias', 'fixture'])
def test_no_alias_mass_for_static_objects(project, fixed):
    kind = 'fixture' if fixed == 'fixture' else 'object'
    original, copy = [f'{kind}s/ycb/{pid}' for pid in ('original', 'copy')]
    project.author(id=original, kind=kind, extra='[metadata]\nfixed = true' if fixed == 'target' else '')
    project.stage(original)
    project.verify()
    project.publish()
    _alias(project, copy, target=original, kind=kind, mass=.3)
    if fixed == 'alias':
        with (project.library / copy / 'package.toml').open('a') as stream:
            stream.write('fixed = true\n')
    with pytest.raises(ValueError, match='alias.mass'):
        project.stage(copy, out=project.base / 'copies')


def test_support_hold_is_opt_in_and_never_binding(project, monkeypatch):
    p = project
    p.author()
    envelope, = p.stage()
    report, = p.verify()
    assert report['ok'] and 'support_hold' not in report['gates']['G7'], report['gates']
    p.publish(dry_run=True)

    def sunk(tree, output, backend, **kwargs):
        return dict(passed=False, articulated=False, depth_m=.006, lost=False, late_motion_m=.01, tip_deg=0.)

    monkeypatch.setattr(parity, 'run_hold', sunk)
    assert main(['verify', str(envelope), '--target', p.uri, '--ovrtx-store', str(p.base / 'renders'),
                 '--support-hold']) == 0
    result = store.read_json(envelope / REPORT)
    hold = result['gates']['G7']['support_hold']
    assert result['ok'] and hold['status'] == 'recorded' and hold['backends']['ovphysx']['depth_m'] == .006
    p.publish(dry_run=True)


def test_descriptive_only_patch_reuses_parent_g7_and_still(project, monkeypatch):
    p = project
    first, second = p.base / "first", p.base / "second"
    p.author(extra='[metadata]\ntags = ["mug"]\ngraspable = true')
    p.stage(out=first)
    assert p.verify(first)[0]["ok"]
    p.publish(first)
    calls, real = [], parity.run
    monkeypatch.setattr(parity, "run", lambda *a, **k: calls.append(1) or real(*a, **k))
    p.author(version="0.1.1", extra='[metadata]\ntags = ["mug", "cup"]\ngraspable = true')
    envelope, = p.stage(out=second)
    row, = p.verify(second)
    assert row["ok"], row["gates"]
    previous = row["gates"]["G8"]["evidence"]["previous"]
    assert row["gates"]["G7"]["reused_from"] == previous and not calls
    _, parent = p.catalog().locate(previous, p.base, published=True)
    assert row["parity"] == parent["parity"]
    p.publish(second, dry_run=True)

    # Tampered rows are not the parent's verdict.
    sidecar = store.read_json(envelope / SIDECAR)
    report = store.read_json(envelope / REPORT)
    report["parity"]["mujoco"] = sidecar["parity"]["mujoco"] = {**sidecar["parity"]["mujoco"], "status": "passed_with_approximation"}
    write(envelope / SIDECAR, sidecar)
    report["inputs"][SIDECAR] = record(envelope / SIDECAR)
    write(envelope / REPORT, report)
    with pytest.raises(ValueError):
        p.publish(second, dry_run=True)


def _published_card(root, parent):
    folder = root / 'renders' / parent['id'] / parent['version'] / 'ray-traced-pbr'
    folder.mkdir(parents=True)
    (root / 'REVISION').write_text(REV + '\n')
    write(folder / 'render.json', dict(render_key=parent['digest'][7:], renderer=ovrtx.ROUTE,
                                       render_epoch=3, motion_version=1))
    return folder


def test_second_patch_binds_immediate_parent_card(project):
    p = project
    first, second, cards = p.base / 'first', p.base / 'second', p.base / 'cards'
    p.author()
    p.stage(out=first)
    assert p.verify(first)[0]['ok']
    p.publish(first)
    p.author(version='0.1.1', extra='[metadata]\nnoun = "cup"')
    previous, = p.stage(out=second)
    assert p.verify(second)[0]['ok']
    p.publish(second)
    parent = store.read_json(previous / SIDECAR)
    folder = _published_card(cards, parent)
    image = folder / 'still.webp'
    shutil.copyfile(previous / ovrtx.STILL, image)
    p.author(version='0.1.2', extra='[metadata]\nnoun = "mug"')
    envelope, = p.stage()
    # The project's synthetic store normally produces a still on demand.
    # This time use the stock store lookup, with an empty directory.
    p.auto_render = False
    assert main(['verify', str(envelope), '--target', p.uri, '--backends', 'all',
                 '--ovrtx-store', str(p.base / 'empty'), '--published-renders', str(cards)]) == 0
    gate = store.read_json(envelope / REPORT)['gates']['G7']
    assert gate['reused_from'] == exact(parent) and gate['still_source'] == 'published_card'
    evidence = store.read_json(envelope / ovrtx.METADATA)
    assert evidence['content_hash'] == parent['digest'][7:]
    assert evidence['source'] == {'repo': 'UniEnvOrg/unienv-sim-asset-renders', 'revision': REV,
                                  'path': image.relative_to(cards).as_posix(), 'sha256': record(image)['sha256']}
    assert (envelope / ovrtx.STILL).read_bytes() == image.read_bytes()
    p.publish(dry_run=True)
    # A corrupt store receipt cannot silently fall back to the card.
    local = _write_ovrtx(p.base / 'renders', parent['digest'][7:])
    write(local.with_suffix('.json'), {})
    row, = p.verify(published_renders=cards)
    assert row['gates']['G7']['status'] == 'failed'


@pytest.mark.parametrize('problem', ['wrong_key', 'missing', 'blank', 'symlink', 'wrong_route', 'missing_revision'])
def test_published_card_rejects_bad_evidence(tmp_path, problem):
    from PIL import Image

    parent = dict(id=ID, digest='sha256:' + 'a' * 64, parts={}, version='0.1.0')
    folder = _published_card(tmp_path, parent)
    image = folder / 'still.webp'
    source = _write_ovrtx(tmp_path / 'store', 'a' * 64)
    if problem == 'symlink':
        image.symlink_to(source)
    elif problem == 'blank':
        Image.new('RGB', (2, 2)).save(image, lossless=True)
    elif problem != 'missing':
        shutil.copyfile(source, image)
    if problem in ('wrong_key', 'wrong_route'):
        card = store.read_json(folder / 'render.json')
        card['render_key' if problem == 'wrong_key' else 'renderer'] = 'wrong'
        write(folder / 'render.json', card)
    if problem == 'missing_revision':
        (tmp_path / 'REVISION').unlink()
    (tmp_path / 'reports').mkdir()
    with pytest.raises((ValueError, FileNotFoundError)):
        ovrtx.bind_published(tmp_path, tmp_path, parent, None, tmp_path, asset=None)
    assert not (tmp_path / ovrtx.STILL).exists()


@pytest.mark.parametrize('keys', [ovrtx.NATIVE_VISUAL_CORRECTIONS, ovrtx.NESTED_VISUAL_CORRECTIONS])
def test_published_card_refuses_corrected_visual(tmp_path, keys):
    parent = dict(id=ID, digest='sha256:' + next(iter(keys)), parts={}, version='0.1.0')
    with pytest.raises(ValueError, match='full OVRTX store'):
        ovrtx.bind_published(tmp_path, tmp_path, parent, None, tmp_path, asset=None)


def test_published_card_cannot_supply_fresh_g7(project):
    p = project
    p.author()
    previous, = p.stage(out=p.base / 'first')
    assert p.verify(previous)[0]['ok']
    p.publish(previous)
    cards = p.base / 'cards'
    folder = _published_card(cards, store.read_json(previous / SIDECAR))
    shutil.copyfile(previous / ovrtx.STILL, folder / 'still.webp')
    p.author(version='0.2.0', xml=XML.replace('mass="1"', 'mass="1.1"'))
    p.stage()
    result, = p.verify(ovrtx_store=None, published_renders=cards)
    assert result['gates']['G7']['status'] == 'deferred'
    with pytest.raises(ValueError, match='G7 is deferred'):
        p.publish(dry_run=True)


def test_physics_change_does_not_reuse_parent_g7(project):
    p = project
    first, second = p.base / "first", p.base / "second"
    p.author()
    p.stage(out=first)
    assert p.verify(first)[0]["ok"]
    p.publish(first)
    p.author(version="0.2.0", xml=XML.replace('mass="1"', 'mass="1.1"'))
    p.stage(out=second)
    row, = p.verify(second)
    assert "reused_from" not in row["gates"]["G7"]


def test_picture_reuse_does_not_reuse_physics_or_bump(project, monkeypatch):
    p = project
    p.author()
    parent, = p.stage(out=p.base / 'first')
    assert p.verify(parent)[0]['ok']
    p.publish(parent)
    p.author(version='0.2.0', xml=XML.replace('mass="1"', 'mass="1.1"'))
    child, = p.stage()
    old, new = (store.read_json(d / SIDECAR) for d in (parent, child))
    image = _write_ovrtx(p.base / 'renders', new['digest'][7:])
    proof = dict(ref=exact(old), render_key=old['digest'][7:], proof='mass-only',
                 inputs_sha256='e' * 64, still_sha256=sha256(image.read_bytes()).hexdigest())
    meta = image.with_suffix('.json')
    receipt = dict(store.read_json(meta), reused_from=proof)
    write(meta, dict(receipt, reuse_sha256=ovrtx.input_hash(receipt)))
    p.auto_render = False
    calls = []

    def measure(*args, **kwargs):
        calls.extend(kwargs.get('backends', ()))
        return p.run(*args, **kwargs)

    monkeypatch.setattr(parity, 'run', measure)
    row, = p.verify(child, backends=parity.RELEASE_BACKENDS)
    assert row['ok'] and calls == list(parity.RELEASE_BACKENDS)
    assert 'reused_from' not in row['gates']['G7']
    assert row['gates']['G8']['evidence']['previous'] == exact(old)
    assert not row['gates']['G8']['evidence'].get('descriptive_only')
    p.publish(child)
    sidecar = store.read_json(p.target / 'packages' / ID / '0.2.0/sidecar.json')
    assert sidecar['ovrtx_still_reuse'] == proof


@pytest.mark.parametrize("version,skipped", [("0.2.0", True), ("0.1.1", False)])
def test_settled_bump_skips_only_the_largest_step(project, monkeypatch, version, skipped):
    p = project
    p.author()
    parent, = p.stage(out=p.base / 'first')
    assert p.verify(parent)[0]['ok']
    p.publish(parent)
    p.author(version=version, xml=XML.replace('mass="1"', 'mass="1.1"'))
    child, = p.stage()
    compared, required_bump = [], verify.bump.required_bump
    monkeypatch.setattr(verify.bump, "required_bump", lambda *a, **k: compared.append(1) or required_bump(*a, **k))
    row, = p.verify(child, skip_settled_bump=True)
    gate = row['gates']['G8']
    assert bool(compared) is not skipped
    if skipped:
        assert row['ok'] and gate['evidence']['compared'] is False
        assert (gate['evidence']['compatibility_required'], gate['evidence']['required']) == ('major', 'minor')
        assert gate['evidence']['previous'] == exact(store.read_json(parent / SIDECAR))
        p.publish(child)
    else:
        assert 'compared' not in gate.get('evidence', {})
        compared.clear()
        p.verify(child)
        assert compared


def test_mdl_closure_reads_using_declarations(tmp_path):
    """OmniGlass.mdl pulls OmniGlass_Opacity.mdl with `using`, not `import ...::*`."""
    path = tmp_path / "OmniGlass.mdl"
    path.write_text("\n".join([
        "mdl 1.4;",
        "import ::anno::*;",
        "import ::base::*;",
        "import ::nvidia::core_definitions::*;",
        "using OmniGlass_Opacity import OmniGlass_Opacity;",
        "  using ::Helper import *;",
        "import Local::*;",
        "import Other::thing;",
        "// import Commented::*;",
        "export material OmniGlass() = OmniGlass_Opacity();",
    ]))
    assert list(checks._mdl_modules(path)) == ["Helper.mdl", "Local.mdl", "OmniGlass_Opacity.mdl", "Other.mdl"]


@pytest.mark.parametrize(('route', 'epoch'), [(ovrtx.ROUTE, 6), (ovrtx.OVPHYSX_ROUTE, 3)])
def test_nested_visual_binding_requires_exact_corrected_still(tmp_path, route, epoch):
    key = next(k for k, r in ovrtx.NESTED_VISUAL_CORRECTIONS.items() if r == route)
    sidecar = {'digest': 'sha256:' + key, 'parts': {}}
    root, envelope = tmp_path / 'store', tmp_path / 'envelope'
    (envelope / 'reports').mkdir(parents=True)
    old = _write_ovrtx(root, key)
    with pytest.raises(ValueError, match='No OVRTX'):
        ovrtx.bind(root, envelope, sidecar, None, tmp_path)
    folder = root / key / route / f'epoch-{epoch}/env-test'
    folder.mkdir(parents=True)
    (folder / 'still.webp').write_bytes(old.read_bytes())
    proof = {**store.read_json(old.with_suffix('.json')), 'renderer': route, 'physics': ovrtx.ROUTES[route],
             'render_epoch': epoch, 'motion_version': 1, 'isaac_nested_visuals': 'v1', 'render_mode': 'loaded',
             'physics_realized': True, 'render_api': 'ovrtx'}
    write(folder / 'still.json', proof)
    inputs = ovrtx.bind(root, envelope, sidecar, None, tmp_path)
    ovrtx.check(envelope, sidecar, inputs, None)
    meta = envelope / ovrtx.METADATA
    for invalid in ({'render_epoch': epoch - 1}, {'motion_version': True}, {'isaac_nested_visuals': None},
                    {'renderer': ovrtx.ROUTE, 'physics': ovrtx.PHYSICS, 'render_epoch': 3}):
        write(meta, {**proof, **invalid})
        with pytest.raises(ValueError, match='nested-visual'):
            ovrtx.check(envelope, sidecar, {**inputs, ovrtx.METADATA: record(meta)}, None)


def test_retained_upstream_path_metadata_is_bound_to_release(project, monkeypatch):
    pytest.importorskip('pxr')
    p = project
    p.author(attribution='text = "Original credit."\nupstream_path_metadata = "retained"',
             extra=external_spec().replace('*.obj', '*.usda'))
    content = fake_external(p, monkeypatch)
    content.clear()
    content['source.usda'] = b'#usda 1.0\ndef Xform "Root" {\n    string label = "/abs/a /abs/b"\n}\n'
    envelope, = p.stage()
    report, = p.verify(backends=())
    assert report['gates']['G10'] == {'status': 'passed', 'evidence': {
        'upstream_metadata_paths': {'vendor/source.usda': 2}}}
    assert report['attribution']['text'] == (
        'Original credit. Pinned upstream USD metadata retains absolute authoring paths from the source; '
        'they are not file references and are unchanged.')
    assert (envelope / 'tree/vendor/source.usda').read_bytes() == content['source.usda']
    # No exception if the external bytes cannot be verified against the pin.
    content['source.usda'] += b'# changed\n'
    report, = p.verify(backends=())
    assert report['gates']['G9']['status'] == report['gates']['G10']['status'] == 'failed'


def test_upstream_metadata_notice_is_not_a_license_credit(project, monkeypatch):
    p = project
    p.author(attribution='upstream_path_metadata = "retained"', license='CC-BY-4.0', extra=external_spec())
    fake_external(p, monkeypatch)
    p.stage()
    report, = p.verify(backends=())
    assert report['gates']['G5']['status'] == 'failed'
    assert 'attribution.text' in report['gates']['G5']['detail']


@pytest.mark.parametrize("reach,status", [(.005, "reported"), (.00501, "failed")])
def test_pre_flange_band_blocks_only_near_seat_overshoot(project, reach, status):
    id = "robots/parts/arms/test"
    xml = f'''<mujoco><worldbody><body name="parent">
        <geom size=".003" group="2" contype="0" conaffinity="0"/>
        <geom name="proxy" size="{reach}" group="3"/>
        <body name="tip" pos="0 0 .01"><joint name="turn"/><geom size=".01" mass="1"/></body>
    </body></worldbody></mujoco>'''
    project.author(id=id, kind="arm", xml=xml, extra='[interface]\nrole="arm"\nframes.flange={link="tip"}\n')
    project.stage(id)
    report, = project.verify()
    gate = report["gates"]["G14"]
    row, = (r for r in gate["evidence"]["colliders"] if r["component"] == "pre-flange")
    assert row["status"] == status and row["max_z_m"] == pytest.approx(reach - .01)
    assert report["ok"] == (status == "reported")


@pytest.mark.parametrize('change', ['equal', 'value', 'kind', 'unknown', 'sample'])
def test_native_contact_opinions_need_matching_canonical_usd(tmp_path, change):
    pytest.importorskip('pxr')
    from pxr import Sdf, Usd, UsdGeom, UsdPhysics, UsdShade

    def write_stage(path, supplied):
        stage = Usd.Stage.CreateNew(str(path))
        joint = UsdPhysics.RevoluteJoint.Define(stage, '/Joint').GetPrim()
        joint.AddAppliedSchema('NewtonJointAPI')
        joint.AddAppliedSchema('PhysxJointAxisAPI:angular')
        joint.CreateAttribute('newton:armature', Sdf.ValueTypeNames.Float).Set(.005)
        for field in ('static', 'dynamic'):
            joint.CreateAttribute(f'physxJointAxis:angular:{field}FrictionEffort', Sdf.ValueTypeNames.Float).Set(.44)
        shape = UsdGeom.Cube.Define(stage, '/Pad').GetPrim()
        UsdPhysics.CollisionAPI.Apply(shape)
        shape.CreateAttribute('mjc:condim', Sdf.ValueTypeNames.Int).Set(4)
        ref = shape.CreateAttribute('mjc:solref', Sdf.ValueTypeNames.DoubleArray)
        ref.Set([.005 if supplied and change == 'value' else .004, 1])
        if supplied and change == 'sample':
            ref.Set([.005, 1], 1.)
        mat = UsdShade.Material.Define(stage, '/Pad/PhysicsMaterial').GetPrim()
        UsdPhysics.MaterialAPI.Apply(mat)
        mat.CreateAttribute('mjc:torsionalfriction', Sdf.ValueTypeNames.Double).Set(.0044)
        # Even equality cannot authorize a new namespace member or misplaced setting.
        if change == 'kind':
            shape.CreateAttribute('newton:armature', Sdf.ValueTypeNames.Float).Set(.005)
        if change == 'unknown':
            joint.CreateAttribute('newton:unverified', Sdf.ValueTypeNames.Float).Set(.005)
        stage.GetRootLayer().Save()

    source, canonical = tmp_path / 'source.usda', tmp_path / 'canonical.usda'
    write_stage(source, True)
    write_stage(canonical, False)
    if change == 'equal':
        parity._require_auditable_usd_contact(source, canonical)
    else:
        with pytest.raises(ValueError, match='unverified native collision/contact opinion'):
            parity._require_auditable_usd_contact(source, canonical)


@pytest.mark.parametrize(('route', 'epoch'), [(ovrtx.ROUTE, 8), (ovrtx.OVPHYSX_ROUTE, 4)])
def test_transmissive_visual_needs_corrected_ovrtx_receipt(tmp_path, monkeypatch, route, epoch):
    visual = SimpleNamespace(material=SimpleNamespace(transmission=1.))
    asset = SimpleNamespace(ir=SimpleNamespace(links=[SimpleNamespace(visuals=[visual])]))
    monkeypatch.setattr(ovrtx, '_staged_asset', lambda *_: asset)
    key = 'a' * 64
    if route == ovrtx.ROUTE:
        monkeypatch.setitem(ovrtx.NESTED_VISUAL_CORRECTIONS, key, route)
    sidecar = {'digest': 'sha256:' + key, 'parts': {}}
    root, envelope = tmp_path / 'store', tmp_path / 'envelope'
    (envelope / 'reports').mkdir(parents=True)
    old = _write_ovrtx(root, key)
    with pytest.raises(ovrtx.MissingStill):
        ovrtx.bind(root, envelope, sidecar, None, tmp_path, asset=asset)
    with pytest.raises(ValueError, match='full OVRTX store'):
        ovrtx.bind_published(root, envelope, sidecar, None, tmp_path, asset=asset)
    folder = root / key / route / f'epoch-{epoch}/env-test'
    folder.mkdir(parents=True)
    (folder / 'still.webp').write_bytes(old.read_bytes())
    proof = {**store.read_json(old.with_suffix('.json')), 'renderer': route, 'physics': ovrtx.ROUTES[route],
             'render_epoch': epoch, 'motion_version': 1, 'ovrtx_transmission': 'v1', 'render_mode': 'loaded',
             'physics_realized': True, 'render_api': 'ovrtx'}
    if route == ovrtx.ROUTE:
        proof['isaac_nested_visuals'] = 'v1'
    write(folder / 'still.json', proof)
    inputs = ovrtx.bind(root, envelope, sidecar, None, tmp_path, asset=asset)
    ovrtx.check(envelope, sidecar, inputs, None)
    meta = envelope / ovrtx.METADATA
    for bad in ({'render_epoch': 3}, {'motion_version': 2}, {'ovrtx_transmission': None}, {'physics_realized': False}):
        write(meta, {**proof, **bad})
        with pytest.raises(ValueError):
            ovrtx.check(envelope, sidecar, {**inputs, ovrtx.METADATA: record(meta)}, None)
