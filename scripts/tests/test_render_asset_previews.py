"""Regressions for the render export's guards on published (frozen) render folders."""
import importlib.util
import json
import posixpath
import sys
from pathlib import Path

import pytest

scripts = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("render_asset_previews", scripts / "render_asset_previews.py")
rap = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = rap  # dataclasses look their module up
spec.loader.exec_module(rap)

DIGEST = "a" * 64
OVRTX = "isaaclab-newton.ovrtx"


@pytest.mark.parametrize(("pid", "version", "ok"), [
    ("objects/gso/jenga", "0.1.0", True),
    ("objects/gso/./jenga", "0.1.0", False),
    ("objects/../gso/jenga", "0.1.0", False),
    ("objects//jenga", "0.1.0", False),
    ("objects\\gso/jenga", "0.1.0", False),
    ("", "0.1.0", False),
    ("objects/gso/jenga", "0.1/0", False),
    ("objects/gso/jenga", "..", False),
])
def test_canonical_ids(pid, version, ok):
    assert rap._canonical(pid, version) is ok


def test_published_mirror_with_non_canonical_sidecar_id_is_refused(tmp_path):
    pid, version = "objects/gso/jenga", "0.1.0"
    (tmp_path / "index.json").write_text(json.dumps(
        {"schema": 1, "packages": {pid: {version: {"digest": f"sha256:{DIGEST}", "yanked": None}}}}))
    folder = tmp_path / "packages" / pid / version
    folder.mkdir(parents=True)
    (folder / "sidecar.json").write_text(json.dumps(
        {"id": "objects/gso/./jenga", "version": version, "digest": f"sha256:{DIGEST}", "tier": "public"}))
    with pytest.raises(SystemExit, match="canonical"):
        rap._published([f"dir://{tmp_path}"])


def test_frozen_folders_are_found_on_the_normalised_destination():
    frozen_at = rap._frozen_at({("objects/gso/jenga", "0.1.0"): DIGEST})
    folder = posixpath.normpath(f"{rap.MEDIA}/objects/gso/./jenga/0.1.0/frame")
    assert frozen_at[posixpath.dirname(folder)] == DIGEST


def test_correction_must_land_on_the_published_digest(monkeypatch):
    card = {"id": "objects/gso/jenga", "version": "0.1.0", "digest": DIGEST, "render_key": "b" * 64}
    monkeypatch.setitem(rap.CORRECTIONS, (card["id"], card["version"], "frame"), ("c" * 64, "b" * 64, "test"))
    record, entry = {"render_key": "c" * 64}, {"render_key": "b" * 64}
    assert not rap._corrected(record, entry, card, "frame", DIGEST)
    card["render_key"] = entry["render_key"] = DIGEST
    monkeypatch.setitem(rap.CORRECTIONS, (card["id"], card["version"], "frame"), ("c" * 64, DIGEST, "test"))
    assert rap._corrected(record, entry, card, "frame", DIGEST)


def test_epoch_bump_needs_a_recorded_earlier_epoch():
    card = {"digest": DIGEST, "render_key": DIGEST}
    entry = {"render_key": DIGEST, "motion": None, "note": ""}
    record = {"renderer": OVRTX, "render_key": DIGEST}
    assert not rap._epoch_bump(record, entry, OVRTX, card, DIGEST)
    record["render_epoch"] = rap.RENDERERS[OVRTX].render_epoch - 1
    assert rap._epoch_bump(record, entry, OVRTX, card, DIGEST)


def test_published_mismatch_covers_held_and_unlisted_versions():
    frozen = {("objects/a", "0.1.0"): "a" * 64, ("objects/b", "0.1.0"): "b" * 64, ("objects/c", "0.1.0"): "c" * 64}
    cards = [{"id": "objects/b", "version": "0.1.0", "digest": "b" * 64, "render_key": "b" * 64, "media": {}}]
    shows = {"renders/objects/a/0.1.0/frame": "0" * 64,        # unlisted version, stale
             "renders/objects/b/0.1.0/frame": "b" * 64,        # held card, fine
             "renders/objects/b/0.1.0/raster-pbr": "1" * 64,   # held card, stale
             "renders/objects/c/0.1.0/frame": "2" * 64,        # rewritten by this export
             "renders/objects/d/0.1.0/frame": "3" * 64}        # not published
    new = {"renders/objects/c/0.1.0/frame/render.json": b""}
    found = rap._published_mismatch(frozen, cards, set(shows), new, lambda f: {"render_key": shows[f]},
                                    lambda pid, version: frozen[(pid, version)])
    assert found == [
        {"folder": "renders/objects/a/0.1.0/frame", "shows": "0" * 64, "published": "a" * 64},
        {"folder": "renders/objects/b/0.1.0/raster-pbr", "shows": "1" * 64, "published": "b" * 64},
    ]
    unknown = rap._published_mismatch(frozen, [], {"renders/objects/a/0.1.0/frame"}, {}, lambda f: None,
                                      lambda pid, version: None)
    assert unknown == [{"folder": "renders/objects/a/0.1.0/frame", "shows": None, "published": None}]


def test_parity_rows_are_chosen_by_content_not_truthiness():
    meta = {"id": "robots/assembled/fr3__wuji2", "version": "0.1.0", "parity": {"triage": {}}}
    stages = {(meta["id"], meta["version"], f"sha256:{DIGEST}"): {"parity": {
        "mujoco": {"status": "passed"}, "mjx": {"status": "gave_up"}}}}
    assert rap._parity_rows(meta["parity"]) == {}
    rows = rap._parity_rows(meta["parity"]) or rap._parity_rows(rap._staged(stages, meta, DIGEST).get("parity"))
    assert set(rows) == {"mujoco", "mjx"}
    assert rap._parity_rows({"triage": {}, "mujoco": {"status": "passed"}}) == {"mujoco": {"status": "passed"}}
