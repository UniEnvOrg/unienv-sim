"""Regressions for the render export's guards on published (frozen) render folders."""
import importlib.util
import json
import os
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
    pytest.importorskip("unienv_sim_assets")
    pid, version = "objects/gso/jenga", "0.1.0"
    (tmp_path / "index.json").write_text(json.dumps(
        {"schema": 1, "tier": "public", "packages": {pid: {version: {"digest": f"sha256:{DIGEST}", "yanked": None}}}}))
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


def test_eef_frame_points_use_authored_sites_and_do_not_infer_missing_pad_centres():
    import numpy as np
    from unienv_sim import Pose

    tip, tcp = np.eye(4), np.eye(4)
    tip[:3, 3], tcp[:3, 3] = (.1, .2, .3), (.4, .5, .6)
    points, missing = rap._eef_landmarks({"pads": ["known_pad", "absent_pad"], "tips": ["missing_tip"]},
                                         {"thumb_tip": tip, "tcp": tcp, "unrelated": np.eye(4)},
                                         {"known_pad": Pose((1., 2., 3.)), "another_fingertip": Pose()})
    assert {label: (tuple(point), color) for point, color, label in points} == {
        "thumb_tip": ((.1, .2, .3), "landmark"), "tcp": ((.4, .5, .6), "landmark"),
        "known_pad (link)": ((1., 2., 3.), "pad")}
    assert missing == ["missing_tip (tip)", "known_pad pad centre", "absent_pad (pad)"]
    assert rap._eef_landmarks({}, {}, {"finger_tip": Pose()}) == ([], ["fingertip points", "pad centres", "TCP"])


def test_arm_frame_sheet_marks_the_local_axes_at_authored_mounts(tmp_path, monkeypatch):
    from math import sqrt
    from types import SimpleNamespace
    from unienv_sim import Pose
    from unienv_sim.assets.composition import PartInterface
    from unienv_sim.assets.ir import AssetIR, Frame, Link
    g13 = pytest.importorskip("unienv_sim_assets.publish.frame")

    root, flange = "base", Pose((.1, .2, .3), (sqrt(.5), 0., 0., sqrt(.5)))
    asset = SimpleNamespace(ir=AssetIR("arm", root, (Link(root),), frames=(Frame("shoulder_mount", root), Frame("probe", root))),
                  interface=PartInterface("arm", {"flange": Frame("flange", root, flange),
                                                  "sensor_plate": Frame("sensor_plate", root, Pose((1., 0., 0.)))}))
    meta = {"kind": "arm", "id": "robots/test/arm", "version": "1.0.0"}
    monkeypatch.setattr(g13, "inspect", lambda *a, **kw: {"checks": {"transforms": {"status": "passed"}}})
    _, marks, bounds, legend = rap._frame_marks(asset, rap.Package("arm", tmp_path, meta))
    assert {mark["label"] for mark in marks if mark["type"] == "point"} == {"flange", "sensor_plate", "shoulder_mount"}
    triad = [mark for mark in marks if mark.get("origin") == [.1, .2, .3] and mark["type"] == "arrow"]
    assert [mark["color"] for mark in triad] == ["x", "y", "z"]
    for mark, axis in zip(triad, [(0., 1., 0.), (-1., 0., 0.), (0., 0., 1.)]):
        assert mark["dir"] == pytest.approx(axis)
    assert [.1, .2, .3] in bounds and legend["undeclared"] == ""
    assert rap.render_epoch(rap.FRAME, "eef") == 4 and rap.render_epoch(rap.FRAME, "arm") == 3
    assert rap.render_epoch(rap.FRAME, "assembled") == 3 and rap.render_epoch(rap.FRAME, "object") == 2

def test_assembled_frame_draws_mounted_ee_landmarks_at_effective_keyframe(tmp_path, monkeypatch):
    from math import pi

    from unienv_sim import Asset, Pose
    from unienv_sim.assets.composition import Composition, Mount, PartInterface
    from unienv_sim.assets.ir import AssetIR, Frame, Joint, Link
    g13 = pytest.importorskip("unienv_sim_assets.publish.frame")

    arm = Asset(AssetIR("arm", "base", (Link("base"), Link("wrist")),
                        (Joint("shoulder", "revolute", "base", "wrist"),)))
    arm._interface = PartInterface("arm", {"flange": Frame("flange", "wrist", Pose((1., 0., 0.)))})
    hand = Asset(AssetIR("hand", "palm", (Link("palm"), Link("finger")),
                         (Joint("jaw", "prismatic", "palm", "finger", axis=(1., 0., 0.)),),
                         frames=(Frame("index_tip", "finger", Pose((.2, 0., 0.))),
                                 Frame("pad_centre", "finger", Pose((.1, 0., 0.))))))
    hand._interface = PartInterface("eef", {"mount": Frame("mount", "palm"), "tcp": Frame("tcp", "palm")})
    grafted = Asset.compose(Composition("arm", {"arm": arm, "hand": hand},
        (Mount("hand", "arm", "flange", prefix="g_"),),
        frames=(Frame("tcp", "g_palm"), Frame("tool_marker", "g_palm", Pose((.05, 0., 0.))),
                Frame("mount_alias", "wrist", Pose((1., 0., 0.)))),
        keyframes={"reset": {"shoulder": pi / 2, "g_jaw": .3}}, default_keyframe="reset"), name="robot")

    monkeypatch.setattr(rap, "_part_frame_declaration", lambda part: {"pads": ["pad_centre", "missing_pad"]})
    monkeypatch.setattr(g13, "inspect", lambda *a, **kw: {"checks": {"transforms": {"status": "passed"}}})
    meta = {"kind": "assembled", "id": "robots/assembled/test", "version": "1.0.0"}
    _, marks, bounds, legend = rap._frame_marks(grafted, rap.Package("robot", tmp_path, meta))
    points = {mark["label"]: mark for mark in marks if mark["type"] == "point"}
    assert set(points) == {"g_index_tip", "g_pad_centre", "tcp", "tool_marker"}
    assert points["g_index_tip"]["at"] == pytest.approx([0., 1.5, 0.])
    assert points["g_pad_centre"]["at"] == pytest.approx([0., 1.4, 0.])
    assert points["g_pad_centre"]["color"] == "pad" and points["g_index_tip"]["at"] in bounds
    assert "g_missing_pad" in legend["undeclared"] and legend["pose"] == "reset"

    # A recipe can replace the source pads and nominate any authored assembly frame as a TCP.
    meta["frame"] = {"pads": ["g_finger"], "tcp": "tool_marker"}
    _, marks, _, legend = rap._frame_marks(grafted, rap.Package("robot", tmp_path, meta))
    labels = {mark["label"] for mark in marks if mark["type"] == "point"}
    assert labels == {"g_index_tip", "g_finger (link)", "tool_marker"}
    assert legend["undeclared"] == "g_finger pad centre"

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
    meta = {"id": "robots/assembled/fr3__wuji2_right", "version": "0.1.0", "parity": {"triage": {}}}
    stages = {(meta["id"], meta["version"], f"sha256:{DIGEST}"): {"parity": {
        "mujoco": {"status": "passed"}, "mjx": {"status": "gave_up"}}}}
    assert rap._parity_rows(meta["parity"]) == {}
    rows = rap._parity_rows(meta["parity"]) or rap._parity_rows(rap._staged(stages, meta, DIGEST).get("parity"))
    assert set(rows) == {"mujoco", "mjx"}
    assert rap._parity_rows({"triage": {}, "mujoco": {"status": "passed"}}) == {"mujoco": {"status": "passed"}}


@pytest.mark.parametrize("epoch", [True, 0, None, "1", 1.0])
def test_epoch_bump_refuses_a_recorded_epoch_that_is_not_a_positive_int(epoch):
    card = {"digest": DIGEST, "render_key": DIGEST}
    entry = {"render_key": DIGEST, "motion": None, "note": ""}
    record = {"renderer": OVRTX, "render_key": DIGEST, "render_epoch": epoch}
    assert not rap._epoch_bump(record, entry, OVRTX, card, DIGEST)


def test_published_assembly_is_checked_against_its_recipe_not_its_card_key():
    # the card's key was worked out from a staged draft part, so the folder agrees with the card but not the recipe
    frozen = {("robots/assembled/arm__hand", "0.1.0"): "a" * 64}
    cards = [{"id": "robots/assembled/arm__hand", "version": "0.1.0", "digest": "a" * 64, "render_key": "d" * 64}]
    folder = "renders/robots/assembled/arm__hand/0.1.0/frame"
    found = rap._published_mismatch(frozen, cards, {folder}, {}, lambda f: {"render_key": "d" * 64},
                                    lambda pid, version: "e" * 64)
    assert found == [{"folder": folder, "shows": "d" * 64, "published": "e" * 64}]


class _Hub:
    """hf_hub_download over {repo-relative path: JSON value} in the first repo only."""

    def __init__(self, tmp_path, files):
        self.tmp_path, self.files = tmp_path, files

    def hf_hub_download(self, repo, path, repo_type):
        if repo != rap.REPOS["public"] or path not in self.files:
            raise FileNotFoundError(path)
        target = self.tmp_path / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(self.files[path]))
        return str(target)


def _recipe_sidecar(pid, version, tier, digest, parts=None):
    return {'id': pid, 'version': version, 'tier': tier, 'digest': f'sha256:{digest}',
            'parts': {} if parts is None else parts}


class _PinnedHub:
    """Local fixtures for index and exact repo/revision/path requests; no write methods."""

    def __init__(self, path, rows, sidecars):
        self.path, self.sidecars, self.calls = path, sidecars, []
        self.indexes = {repo: {'schema': 1, 'tier': tier, 'packages': {}} for tier, repo in rap.REPOS.items()}
        for tier, pid, ver, digest, release, yanked in rows:
            self.indexes[rap.REPOS[tier]]['packages'].setdefault(pid, {})[ver] = {
                'digest': f'sha256:{digest}', 'release': release, 'yanked': yanked}

    def hf_hub_download(self, repo, path, *, repo_type, revision=None):
        assert repo_type == 'dataset'
        self.calls.append((repo, revision, path))
        item = self.indexes[repo] if path == 'index.json' else self.sidecars[(repo, revision, path)]
        target = self.path / f'payload-{len(self.calls)}.json'
        target.write_text(json.dumps(item))
        return target


def _recipe_fixture(tmp_path):
    public, nc = rap.REPOS.values()
    root, mid, leaf = ('robots/assembled/arm__hand', 'robots/parts/eefs/hand', 'objects/demo/part')
    stable, pre1, pre2 = '0.1.0', '0.2.0-rc.1', '0.2.0-rc.2'
    root_ver, mid_ver, leaf_ver = (root, stable), (mid, pre1), (leaf, pre2)
    rd, md, ld = DIGEST, 'b' * 64, 'c' * 64
    rel0, rel1, rel2 = ('release/2026-12-10.3', 'release/2026-12-09.1', 'e' * 40)
    rows = [('nc', *root_ver, rd, rel0, None), ('public', *mid_ver, md, rel1, {'reason': 'yanked'}),
            ('public', *leaf_ver, ld, rel2, None), ('public', leaf, '0.2.0', 'd'*64, rel0, None)]
    root_open = nc, rel0, f'packages/{root}/{stable}/sidecar.json'
    mid_open = public, rel1, f'packages/{mid}/{pre1}/sidecar.json'
    leaf_open = public, rel2, f'packages/{leaf}/{pre2}/sidecar.json'
    mid_ref = f'hf://unienv-sim-assets/{mid}@={pre1}#sha256:{md}'  # short repo and exact ``=`` selector
    leaf_ref = f'hf://{public}/{leaf}@{pre2}#sha256:{ld}'
    sidecars = {root_open: _recipe_sidecar(*root_ver, 'nc', rd, {'hand': mid_ref}),
                mid_open: _recipe_sidecar(*mid_ver, 'public', md, {'part': leaf_ref}),
                leaf_open: _recipe_sidecar(*leaf_ver, 'public', ld)}
    return _PinnedHub(tmp_path, rows, sidecars), root_ver, (root_open, mid_open, leaf_open)


@pytest.mark.parametrize('orphan_digest', [DIGEST, 'f' * 64])
def test_hub_render_key_uses_indexed_owner_and_release_not_orphan_or_main(tmp_path, orphan_digest):
    api, root, opens = _recipe_fixture(tmp_path)
    public, nc = rap.REPOS.values()
    path = opens[0][2]
    # Neither same-key/same-digest nor wrong-digest orphans can become a competing recipe.
    api.sidecars[(public, None, path)] = _recipe_sidecar(*root, 'public', orphan_digest)
    api.sidecars[(public, opens[0][1], path)] = _recipe_sidecar(*root, 'public', orphan_digest)
    api.sidecars[(nc, 'main', path)] = _recipe_sidecar(*root, 'nc', DIGEST)
    recipes, cache = {}, {}
    frozen = rap._hub_published(api, recipes=recipes)
    assert frozen[root] == DIGEST and len(frozen) == len(recipes) == 4
    assert api.calls == [(public, None, 'index.json'), (nc, None, 'index.json')]
    api.calls.clear()
    for _ in range(2):
        assert rap._hub_render_key(api, *root, recipes, cache) == rap.combine(DIGEST, [rap.combine('b'*64, ['c'*64])])
    assert api.calls == list(opens)  # cached repeat; no index/default/other-sidecar requests


@pytest.mark.parametrize(('problem', 'reads'), [
    ('owner_missing', 1), ('root_not_indexed', 0), ('id', 1), ('version', 1), ('tier', 1),
    ('digest', 1), ('parts', 1), ('missing_parts', 1), ('wrong_dependency_repo', 1),
    ('wrong_dependency_digest', 1), ('missing_dependency_digest', 1), ('range', 1),
    ('unindexed_version', 1), ('part_missing', 2), ('cycle', 3), ('public_cites_nc', 2),
])
def test_hub_render_key_fails_closed_on_unverifiable_recipe(tmp_path, problem, reads):
    api, root, opens = _recipe_fixture(tmp_path)
    public, nc = rap.REPOS.values()
    pin, mid, leaf = opens
    if problem == 'owner_missing':
        del api.sidecars[pin]
        api.sidecars[(public, pin[1], pin[2])] = _recipe_sidecar(*root, 'public', DIGEST)
        api.sidecars[(nc, None, pin[2])] = _recipe_sidecar(*root, 'nc', DIGEST)
    elif problem == 'root_not_indexed':
        api.indexes[nc]['packages'].clear()
    elif problem in {'id', 'version', 'tier', 'digest', 'parts'}:
        api.sidecars[pin][problem] = 'wrong'
    elif problem == 'missing_parts':
        del api.sidecars[pin]['parts']
    elif problem == 'part_missing':
        del api.sidecars[mid]
    elif problem == 'public_cites_nc':
        api.sidecars[mid]['parts']['part'] = f'hf://{nc}/{root[0]}@{root[1]}#sha256:{DIGEST}'
    elif problem == 'cycle':
        api.sidecars[leaf]['parts']['prev'] = api.sidecars[pin]['parts']['hand']
    else:
        ref = api.sidecars[pin]['parts']['hand']
        api.sidecars[pin]['parts']['hand'] = {
            'wrong_dependency_repo': ref.replace('unienv-sim-assets/', 'unienv-sim-assets-nc/'),
            'wrong_dependency_digest': ref.replace('b'*64, 'e'*64),
            'missing_dependency_digest': ref.split('#')[0],
            'range': ref.replace('@=', '@^'),
            'unindexed_version': ref.replace('rc.1', 'rc.9'),
        }[problem]
    recipes, cache = {}, {}
    rap._hub_published(api, recipes=recipes)
    api.calls.clear()
    assert rap._hub_render_key(api, *root, recipes, cache) is None
    assert api.calls == list(opens[:reads])


@pytest.mark.parametrize('revision', [None, '', 'main', 'HEAD', 'refs/heads/not-a-release'])
def test_recipe_preflight_rejects_a_missing_or_unpinned_revision(tmp_path, revision):
    api, root, _ = _recipe_fixture(tmp_path)
    api.indexes[rap.REPOS['nc']]['packages'][root[0]][root[1]]['release'] = revision
    recipes, inventory = {}, []
    with pytest.raises(SystemExit, match='release revisions'):
        rap._hub_published(api, inventory=inventory, recipes=recipes)
    assert not recipes and not inventory and all(path == 'index.json' for _, _, path in api.calls)


def test_a_render_json_that_is_not_an_object_is_reported_as_unknown():
    frozen = {("objects/a", "0.1.0"): "a" * 64}
    folder = "renders/objects/a/0.1.0/frame"
    found = rap._published_mismatch(frozen, [], {folder}, {}, lambda f: ["not", "an", "object"],
                                    lambda pid, version: "a" * 64)
    assert found == [{"folder": folder, "shows": None, "published": "a" * 64}]


def test_off_recipe_flags_published_assemblies_built_from_other_parts():
    frozen = {("robots/assembled/arm__hand", "0.1.0"): "a" * 64, ("objects/x", "0.1.0"): "b" * 64}
    cards = [{"id": "robots/assembled/arm__hand", "version": "0.1.0", "digest": "a" * 64, "render_key": "d" * 64},
             {"id": "objects/x", "version": "0.1.0", "digest": "b" * 64, "render_key": "b" * 64}]

    def recipe(pid, version):
        assert pid != "objects/x", "a leaf showing its published digest needs no recipe"
        return "e" * 64

    assert rap._off_recipe(cards, frozen, set(), recipe) == [
        f"robots/assembled/arm__hand@0.1.0: {'d' * 64} (published recipe: {'e' * 64})"]
    assert rap._off_recipe(cards, frozen, {"robots/assembled/arm__hand"}, recipe) == []
    assert rap._off_recipe(cards, frozen, set(), lambda pid, version: "d" * 64) == []


@pytest.mark.parametrize("case", ["replace", "new", "pinned"])
def test_export_refuses_writes_for_a_published_assembly_with_draft_parts(tmp_path, monkeypatch, case):
    pytest.importorskip("unienv_sim_assets")
    huggingface_hub = pytest.importorskip("huggingface_hub")

    pid, version, child = "robots/assembled/arm__hand", "0.1.0", "robots/parts/eefs/hand"
    assembly, pinned, draft = "a" * 64, "c" * 64, "f" * 64
    published_key = rap.combine(assembly, [pinned])
    key = published_key if case == "pinned" else rap.combine(assembly, [draft])
    folder = f"{rap.MEDIA}/{pid}/{version}/{rap.class_key(rap.RENDERERS[OVRTX])}"
    still = tmp_path / "still.webp"
    still.write_bytes(b"new still")
    card = {"id": pid, "version": version, "digest": assembly, "render_key": key, "published": False,
            "snippet": {"local": f"local://{pid}@{version}"},
            "media": {rap.class_key(rap.RENDERERS[OVRTX]): {"still": f"{folder}/still.webp", "motion": None,
                                                           "render_key": key, "note": ""}}}
    ref = f"hf://{rap.REPOS['public']}/{child}@{version}#sha256:{pinned}"
    files = {f"packages/{pid}/{version}/sidecar.json": _recipe_sidecar(pid, version, 'public', assembly, {'eef': ref}),
             f"packages/{child}/{version}/sidecar.json": _recipe_sidecar(child, version, 'public', pinned)}
    release = 'release/2026-12-10.1'
    remote = {}
    if case == "replace":  # an epoch 1 OVRTX folder already uploaded from the same draft parts
        files[f"{folder}/{rap.RECORD}"] = {**rap._identity(key, OVRTX), "render_epoch": 1, "motion": False, "note": ""}
        remote = {f"{folder}/still.webp": ("0" * 64, "blob"), f"{folder}/{rap.RECORD}": (None, "blob")}

    class Api(_Hub):
        def hf_hub_download(self, repo, path, repo_type, revision=None):
            if path.startswith('packages/'):
                assert repo == rap.REPOS['public'] and revision == release
            if path.startswith(rap.MEDIA) and path in self.files:
                repo = rap.REPOS["public"]
            return super().hf_hub_download(repo, path, repo_type)

    def frozen(api, *, inventory=None, recipes=None):
        for ident, digest in ((pid, assembly), (child, pinned)):
            recipes[ident, version] = rap._PublishedRecipe(rap.REPOS['public'], 'public', release, digest)
        return {(pid, version): assembly, (child, version): pinned}

    def card_of(package, sidecar, packages, store, found, stages=None):
        found[f"{folder}/still.webp"] = still
        return card

    package = rap.Package(f"local://{pid}@{version}", tmp_path, {"id": pid, "version": version})
    monkeypatch.setattr(huggingface_hub, "HfApi", lambda: Api(tmp_path / "hub", files))
    monkeypatch.setattr(rap, "_published", lambda roots, **kwargs: {})
    monkeypatch.setattr(rap, "discover", lambda: [package])
    monkeypatch.setattr(rap, "_card", card_of)
    monkeypatch.setattr(rap, "_hub_published", frozen)
    monkeypatch.setattr(rap, "_remote", lambda api, repo: ("head", remote))
    monkeypatch.setattr(rap, "_readme", lambda api, repo, head, cards: "readme")
    if case == "pinned":
        summary = rap.export_docs(None, (), docs=tmp_path, dry_run=True)
        assert f"{folder}/still.webp" in summary["upload"] and summary["published_mismatch"] == []
    else:
        with pytest.raises(SystemExit, match="published recipe"):
            rap.export_docs(None, (), docs=tmp_path, dry_run=True)


def _vp9_ffmpeg():
    import os
    import shutil
    import subprocess
    ffmpeg = os.environ.get("UNIENV_SIM_TEST_FFMPEG") or shutil.which("ffmpeg")
    if not ffmpeg:
        return None
    probe = subprocess.run([ffmpeg, "-hide_banner", "-encoders"], capture_output=True, text=True, check=False)
    return ffmpeg if "libvpx-vp9" in probe.stdout else None


def test_motion_clips_are_byte_reproducible(tmp_path):
    ffmpeg = _vp9_ffmpeg()
    if ffmpeg is None:
        pytest.skip("needs ffmpeg with libvpx-vp9 (PATH or UNIENV_SIM_TEST_FFMPEG)")
    import numpy as np
    rng = np.random.default_rng(0)
    w, h = rap.RESOLUTION
    frames = [rng.integers(0, 256, (h, w, 3), dtype=np.uint8) for _ in range(6)]
    first, second = tmp_path / "a.webm", tmp_path / "b.webm"
    rap._encode_motion(ffmpeg, frames, first)
    rap._encode_motion(ffmpeg, frames, second)
    assert first.read_bytes() == second.read_bytes()  # no per-run segment UID: re-renders keep their sha256


@pytest.mark.parametrize("denied", [True, False])
def test_ref_lookup_screens_the_tree_the_resolver_selects(tmp_path, monkeypatch, denied):
    pytest.importorskip("unienv_sim_assets")
    # Root 1's <id> is a symlink escaping root 1, so the resolver skips it and selects root 2's copy: that copy,
    # not the symlink's clean target, is what --ref renders and so what must be screened.
    pid, version = "objects/test/cube", "0.1.0"

    def stage(folder, extra=None):
        folder.mkdir(parents=True)
        (folder / "package.json").write_text(json.dumps(
            {"id": pid, "version": version, "kind": "object", "licenses": {"**": "MIT"}}))
        (folder / "manifest.json").write_text(json.dumps({"sources": {"*": "model.xml"}}))
        (folder / "model.xml").write_text("<mujoco/>")
        if extra:
            (folder / extra).parent.mkdir(parents=True)
            (folder / extra).write_text("legacy")
        return folder

    clean = stage(tmp_path / "outside" / "cube")
    (tmp_path / "r1" / "objects" / "test").mkdir(parents=True)
    (tmp_path / "r1" / pid).symlink_to(clean, target_is_directory=True)
    selected = stage(tmp_path / "r2" / pid, "wuji/notes.txt" if denied else None)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("UNIENV_SIM_CACHE", str(tmp_path / "cache"))
    monkeypatch.setenv("UNIENV_SIM_ASSETS_LOCAL", os.pathsep.join(str(tmp_path / r) for r in ("r1", "r2")))
    ref = f"local://{pid}@{version}"
    if denied:
        with pytest.raises(SystemExit, match="not a listable"):
            rap._find(ref)
    else:
        assert rap._find(ref).path == selected.resolve()


def test_a_failed_encode_commits_nothing_and_a_retry_completes_the_card(tmp_path, monkeypatch):
    # The renderer and scene are stand-ins; output planning, scratch encoding, records and commit are the real code.
    import subprocess
    import types

    import numpy as np
    import unienv_sim
    from unienv_sim.conformance import scenes
    from unienv_sim.assets.ir import Joint

    ir = types.SimpleNamespace(scene_base=None, movable_joints=(Joint("joint", "revolute", "base", "link"),))

    ref, key, route = "local://objects/test/cube@0.1.0", "c" * 64, "mujoco.gl"
    package = rap.Package(ref, tmp_path, {"id": "objects/test/cube", "version": "0.1.0"})
    pose = types.SimpleNamespace(position=(0., 0., 1.), quat=(1., 0., 0., 0.))
    for name, value in {"_find": lambda r: package, "content_hash": lambda r: key,
                        "_load": lambda p: (types.SimpleNamespace(ir=ir), None),
                        "_motion_keys": lambda ir, p, e: (np.zeros(1), [("key", np.zeros(1), ("joint",))]),
                        "motion": lambda asset, p, e: (np.zeros((3, 1)), {"engine": "MuJoCo"}),
                        "studio": lambda h, **kwargs: (None, {}),
                        "hdri_path": lambda h: None, "_points": lambda *a, **k: np.zeros((1, 3)),
                        "framing": lambda *a: (pose, None, 0., 1.), "_scene": lambda *a: None,
                        "_versions": lambda r: {}}.items():
        monkeypatch.setattr(rap, name, value)

    class World:
        backend, device = types.SimpleNamespace(asarray=lambda a, device=None: a), None
        render_pipeline = types.SimpleNamespace(
            render=lambda names: {"preview": {"rgb": np.arange(48, dtype=np.uint8).reshape(1, 4, 4, 3)}},
            output_metadata=lambda *a: {})

        def asset_ir(self, name):
            return ir

        def write_state(self, state):
            pass

        def close(self):
            pass

    monkeypatch.setattr(unienv_sim, "make_world", lambda *a, **k: World())
    monkeypatch.setattr(scenes, "initialize", lambda world: None)
    monkeypatch.setattr(scenes, "host", lambda a: a)

    def failing(ffmpeg, frames, out):
        raise subprocess.CalledProcessError(1, "ffmpeg")

    store = tmp_path / "store"
    store.mkdir()
    files = rap.outputs(rap.render_dir(store / key, route, epoch=rap._simulated_epoch(route, None)), animated=True,
                        motion_version=rap.SIMULATED_MOTION_VERSION)
    monkeypatch.setattr(rap, "_encode_motion", failing)
    with pytest.raises(subprocess.CalledProcessError):
        rap.render_one(ref, route, store, None)
    assert not any(path.exists() for path in files.values())  # the still was not exposed without its motion

    files["still"].parent.mkdir(parents=True)
    files["still"].write_bytes(b"left by an interrupted commit")  # media without its record: not an output
    monkeypatch.setattr(rap, "_encode_motion", lambda ffmpeg, frames, out: out.write_bytes(b"webm"))
    assert rap.render_one(ref, route, store, None)["written"] == ["still", "motion"]
    assert all(rap._committed(path) for path in files.values())
    assert files["still"].read_bytes() != b"left by an interrupted commit"
    assert json.loads(files["still"].with_suffix(".json").read_text())["ref"] == ref
    assert rap.render_one(ref, route, store, None)["skipped"] == ["motion", "still"]

    # A pre-fix motion at epoch 6 must not occupy the corrected static or motion paths.
    ir.provenance = types.SimpleNamespace(importer="usd", importer_version="32")
    monkeypatch.setattr(rap, "discover", lambda: [package])
    for still_only, epoch in ((True, 7), (False, 8)):
        assert rap.plan(route, store, still_only=still_only)[0][1]
        assert rap.render_one(ref, route, store, None, still_only=still_only)["written"]
        assert rap.plan(route, store, still_only=still_only) == [(ref, [])]
        receipt = json.loads((rap.render_dir(store / key, route, epoch=epoch) / "still.json").read_bytes())
        assert receipt["usd_texture_transform"] == "ordinary-v1" and receipt["render_epoch"] == epoch
    assert "usd_texture_transform" not in json.loads(files["still"].with_suffix(".json").read_bytes())
    _, proof = rap._simulated_media(store / key, route, None, key, rap._committed)
    assert proof["render_epoch"] == 8 and proof["usd_texture_transform"] == "ordinary-v1"


def _scratch_output(folder, writer):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "still.webp").write_text(f"media {writer}")
    (folder / "still.json").write_text(f"record {writer}")
    return folder / "still.webp", folder / "still.json"


def test_two_writers_of_one_key_leave_a_matching_media_and_record(tmp_path, monkeypatch):
    # A pauses between its two renames while B commits the same key: B must wait for A, then find it committed.
    import threading

    final = tmp_path / "store" / "key" / "still.webp"
    a, b = _scratch_output(tmp_path / "a", "A"), _scratch_output(tmp_path / "b", "B")
    real_replace, results = os.replace, {}

    def writer_b():
        results["B"] = rap._commit(*b, final)

    def replace(src, dst):
        real_replace(src, dst)
        if src == a[0]:  # A's media is in place, its record not yet
            thread = threading.Thread(target=writer_b)
            thread.start()
            thread.join(timeout=0.5)
            results["thread"] = thread

    monkeypatch.setattr(os, "replace", replace)
    results["A"] = rap._commit(*a, final)
    results["thread"].join(timeout=10)
    assert results == {"A": True, "B": False, "thread": results["thread"]}
    assert final.read_text() == "media A" and final.with_suffix(".json").read_text() == "record A"


def test_an_interrupted_commit_never_pairs_new_media_with_a_stale_record(tmp_path, monkeypatch):
    final = tmp_path / "store" / "key" / "still.webp"
    final.parent.mkdir(parents=True)
    final.with_suffix(".json").write_text("record of an earlier, interrupted render")  # its media never landed
    media, record = _scratch_output(tmp_path / "scratch", "new")
    real_replace = os.replace

    def interrupted(src, dst):
        if src == record:
            raise KeyboardInterrupt  # between the media and the record
        real_replace(src, dst)

    monkeypatch.setattr(os, "replace", interrupted)
    with pytest.raises(KeyboardInterrupt):
        rap._commit(media, record, final)
    assert final.read_text() == "media new" and not rap._committed(final)  # a retry renders it again


def test_keyframe_poses_use_the_effective_recipe_and_keep_the_default_first():
    from unienv_sim.assets.composition import Composition, Mount, _merge_keyframes
    from unienv_sim.assets.ir import AssetIR, Joint, Link

    def part(name, keyframes):
        return AssetIR(name, "base", (Link("base"), Link("tip")), (Joint("j", "revolute", "base", "tip"),),
                       keyframes=keyframes, default_keyframe="home")

    arm, hand = part("arm", {"home": {"j": 1.}}), part("hand", {"home": {"j": 2.}, "source only": {"j": 3.}})
    recipe = Composition("arm", {}, (Mount("hand", "arm", "flange", keyframes={"home": {"j": 4.}}),),
                         keyframes={"reset / DROID": {"j": 5.}}, default_keyframe="reset / DROID")
    merged = _merge_keyframes(recipe, {"arm": arm, "hand": hand}, {"arm": "", "hand": "g_"})
    ir = AssetIR("robot", "base", (*arm.links, Link("finger")),
                 (*arm.joints, Joint("g_j", "revolute", "tip", "finger")),
                 keyframes=merged, default_keyframe=recipe.default_keyframe)
    assert [(name, q.tolist()) for name, q in rap._keyframe_poses(ir)] == [
        ("reset / DROID", [5., 4.]), ("home", [1., 4.])]
    assert rap._keyframe_token("home") == "home"
    assert "/" not in rap._keyframe_token("reset / DROID")


def test_keyframe_export_adds_a_class_and_keeps_the_remote_poses_without_the_store(tmp_path, monkeypatch):
    pytest.importorskip("unienv_sim_assets")
    huggingface_hub = pytest.importorskip("huggingface_hub")
    from types import SimpleNamespace

    pid, version = "robots/parts/arms/arm", "0.1.0"
    meta = {"id": pid, "version": version, "kind": "arm"}
    package = rap.Package(f"local://{pid}@{version}", tmp_path, meta)
    store, docs = tmp_path / "store", tmp_path / "docs"
    docs.mkdir()
    remote, remote_files = {}, {}
    folder = rap.render_dir(store / DIGEST, rap.KEYFRAME, "arm")
    for name in ("home", "reset / DROID"):
        still = rap._keyframe_still(folder, name)
        still.parent.mkdir(parents=True)
        still.write_bytes(b"still")
        still.with_suffix(".json").write_text(json.dumps({"content_hash": DIGEST, "keyframe": name,
                                                         "order": ["reset / DROID", "home"]}))

    def card_of(p, sidecar, packages, store, files, stages):
        media = {}
        if store is not None:
            rap._keyframe_media([(store / DIGEST, rap._committed)], pid, meta, DIGEST, media, files)
        return {**meta, "render_key": DIGEST, "digest": DIGEST, "media": media, "snippet": {}}

    class Api:
        def repo_info(self, repo, **kwargs):
            return SimpleNamespace(sha="preview")

        def create_commit(self, repo, operations, **kwargs):
            for op in operations:
                data = op.path_or_fileobj
                remote_files[op.path_in_repo] = data
                remote[op.path_in_repo] = (None, rap._blob_sha(data))
            return SimpleNamespace(oid="preview")

        def hf_hub_download(self, repo, path, **kwargs):
            cached = tmp_path / "remote" / path
            cached.parent.mkdir(parents=True, exist_ok=True)
            cached.write_bytes(remote_files[path])
            return cached

    monkeypatch.setattr(huggingface_hub, "HfApi", Api)
    monkeypatch.setattr(rap, "_published", lambda roots, **kwargs: {})
    monkeypatch.setattr(rap, "discover", lambda: [package])
    monkeypatch.setattr(rap, "_card", card_of)
    monkeypatch.setattr(rap, "_hub_published", lambda api, **kwargs: {(pid, version): DIGEST})
    monkeypatch.setattr(rap, "_remote", lambda api, repo: ("preview", remote))
    monkeypatch.setattr(rap, "_readme", lambda *a: "readme")
    first = rap.export_docs(store, docs=docs)
    assert [p.rsplit("/", 2)[-2] for p in first["upload"] if p.endswith("still.webp")] == [
        "keyframe-home", "keyframe-" + rap._keyframe_token("reset / DROID")]
    snapshot = (docs / rap.SNAPSHOT).read_bytes()
    card = json.loads(snapshot)["packages"][0]
    assert card["keyframes"] == ["reset / DROID", "home"]
    assert all(e["motion"] is None for e in card["media"].values())
    again = rap.export_docs(None, docs=docs)
    assert len(again["kept"]) == 2 and not again["upload"]
    assert (docs / rap.SNAPSHOT).read_bytes() == snapshot


def test_ovphysx_fallback_is_verified_and_kept_in_the_newton_tab(tmp_path, monkeypatch):
    huggingface_hub = pytest.importorskip("huggingface_hub")
    from PIL import Image
    from types import SimpleNamespace

    pid, version, kind = "objects/gso/demo", "0.1.0", "object"
    package = rap.Package(f"{pid}@{version}", tmp_path, {"id": pid, "version": version, "kind": kind})
    sidecar = {"tier": "public", "digest": f"sha256:{DIGEST}", "parts": {}}
    packages = {(pid, version): (package, sidecar)}
    store, docs = tmp_path / "store", tmp_path / "docs"
    docs.mkdir()
    route, klass = rap.OVPHYSX_STILL, "ray-traced-pbr"
    still = rap.render_dir(store / DIGEST, route, kind) / "still.webp"
    still.parent.mkdir(parents=True)
    image = Image.new("RGB", (2, 2))
    image.putpixel((0, 0), (255, 255, 255))
    image.save(still, lossless=True)
    receipt = still.with_suffix(".json")
    proof = {"content_hash": DIGEST, "renderer": route, "render_epoch": rap.render_epoch(route, kind),
             "physics": "ovphysx", "physics_realized": True, "render_mode": "loaded", "render_api": "ovrtx",
             "frames": 1, "resolution": [2, 2]}
    for invalid in ({"content_hash": "b" * 64}, {"render_epoch": 1}, {"physics_realized": False}):
        receipt.write_text(json.dumps({**proof, **invalid}))
        assert not rap._card(package, sidecar, packages, store, {})["media"]
    receipt.write_text(json.dumps(proof))

    folder = f"renders/{pid}/{version}/{klass}"
    remote = {}

    class Api:
        def repo_info(self, repo, **kwargs):
            return SimpleNamespace(sha="preview")

        def create_commit(self, repo, operations, **kwargs):
            for op in operations:
                data = op.path_or_fileobj
                self.hf_hub_download(repo, op.path_in_repo).write_bytes(data)
                remote[op.path_in_repo] = (None, rap._blob_sha(data))
            return SimpleNamespace(oid="preview")

        def hf_hub_download(self, repo, path, **kwargs):
            target = tmp_path / "remote" / path
            target.parent.mkdir(parents=True, exist_ok=True)
            return target

    monkeypatch.setattr(huggingface_hub, "HfApi", Api)
    monkeypatch.setattr(rap, "_published", lambda *a, **kw: packages)
    monkeypatch.setattr(rap, "discover", lambda: [])
    monkeypatch.setattr(rap, "_hub_published", lambda *a, **kw: {(pid, version): DIGEST})
    monkeypatch.setattr(rap, "_remote", lambda *a: ("preview", remote))
    monkeypatch.setattr(rap, "_readme", lambda *a: "readme")

    first = rap.export_docs(store, docs=docs)
    assert {p for p in first["upload"] if p.startswith(folder)} == {f"{folder}/still.webp", f"{folder}/render.json"}
    record = json.loads(Api().hf_hub_download(None, f"{folder}/render.json").read_bytes())
    assert (record["renderer"], record["render_epoch"], record["motion"]) == (route, proof["render_epoch"], False)
    snapshot = (docs / rap.SNAPSHOT).read_bytes()
    card, = json.loads(snapshot)["packages"]
    assert list(card["media"]) == [klass]
    assert card["media"][klass]["renderer"] == route and card["media"][klass]["motion"] is None

    newton = rap.render_dir(store / DIGEST, OVRTX, kind) / "still.webp"
    newton.parent.mkdir(parents=True)
    newton.write_bytes(still.read_bytes())  # Even identical pixels must not relabel an uploaded render.
    newton.with_suffix(".json").write_text("{}")
    files = {}
    preferred = rap._card(package, sidecar, packages, store, files)["media"][klass]
    assert "renderer" not in preferred and files[preferred["still"]] == newton
    for source in (None, store):
        again = rap.export_docs(source, docs=docs)
        assert again["kept"] == [folder] and not again["upload"]
        assert (docs / rap.SNAPSHOT).read_bytes() == snapshot


def test_export_inspection_notes_for_current_and_exact_legacy_readback():
    ledger_key = "asset_parity.cooked_collision_readback"
    detail = "PhysX tensor view does not expose cooked hulls"
    note = {"check": "collision_geometry", "detail": detail, "ledger_key": ledger_key}
    item = {**note, "status": "unavailable", "cause": "coverage"}
    row = {"status": "passed", "admissible": True, "cause": None, "inspection_notes": [note]}
    assert rap._parity_inspection(row, "ovphysx", "cube") == {"inspection_notes": [note]}

    legacy = {"status": "incomplete", "admissible": True, "cause": "coverage", "rung": "loaded",
              "checks": {"native_build": {"passed": 1}}, "evidence": {"items": [item]}}
    assert rap._parity_inspection(legacy, "ovphysx", "cube") == {"inspection_notes": [note]}
    assert (legacy["status"], legacy["cause"]) == ("incomplete", "coverage")
    for changed in ({**legacy, "admissible": False}, {**legacy, "checks": {"native_build": {"failed": 1}}},
                    {**legacy, "checks": {"native_build": {"passed": 1}, "mass": {"approximated": 1}}},
                    {**legacy, "evidence": {"items": [{**item, "detail": "probe resolution too low"}]}}):
        assert "coverage_gaps" in rap._parity_inspection(changed, "ovphysx", "cube")


def test_export_legacy_ovphysx_pose_readback_only_with_exact_cooked_gaps():
    key = "asset_parity.cooked_collision_readback"
    pose = {"check": "kinematics", "detail": "backend does not expose loaded link poses"}
    shapes = {"check": "collision_geometry", "detail": "PhysX tensor view does not expose cooked hulls", "ledger_key": key}
    pairs = {"check": "collision_filter", "detail": "PhysX tensor view does not expose per-pair cooked filter state", "ledger_key": key}

    def row(*notes):
        return {"status": "incomplete", "admissible": True, "cause": "coverage", "rung": "loaded",
                "evidence": {"items": [{**note, "status": "unavailable", "cause": "coverage"} for note in notes]}}

    assert rap._parity_inspection(row(pose, shapes, pairs), "ovphysx", "cube") == {
        "inspection_notes": [{**pose, "ledger_key": None}, shapes, pairs]}
    assert "coverage_gaps" in rap._parity_inspection(row(pose, shapes), "ovphysx", "cube")
    assert "coverage_gaps" in rap._parity_inspection(row(pose, shapes, pairs), "isaaclab", "cube")
    assert "coverage_gaps" in rap._parity_inspection(row(pose, shapes, pairs,
        {"check": "actuator_response", "detail": "probe resolution too low"}), "ovphysx", "cube")


def test_export_documents_only_backend_scoped_impedance():
    key = "asset_parity.live_constraint_rows"
    note = {"check": "actuator_response.impedance", "detail": "No public readback of same-pose live constraint impedance",
            "ledger_key": key}
    item = {"check": note["check"], "detail": note["detail"], "status": "unavailable", "cause": "upstream_observation_unavailable",
            "coverage": "documented_limitation", "limitation": f"docs/backends/upstream/genesis.yaml:{key}"}
    row = {"status": "incomplete", "admissible": True, "cause": "coverage", "rung": "loaded", "evidence": {"items": [item]}}
    assert rap._parity_inspection(row, "genesis", "arm") == {"inspection_notes": [note]}
    assert "coverage_gaps" in rap._parity_inspection(row, "isaaclab-newton", "arm")

    nested = {**item, "evidence": {field: item[field] for field in ("coverage", "limitation")}}
    del nested["coverage"], nested["limitation"]
    row["evidence"]["items"] = [nested]
    assert rap._parity_inspection(row, "genesis", "arm") == {"inspection_notes": [note]}


def test_test_asset_group_uses_authored_metadata_not_kind_or_id():
    ordinary = {"id": "tests/robot", "kind": "arm"}
    assert rap._catalog_group(ordinary) is None
    assert rap._catalog_group({**ordinary, "metadata": {"catalog": {"group": "test"}}}) == "test"
    assert rap._catalog_group({**ordinary, "metadata": {"catalog": {"group": "test-fixture"}}}) is None
    assert rap._catalog_group({**ordinary, "metadata": {"catalog": "test"}}) is None


def test_render_catalogue_separates_test_assets_and_retains_old_rows(tmp_path):
    from types import SimpleNamespace

    def card(asset_id, **extra):
        return {"id": asset_id, "version": "0.1.0", "licenses": ["MIT"], "tier": "public", "nc": False,
                "attribution": "", "media": {"frame": {}}, **extra}

    ordinary, test = card("objects/cube"), card("tests/pid_reference", group="test")
    first = rap._readme(None, "repo", None, [ordinary, test])
    regular, tests = first.split(rap.README_TESTS)
    assert "objects/cube" in regular and "tests/pid_reference" not in regular
    assert "tests/pid_reference" in tests and "objects/cube" not in tests
    cache = tmp_path / "README"
    cache.write_text(first)
    api = SimpleNamespace(hf_hub_download=lambda *a, **kw: cache)
    second = rap._readme(api, "repo", "main", [card("robots/reference_arm", group="test")])
    regular, tests = second.split(rap.README_TESTS)
    assert "objects/cube" in regular and "robots/reference_arm" not in regular
    assert "tests/pid_reference" in tests and "robots/reference_arm" in tests


def test_frame_appearance_masks_background_and_uses_a_deadband():
    import numpy as np

    frame = np.full((4, 4, 3), 255, dtype=np.uint8)
    mask = np.zeros((4, 4), dtype=bool)
    mask[0, 0] = True
    frame[0, 0] = 35
    assert rap._sheet_appearance([(frame, mask)])["background"] == "white"
    frame[0, 0] = 95
    assert rap._sheet_appearance([(frame, mask)], "white")["background"] == "black"
    frame[0, 0] = 84
    assert rap._sheet_appearance([(frame, mask)], "black")["background"] == "black"
    assert rap._sheet_appearance([(frame, mask)], "white")["background"] == "white"
    assert rap._sheet_appearance([(frame, ~mask)])["subject_pixels"] == 15


def test_frame_palette_keeps_legend_and_label_contrast():
    def relative(rgb):
        linear = [c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4 for c in (v / 255 for v in rgb)]
        return sum(c * w for c, w in zip(linear, (.2126, .7152, .0722)))

    for colors, field, panel in rap.SHEET_PALETTES.values():
        for name, rgb in colors.items():
            if name == "grid":
                continue
            for background in (field, panel):
                a, b = sorted((relative(rgb), relative(background)))
                assert (b + .05) / (a + .05) >= 4.5, name


def test_frame_inspection_receives_camera_metadata(monkeypatch, tmp_path):
    from unienv_sim import Asset
    from unienv_sim.assets.ir import AssetIR, Link
    g13 = pytest.importorskip("unienv_sim_assets.publish.frame")

    camera = {"camera": {"left": {"calibrated": True}}}
    asset = Asset(AssetIR("camera", "base", (Link("base"),)))
    package = rap.Package("local://robots/parts/cameras/demo@0.1.0", tmp_path,
                          {"id": "robots/parts/cameras/demo", "version": "0.1.0", "kind": "camera", "metadata": camera})

    def inspect(*args, metadata=None, **kwargs):
        assert metadata is camera
        return {"checks": {"camera": {"status": "passed"}}}

    monkeypatch.setattr(g13, "inspect", inspect)
    _, _, _, legend = rap._frame_marks(asset, package)
    assert legend["checks"] == ["camera passed"]


def test_new_card_exports_media_paths_not_showcase_metadata(tmp_path, monkeypatch):
    pytest.importorskip('huggingface_hub')
    pid, version, klass = 'robots/parts/eefs/demo', '0.1.0', 'raster-no-pbr'
    meta = {'id': pid, 'version': version, 'kind': 'eef'}
    package = rap.Package(f'local://{pid}@{version}', tmp_path, meta)
    folder = f'renders/{pid}/{version}/{klass}'
    media = {'still': f'{folder}/still.webp', 'motion': f'{folder}/motion.webm',
             'render_key': DIGEST, 'note': '', 'motion_version': 2, 'render_epoch': 3, 'showcase': {'engine': 'MuJoCo'}}

    def card_of(package, sidecar, packages, store, files, stages):
        for role in ('still', 'motion'):
            source = tmp_path / role
            source.write_bytes(role.encode())
            files[media[role]] = source
        return {**meta, 'render_key': DIGEST, 'digest': DIGEST, 'media': {klass: media}, 'snippet': {}}

    monkeypatch.setattr(rap, 'discover', lambda: [package])
    monkeypatch.setattr(rap, '_card', card_of)
    monkeypatch.setattr(rap, '_remote', lambda *a: ('a' * 40, {}))
    monkeypatch.setattr(rap, '_hub_published', lambda *a, **kw: {(pid, version): DIGEST})
    monkeypatch.setattr(rap, '_readme', lambda *a: '')
    result = rap.export_docs(None, dry_run=True)
    assert {f'{folder}/{name}' for name in ('still.webp', 'motion.webm', 'render.json')} <= set(result['upload'])


def test_refresh_motion_requires_exact_proof_and_advances_only_its_class(tmp_path, monkeypatch):
    pytest.importorskip("unienv_sim_assets")
    huggingface_hub = pytest.importorskip("huggingface_hub")
    import _asset_catalogue as catalogue

    pid, version, kind, route = 'robots/parts/eefs/demo', '0.1.0', 'eef', 'mujoco.gl'
    digest, parent = DIGEST, 'd' * 40
    store = tmp_path / 'store'
    folder = f'renders/{pid}/{version}/raster-no-pbr'
    legacy = {**rap._identity(digest, route, kind), 'note': '', 'motion': True}
    remote = {f'{folder}/{name}': (None, 'different') for name in ('still.webp', 'render.json', 'motion.webm')}
    record = tmp_path / 'render.json'
    record.write_text(json.dumps(legacy))
    local = rap.outputs(rap.render_dir(store / digest, route, kind, epoch=rap._simulated_epoch(route, kind)),
                        True, motion_version=rap.SIMULATED_MOTION_VERSION)
    proof = {'content_hash': digest, 'renderer': route, 'render_epoch': rap._simulated_epoch(route, kind),
             'motion_version': rap.SIMULATED_MOTION_VERSION, 'showcase': {'engine': 'MuJoCo'}}
    for media in local.values():
        media.parent.mkdir(parents=True, exist_ok=True)
        media.write_bytes(b'new media')
        media.with_suffix('.json').write_text(json.dumps(proof))
    card = {'id': pid, 'version': version, 'kind': kind, 'digest': digest, 'render_key': digest, 'media': {}}

    class Api:
        def hf_hub_download(self, *args, **kwargs):
            return record

    monkeypatch.setattr(huggingface_hub, 'HfApi', Api)
    monkeypatch.setattr(rap, 'discover', lambda: [])
    monkeypatch.setattr(rap, '_remote', lambda *a: (parent, remote))
    monkeypatch.setattr(rap, '_hub_published', lambda *a, **k: {(pid, version): digest})
    monkeypatch.setattr(rap, '_hub_render_key', lambda *a: digest)
    monkeypatch.setattr(rap, '_same', lambda *a: False)
    monkeypatch.setattr(catalogue, 'load_previous', lambda *a: [card])
    monkeypatch.setattr(catalogue, 'prepare', lambda cards, previous, *a, **k: previous)
    monkeypatch.setattr(catalogue, 'documents', lambda *a, **k: {})
    plan = rap.export_docs(store, live=True, dry_run=True, refresh_motion=(route,))
    assert set(plan['upload']) - {'README.md', 'renders/README'} == set(remote)
    assert plan['replaced'] == [folder] and not plan['corrected']
    assert card['media']['raster-no-pbr']['showcase'] == proof['showcase']

    record.write_text(json.dumps({**legacy, 'render_key': 'b' * 64}))
    with pytest.raises(SystemExit, match='frozen simulated motion folder'):
        rap.export_docs(store, live=True, dry_run=True, refresh_motion=(route,))
    local['still'].with_suffix('.json').write_text(json.dumps({**proof, 'content_hash': 'b' * 64}))
    with pytest.raises(ValueError, match='Incorrect simulated motion provenance'):
        rap.export_docs(store, live=True, dry_run=True, refresh_motion=(route,))


def test_gl_studio_keeps_shadows_with_native_floor_and_offsets_only_its_key(monkeypatch):
    import numpy as np
    from unienv_sim import Asset, Intrinsics, Pose
    from unienv_sim.assets.ir import AssetIR, Box, Link, Plane
    from unienv_sim.world import light_texture

    monkeypatch.setattr(light_texture, 'linear_texture', lambda _: np.ones((4, 8, 3)))
    asset = Asset(AssetIR('subject', 'base', (Link('base'),)))
    old, old_values = rap.studio(Path('unused'))
    lo, hi = np.array((-4., 6., 0.)), np.array((-3., 8., 2.))
    fixed, values = rap.studio(Path('unused'), gl_bounds=(lo, hi))
    direction = np.array(values['key_direction'])
    assert values['key_direction'] == old_values['key_direction']
    assert np.dot(np.array(values['key_position']) - (lo + hi) / 2, direction) == pytest.approx(np.linalg.norm(hi-lo))
    for a, b in zip(old.options, fixed.options):
        original, moved = a.value.lights[0], b.value.lights[0]
        assert original.pose.position == (0., 0., 0.)
        assert moved.pose.position == pytest.approx(values['key_position'])
        assert moved.cast_shadows and moved.pose.quat == original.pose.quat and moved.illuminance == original.illuminance
    for route, floor_type, height, lighting in [('mujoco.gl', Plane, 0., fixed), (OVRTX, Box, -.01, old)]:
        scene = rap._scene(asset, None, Pose(), Intrinsics(1, 1, 1, 1), 0., route, lighting)
        floor = scene.objects[-1]
        assert floor.pose.position == (0., 0., height)
        floor_link, = floor.asset.ir.links
        assert isinstance(floor_link.visuals[0].geometry, floor_type)
        assert not floor_link.collisions


def test_subset_receipt_requires_current_structural_usd_proof(tmp_path):
    pytest.importorskip('pxr')
    from dataclasses import replace
    from types import SimpleNamespace
    from unienv_sim.assets.ir import AssetIR, Link, Provenance, SourceLocation, TriangleMesh, VisualGeom

    path = tmp_path / 'partition.usda'
    path.write_text('''#usda 1.0
    def Mesh "Box" {
        uniform token subdivisionScheme = "none"
        uniform token subsetFamily:materialBind:familyType = "partition"
        int[] faceVertexCounts = [3, 3]
        def GeomSubset "A" {
            uniform token elementType = "face"
            uniform token familyName = "materialBind"
            int[] indices = [0]
        }
        def GeomSubset "B" {
            uniform token elementType = "face"
            uniform token familyName = "materialBind"
            int[] indices = [1]
        }
    }
    ''')
    shape = TriangleMesh(((0., 0., 0.), (1., 0., 0.), (0., 1., 0.)), ((0, 1, 2),))
    geoms = tuple(VisualGeom(name, shape, source=SourceLocation(element_path=f'/Box/{name}')) for name in ('A', 'B'))
    link = Link('body', visuals=geoms)
    ir = AssetIR('box', 'body', (link,), provenance=Provenance(str(path), 'usd', '', 'usd', '20'))
    key = next(iter(rap.USD_FACE_MATERIAL_KEYS))
    assert rap._subset_producer(SimpleNamespace(ir=ir), key, 'mujoco.gl') == {'usd_face_materials': 'portable-subsets-v1'}
    for broken in (replace(ir, links=(replace(link, visuals=(geoms[0],)),)),
                   replace(ir, links=(replace(link, visuals=(geoms[0], geoms[0])),)),
                   replace(ir, provenance=replace(ir.provenance, importer_version='13'))):
        with pytest.raises(ValueError, match='expected subset-preserving portable USD input'):
            rap._subset_producer(SimpleNamespace(ir=broken), key, 'mujoco.gl')
    assert rap._subset_producer(None, '0'*64, 'mujoco.gl') == {}


@pytest.mark.parametrize("key,epoch", [(DIGEST, 5), (next(iter(rap.USD_FACE_MATERIAL_KEYS)), 6)])
def test_classic_gl_srgb_bump_does_not_reuse_old_simulated_still(tmp_path, key, epoch):
    route = "mujoco.gl"
    assert rap.render_epoch(route, "object", render_key=key) == epoch
    assert rap.render_epoch(route, "layout") == 5
    assert rap.render_epoch("mujoco.filament", "object") == 3
    target = rap.render_dir(tmp_path / key, route, "object") / "still.webp"
    assert target.parent.parent.name == f"epoch-{epoch}"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"still")
    record = dict(content_hash=key, renderer=route, render_epoch=epoch, **rap._subset_proof(key, route))
    for version, ready in [(rap.SIMULATED_MOTION_VERSION, False), (rap.MOTION_VERSION, True)]:
        target.with_suffix(".json").write_text(json.dumps(dict(record, motion_version=version)))
        assert rap._ready_render(target, rap._committed, key, route, epoch) is ready


@pytest.mark.parametrize('route,klass,option,label', [
    ('mujoco.gl', 'raster-no-pbr', 'refresh_gl_stills', 'MuJoCo GL'),
    ('mujoco.filament', 'raster-pbr', 'refresh_filament_stills', 'MuJoCo Filament'),
])
def test_refresh_stills_only_advances_verified_static_class(tmp_path, monkeypatch, route, klass, option, label):
    huggingface_hub = pytest.importorskip('huggingface_hub')
    import _asset_catalogue as catalogue

    pid, version, kind = 'objects/ycb/demo', '0.1.0', 'object'
    refresh = {option: True}
    store, parent = tmp_path / 'store', 'd' * 40
    folder = f'renders/{pid}/{version}/{klass}'
    remote = {f'{folder}/{name}': (None, 'different') for name in ('still.webp', 'render.json')}
    record = tmp_path / 'render.json'
    legacy = {**rap._identity(DIGEST, route, kind), 'render_epoch': rap.render_epoch(route, kind) - 1,
              'note': '', 'motion': False}
    record.write_text(json.dumps(legacy))
    target = rap.render_dir(store / DIGEST, route, kind) / 'still.webp'
    target.parent.mkdir(parents=True)
    target.write_bytes(b'new still')
    provenance = {'content_hash': DIGEST, 'renderer': route, 'render_epoch': rap.render_epoch(route, kind),
                  'motion_version': rap.MOTION_VERSION, 'frames': 1}
    target.with_suffix('.json').write_text(json.dumps(provenance))
    card = {'id': pid, 'version': version, 'kind': kind, 'digest': DIGEST, 'render_key': DIGEST,
            'media': {klass: {'still': f'{folder}/still.webp'}, 'frame': {'still': 'frame pin'}}}

    class Api:
        def hf_hub_download(self, *args, **kwargs):
            return record

    monkeypatch.setattr(huggingface_hub, 'HfApi', Api)
    monkeypatch.setattr(rap, 'discover', lambda: [])
    monkeypatch.setattr(rap, '_remote', lambda *a: (parent, remote))
    monkeypatch.setattr(rap, '_hub_published', lambda *a, **k: {(pid, version): DIGEST})
    monkeypatch.setattr(rap, '_hub_render_key', lambda *a: DIGEST)
    monkeypatch.setattr(rap, '_same', lambda *a: False)
    monkeypatch.setattr(catalogue, 'load_previous', lambda *a: [card])
    monkeypatch.setattr(catalogue, 'prepare', lambda cards, previous, *a, **k: previous)
    monkeypatch.setattr(catalogue, 'documents', lambda *a, **k: {})
    # A failed/missing refresh has no committed still and leaves the old pin alone.
    receipt = target.with_suffix('.json')
    old_media = card['media'][klass].copy()
    receipt.unlink()
    plan = rap.export_docs(store, live=True, dry_run=True, **refresh)
    assert not plan['replaced'] and card['media'][klass] == old_media
    receipt.write_text(json.dumps(provenance))

    plan = rap.export_docs(store, live=True, dry_run=True, **refresh)
    assert set(plan['upload']) - {'README.md', 'renders/README'} == set(remote)
    assert plan['replaced'] == [folder] and not plan['corrected']
    assert card['media']['frame'] == {'still': 'frame pin'}
    assert card['media'][klass]['render_epoch'] == provenance['render_epoch']

    # A previously current static class must advance only on a proven transform.
    epoch = provenance['render_epoch'] + 2
    corrected = rap.render_dir(store / DIGEST, route, kind, epoch=epoch) / 'still.webp'
    corrected.parent.mkdir(parents=True)
    corrected.write_bytes(b'corrected still')
    proof = {'render_epoch': epoch, 'usd_texture_transform': 'ordinary-v1'}
    corrected.with_suffix('.json').write_text(json.dumps({**provenance, **proof}))
    record.write_text(json.dumps({**legacy, 'render_epoch': provenance['render_epoch']}))
    plan = rap.export_docs(store, live=True, dry_run=True, **refresh)
    assert plan['replaced'] == [folder]
    assert proof.items() <= card['media'][klass].items()
    corrected.unlink()
    corrected.with_suffix('.json').unlink()

    record.write_text(json.dumps({**legacy, 'motion': True}))
    plan = rap.export_docs(store, live=True, dry_run=True, **refresh)
    assert not plan['replaced']  # paired motion is untouched by a still-only request

    record.write_text(json.dumps({**legacy, 'render_key': 'b' * 64}))
    with pytest.raises(SystemExit, match=f'frozen {label} still folder'):
        rap.export_docs(store, live=True, dry_run=True, **refresh)
    target.with_suffix('.json').write_text(json.dumps({**provenance, 'renderer': OVRTX}))
    with pytest.raises(SystemExit, match=f'wrong {label} still provenance'):
        rap.export_docs(store, live=True, dry_run=True, **refresh)

    if route == 'mujoco.filament':
        with pytest.raises(SystemExit, match='refresh Filament separately'):
            rap.export_docs(store, live=True, dry_run=True, refresh_gl_stills=True, **refresh)
        receipt.write_text(json.dumps(provenance))
        record.write_text(json.dumps({**legacy, 'render_epoch': provenance['render_epoch']}))
        card['media'][klass] = old_media
        assert not rap.export_docs(store, live=True, dry_run=True, **refresh)['replaced']
        assert card['media'][klass] == old_media
        card['media'].pop(klass)
        card['filament_pending'] = {'reason': 'pending'}
        remote.pop(f'{folder}/render.json')
        # A partial remote folder or motion in another class protects the version.
        def uploads():
            return set(rap.export_docs(store, live=True, dry_run=True, **refresh)['upload']) - {'README.md', 'renders/README'}

        assert not uploads()
        remote.clear()
        remote[f'renders/{pid}/{version}/raster-no-pbr/motion-v2.webm'] = (None, 'clip')
        assert not uploads()
        remote.clear()
        card['media']['frame']['motion'] = 'motion pin'
        assert not uploads()
        del card['media']['frame']['motion']
        receipt.write_text(json.dumps({**provenance, 'frames': 2}))
        with pytest.raises(SystemExit, match='wrong MuJoCo Filament still provenance'):
            uploads()
        receipt.write_text(json.dumps(provenance))
        assert uploads() == {f'{folder}/render.json', f'{folder}/still.webp'}
        assert card['media'][klass]['render_epoch'] == provenance['render_epoch']
        assert card['media']['frame'] == {'still': 'frame pin'}

        # Simulate the media commit landing, but not its catalogue commit.
        entry = card['media'].pop(klass)
        expected = rap._record_bytes(entry, route, kind)
        remote[f'{folder}/still.webp'] = (rap.sha256(target.read_bytes()).hexdigest(), 'lfs')
        with pytest.raises(SystemExit, match='requires --refresh-filament-stills'):
            rap.export_docs(store, live=True, dry_run=True, adopt_filament_stills=True)

        def adopt():
            return rap.export_docs(store, live=True, dry_run=True, adopt_filament_stills=True, **refresh)

        with pytest.raises(SystemExit, match='unexpected file set'):
            adopt()
        remote[f'{folder}/render.json'] = (None, 'git')
        record.write_bytes(expected)
        assert not uploads() and klass not in card['media']  # opt-in only
        for extra in ('nested/file', 'motion.webm'):
            remote[f'{folder}/{extra}'] = (None, 'extra')
            with pytest.raises(SystemExit, match='unexpected file set'):
                adopt()
            del remote[f'{folder}/{extra}']
        record.write_bytes(expected[:-1] + b' ')
        with pytest.raises(SystemExit, match='SHA-256 mismatch.*render.json'):
            adopt()
        record.write_bytes(expected)
        target.write_bytes(b'new stilL')
        with pytest.raises(SystemExit, match='SHA-256 mismatch.*still.webp'):
            adopt()
        target.write_bytes(b'new still')
        plan = adopt()
        assert plan['adopted'] == [folder] and card['media'][klass] == entry
        assert not set(plan['upload']) & remote.keys() and not plan['replaced']


def test_catalogue_support_only_keeps_exact_live_dependency_and_closure(tmp_path, monkeypatch):
    pytest.importorskip('huggingface_hub')
    import _asset_catalogue as catalogue

    dep, robot, version = 'robots/parts/arms/demo', 'robots/assembled/demo', '0.1.0'
    own, parent = 'b' * 64, 'c' * 40
    repo = rap.REPOS['public']
    def entry(pid, key, parts):
        ref = f'hf://{repo}/{pid}@{version}#sha256:{key}'
        return rap.Package(ref, tmp_path, {'id': pid, 'version': version}), {'parts': parts, 'digest': f'sha256:{key}'}

    dependency = entry(dep, DIGEST, {})
    ref = dependency[0].ref
    packages = {(dep, version): dependency, (robot, version): entry(robot, own, {'arm': ref})}
    frozen = {(dep, version): DIGEST, (robot, version): own}
    prior = {'id': dep, 'version': version, 'digest': DIGEST, 'published': True, 'media': {'legacy': {}}}
    key = rap.combine(own, [DIGEST])
    def hub(*args, inventory, **kwargs):
        inventory.extend((pid, ver, 'public', None, f'sha256:{digest}') for (pid, ver), digest in frozen.items())
        return frozen

    def card(package, sidecar, available_packages, *args):
        assert package.metadata['id'] == robot
        assert rap._render_key(package, sidecar, available_packages) == key
        return {**package.metadata, 'kind': 'assembled', 'digest': own, 'render_key': key,
                'snippet': {}, 'media': {}}

    def prepare(cards, previous, *args, **kwargs):
        assert [c['id'] for c in cards] == [robot]
        assert previous == [prior] and previous[0]['media'] == {'legacy': {}}
        return [*cards, *previous]

    monkeypatch.syspath_prepend(str(scripts))
    monkeypatch.setattr(rap, '_remote', lambda *a: (parent, {}))
    monkeypatch.setattr(rap, '_hub_published', hub)
    monkeypatch.setattr(rap, '_hub_render_key', lambda *a: key)
    monkeypatch.setattr(rap, '_published', lambda *a, **kw: packages)
    monkeypatch.setattr(rap, 'discover', lambda: [])
    monkeypatch.setattr(rap, '_readme', lambda *a: '')
    monkeypatch.setattr(rap, '_card', card)
    monkeypatch.setattr(catalogue, 'load_previous', lambda *a: [prior])
    monkeypatch.setattr(catalogue, 'prepare', prepare)
    monkeypatch.setattr(catalogue, 'documents', lambda *a, **k: {})
    result = rap.export_docs(None, live=True, dry_run=True, support_only=[ref])
    assert result['catalogue_cards'] == 2 and result['packages'] == 1
    # A static GL refresh can share this closure only with an explicit ID hold, not a glob.
    prior['kind'] = 'arm'
    refresh = dict(live=True, dry_run=True, support_only=[ref], refresh_gl_stills=True)
    for hold in ([], ['robots/parts/*'], [robot]):
        with pytest.raises(SystemExit, match='explicit hold'):
            rap.export_docs(tmp_path, hold=hold, **refresh)
    result = rap.export_docs(tmp_path, hold=[dep], **refresh)
    assert result['catalogue_cards'] == 2 and result['packages'] == 1 and not result['replaced']
    for extra in (dict(refresh_previous_frame=True), dict(refresh_motion=[OVRTX]), dict(historic_gl_cards=[prior])):
        with pytest.raises(SystemExit, match='separate export'):
            rap.export_docs(tmp_path, hold=[dep], **refresh, **extra)
    with pytest.raises(SystemExit, match='not an exact published dependency'):
        rap.export_docs(None, live=True, dry_run=True, support_only=[packages[robot, version][0].ref])
    prior['digest'] = own
    with pytest.raises(SystemExit, match='not an exact published dependency'):
        rap.export_docs(None, live=True, dry_run=True, support_only=[ref])


def test_legacy_marvin_render_retains_side_specific_arm_control_after_rename():
    pytest.importorskip("unienv_sim_collection")
    from unienv_sim_collection.embodiments._profiles import ARMS

    for side, suffix in [('left', 'L'), ('right', 'R')]:
        legacy = ARMS[f'marvin_{side}']
        assert legacy == ARMS[f'marvin_ccs_696_{side}']
        assert legacy.joints == tuple(f'Joint{i}_{suffix}' for i in range(1, 8))


def test_published_mirror_defaults_to_stable_but_keeps_pinned_prerelease_dependency(tmp_path):
    pytest.importorskip('unienv_sim_assets')
    public = 'UniEnvOrg/unienv-sim-assets'
    obj, robot, only, withdrawn = ('objects/gso/jenga', 'robots/assembled/robot', 'objects/gso/pre_only',
                                    'objects/gso/withdrawn')
    stable, future = '0.1.0', '0.2.0-rc.1'
    dig0, dig1 = f'sha256:{DIGEST}', f'sha256:{"b" * 64}'
    data = {}

    def add(pid, ver, digest, *, yanked=None, parts=None):
        data.setdefault(pid, {})[ver] = {'digest': digest, 'yanked': yanked}
        folder = tmp_path / 'packages' / pid / ver
        folder.mkdir(parents=True)
        (folder / 'sidecar.json').write_text(json.dumps(dict(id=pid, version=ver, digest=digest, tier='public',
            attribution={}, parity={}, kind='assembled' if parts else 'object', file_licenses={}, parts=parts or {})))

    add(obj, stable, dig0)
    add(obj, '0.1.1', dig1, yanked={'reason': 'withdrawn'})
    add(obj, future, dig1)
    add(only, future, dig1)
    add(robot, stable, dig0, parts={'body': f'hf://{public}/{only}@{future}#{dig1}'})
    add(withdrawn, stable, dig0, yanked={'reason': 'withdrawn'})
    (tmp_path / 'index.json').write_text(json.dumps({'schema': 1, 'tier': 'public', 'packages': data}))
    packages = rap._published([str(tmp_path)])
    assert set(packages) == {(obj, stable), (robot, stable), (only, future)}
    assert packages[only, future][0].ref == f'hf://{public}/{only}@{future}#{dig1}'


def test_live_export_does_not_stage_prerelease_default_media(tmp_path, monkeypatch):
    huggingface_hub = pytest.importorskip('huggingface_hub')
    import _asset_catalogue as catalogue

    pid, only = 'objects/gso/jenga', 'objects/gso/pre_only'
    stable, future = '0.1.0', '0.1.1-lod.1'
    parent = 'd' * 40
    stable_card = {'id': pid, 'version': stable, 'kind': 'object', 'title': 'Jenga', 'digest': DIGEST,
                   'render_key': DIGEST, 'published': True, 'license_complete': True,
                   'snippet': {'local': None}, 'media': {}}
    stable_card['correction_pending'] = True  # keep this fixture independent of renderer outputs
    row = lambda ident, ver, dig: rap.Package(f'local://{ident}@{ver}', tmp_path, {'id': ident, 'version': ver})
    selected = []
    current = {}

    def frozen(*args, inventory=None, **kwargs):
        if inventory is not None:
            inventory.extend([(pid, stable, 'public', None, f'sha256:{DIGEST}'),
                              (pid, future, 'public', None, f'sha256:{"b"*64}'),
                              (only, future, 'public', None, f'sha256:{"c"*64}')])
        return {(pid, stable): DIGEST, (pid, future): 'b'*64, (only, future): 'c'*64}

    def make_card(package, *args, **kwargs):
        selected.append(package.ref)
        assert package.ref == f'local://{pid}@{stable}'
        return {**stable_card, 'media': {}}

    original = catalogue.documents
    def documents(*args, **kwargs):
        current.update(original(*args, **kwargs))
        return current

    monkeypatch.setattr(huggingface_hub, 'HfApi', lambda: object())
    monkeypatch.setattr(rap, '_remote', lambda *a: (parent, {}))
    monkeypatch.setattr(rap, '_hub_published', frozen)
    monkeypatch.setattr(rap, 'discover', lambda: [row(pid, stable, DIGEST), row(pid, future, 'b'*64), row(only, future, 'c'*64)])
    monkeypatch.setattr(rap, '_card', make_card)
    monkeypatch.setattr(rap, '_hub_render_key', lambda *a: DIGEST)
    monkeypatch.setattr(catalogue, 'load_previous', lambda *a: [])
    monkeypatch.setattr(catalogue, 'documents', documents)
    plan = rap.export_docs(None, live=True, dry_run=True, hold=(pid,))
    assert selected == [f'local://{pid}@{stable}'] and plan['catalogue_cards'] == 1
    entry, = json.loads(current[catalogue.INDEX])['assets']
    assert entry['version'] == stable and [v['version'] for v in entry['versions']] == [future, stable]
    assert not any(path.startswith('renders/objects/') for path in plan['upload'])


@pytest.mark.parametrize(('nc_ver', 'nc_digest', 'yanked'), [
    ('0.1.0', DIGEST, None),               # identical version/digest still has ambiguous ownership
    ('0.1.0', 'b' * 64, None),            # cannot overwrite the frozen digest from another repo
    ('0.1.1', 'b' * 64, None),            # bare card ID collides despite distinct versions
    ('0.2.0-rc.1', 'b' * 64, None),       # don't advertise gated prerelease on public card
    ('0.1.0', 'b' * 64, {'reason': 'removed'}),  # hidden from defaults, but historically frozen
])
@pytest.mark.parametrize('live', [False, True])
def test_cross_tier_index_overlap_aborts_entire_export(tmp_path, monkeypatch, nc_ver, nc_digest, yanked, live):
    huggingface_hub = pytest.importorskip('huggingface_hub')
    pid = 'objects/gso/jenga'
    hashes = {'public': ('0.1.0', DIGEST, None), 'nc': (nc_ver, nc_digest, yanked)}
    snapshots = {}
    for tier, (version, digest, withdrawn) in hashes.items():
        index = tmp_path / f'{tier}.json'
        index.write_text(json.dumps({'schema': 1, 'tier': tier, 'packages': {
            pid: {version: {'digest': f'sha256:{digest}', 'yanked': withdrawn, 'release': 'release/2026-12-10.1'}}}}))
        snapshots[rap.REPOS[tier]] = index
    calls = []

    class Api:
        def hf_hub_download(self, repo, path, **kwargs):
            assert path == 'index.json'  # no gated archive, sidecar, or render opens
            calls.append(repo)
            return snapshots[repo]

    def forbidden(*args, **kwargs):
        pytest.fail('overlap must stop before materializing or assembling an upload')

    monkeypatch.setattr(huggingface_hub, 'HfApi', Api)
    monkeypatch.setattr(rap, '_remote', lambda *a: ('d' * 40, {}))
    for method in ('_published', 'discover', '_card', '_readme'):
        monkeypatch.setattr(rap, method, forbidden)
    inventory = []
    with pytest.raises(SystemExit, match='cross-tier source ID overlap') as exc:
        rap._hub_published(Api(), inventory=inventory)
    assert inventory == [] and nc_digest not in str(exc.value)
    assert calls == list(rap.REPOS.values())
    calls.clear()
    # `dry_run=False` on a completely local fake: commit methods are not provided.
    # `exclude` must not override the preflight, because historic media still share paths.
    with pytest.raises(SystemExit, match='cross-tier source ID overlap'):
        rap.export_docs(None, docs=tmp_path, live=live, exclude=(pid,))
    assert calls == list(rap.REPOS.values())
    assert {p.name for p in tmp_path.iterdir()} == {'public.json', 'nc.json'}


def test_published_mirrors_reject_cross_tier_and_immutable_conflicts_before_sidecar(tmp_path, monkeypatch):
    pid = 'objects/gso/jenga'

    def mirror(subdir, tier, version, digest, *, sidecar_tier=None):
        root = tmp_path / subdir
        root.mkdir()
        (root / 'index.json').write_text(json.dumps({'schema': 1, 'tier': tier, 'packages': {
            pid: {version: {'digest': f'sha256:{digest}'}}}}))
        if sidecar_tier:
            folder = root / 'packages' / pid / version
            folder.mkdir(parents=True)
            (folder / 'sidecar.json').write_text(json.dumps({'id': pid, 'version': version, 'tier': sidecar_tier,
                'digest': f'sha256:{digest}', 'kind': 'object', 'file_licenses': {}, 'attribution': {}, 'parity': {}}))
        return str(root)

    public = mirror('public', 'public', '0.1.0', DIGEST, sidecar_tier='public')
    same = mirror('same', 'public', '0.1.0', DIGEST, sidecar_tier='public')
    later = mirror('later', 'public', '0.2.0', 'c' * 64, sidecar_tier='public')
    nc = mirror('nc', 'nc', '0.2.0-rc.1', 'b' * 64)
    immutable_conflict = mirror('other', 'public', '0.1.0', 'b' * 64)
    mislabeled = mirror('mislabeled', 'public', '0.2.0', DIGEST, sidecar_tier='nc')

    assert set(rap._published([public, same, later])) == {(pid, '0.1.0'), (pid, '0.2.0')}

    def no_archive(*args):
        pytest.fail('invalid tier/ownership must not open archives')
    monkeypatch.setattr(rap, '_archived_metadata', no_archive)
    for order in ([public, nc], [nc, public]):
        with pytest.raises(SystemExit, match='cross-tier source ID overlap'):
            rap._published(order)
    with pytest.raises(SystemExit, match='cross-tier source ID overlap'):
        rap._published([nc], owners={pid: rap.REPOS['public']})
    with pytest.raises(SystemExit, match='conflicting digest across same-tier mirrors'):
        rap._published([public, immutable_conflict])
    with pytest.raises(SystemExit, match='sidecar tier disagrees'):
        rap._published([mislabeled])


def test_showcase_projects_out_welded_scene_base_and_respects_loaded_order():
    from types import SimpleNamespace
    import numpy as np
    from unienv_sim.assets.ir import Joint

    anchor = Joint('placement', 'floating', 'world', 'base')
    swing = Joint('swing', 'revolute', 'base', 'door')
    slide = Joint('slide', 'prismatic', 'base', 'bin')
    source = SimpleNamespace(scene_base='placement', movable_joints=(anchor, swing, slide))
    runtime = SimpleNamespace(movable_joints=(slide, swing))
    authored = np.arange(18).reshape(2, 9)
    np.testing.assert_array_equal(rap._loaded_trajectory(authored, source, runtime), authored[:, [8, 7]])
    with pytest.raises(ValueError, match='joint names differ'):
        rap._loaded_trajectory(authored, source, SimpleNamespace(movable_joints=(slide,)))


def test_layout_plans_only_viewer_stills_without_loading_single_asset(tmp_path, monkeypatch):
    room = rap.Package('local://layouts/room@0.1.0', tmp_path, {'kind': 'layout'})
    routes = {'raster-no-pbr': 'mujoco.gl', 'raster-pbr': 'mujoco.filament', 'ray-traced-pbr': OVRTX}
    assert rap._card_routes('layout') == routes
    assert rap._card_routes('object') == {**routes, 'frame': rap.FRAME}
    assert {r for r in rap.RENDERERS if rap._applies(room, r)} == set(routes.values())
    monkeypatch.setattr(rap, 'discover', lambda: [room])
    monkeypatch.setattr(rap, 'content_hash', lambda ref: DIGEST)
    monkeypatch.setattr(rap, '_load', lambda *a: pytest.fail('not a single asset'))
    for route in routes.values():
        assert rap.plan(route, tmp_path) == [(room.ref, ['still'])]
    for route in (rap.FRAME, rap.KEYFRAME, rap.PREVIEW, rap.OVPHYSX_STILL):
        assert rap.plan(route, tmp_path) == []


def test_layout_gallery_uses_pinned_parts_baked_rig_and_current_route_epochs(tmp_path):
    pytest.importorskip('unienv_sim_assets')
    root = 'hf://UniEnvOrg/unienv-sim-assets/'
    version = '0.1.0'

    def package(pid, kind, digest, parts):
        ref = f'{root}{pid}@{version}#sha256:{digest}'
        meta = {'id': pid, 'kind': kind, 'version': version, 'licenses': {'*': 'MIT'}}
        return rap.Package(ref, tmp_path / pid, meta), {'digest': f'sha256:{digest}', 'parts': parts, 'tier': 'public'}

    part = package('objects/table', 'object', DIGEST, {})
    room = package('layouts/room', 'layout', 'c' * 64, {'table': part[0].ref})
    packages = {('objects/table', version): part}
    assert rap._render_key(*part, packages) == DIGEST
    key = rap._render_key(*room, packages)
    assert key == rap.combine('c' * 64, [DIGEST])
    new_part = package('objects/table', 'object', 'd' * 64, {})
    new_room = package('layouts/room', 'layout', 'c' * 64, {'table': new_part[0].ref})
    assert rap._render_key(*new_room, {('objects/table', version): new_part}) != key
    store = tmp_path / 'store'
    routes = rap._card_routes('layout')
    for route in routes.values():
        epoch = rap.render_epoch(route, 'layout', render_key=key)
        assert epoch == rap.RENDERERS[route].render_epoch
        assert rap._identity(DIGEST, route, 'object')['env'] == rap.HDRI['sha256'][:12]
        folder = rap.render_dir(store / key, route, 'layout')
        assert folder.name == 'env-layout' and folder.parent.name == f'epoch-{epoch}'
        folder.mkdir(parents=True)
        receipt = {'content_hash': key, 'renderer': route, 'render_epoch': epoch, 'frames': 1,
                   'motion_version': rap.MOTION_VERSION, 'lighting': {'baked': {'ev': 8}, 'selection': {'option': 0}}}
        # Even a stray committed motion must not get added to this gallery.
        for path in rap.outputs(folder, animated=True).values():
            path.write_bytes(b'example')
            path.with_suffix('.json').write_text(json.dumps(receipt))
    files = {}
    card = rap._card(*room, packages, store, files)
    assert card['layout_parts'] == [part[0].ref] and card['render_key'] == key
    assert card['media'].keys() == routes.keys()
    assert len(files) == 3 and all(path.endswith('/still.webp') for path in files)
    for klass, entry in card['media'].items():
        assert entry['motion'] is None and not entry['note']
        record = rap._record(entry, routes[klass], 'layout')
        assert record['render_key'] == key and record['env'] == 'layout' and record['motion'] is False
        assert record['render_epoch'] == rap.RENDERERS[routes[klass]].render_epoch
    for changes in ({'content_hash': DIGEST}, {'render_epoch': 0}, {'frames': 2}, {'lighting': {}}):
        (folder / 'still.json').write_text(json.dumps({**receipt, **changes}))
        assert len(rap._card(*room, packages, store, {})['media']) == 2
        with pytest.raises(ValueError, match='conflicting receipt'):
            rap._needs_current_render(folder / 'still.webp', key, route, epoch, 'layout')


@pytest.mark.parametrize('route,steps', [('mujoco.gl', 10), ('mujoco.filament', 0), (OVRTX, 0)])
def test_render_layout_replays_exact_baked_scene_once(tmp_path, monkeypatch, route, steps):
    from types import SimpleNamespace

    import numpy as np
    import unienv_sim
    from unienv_sim.conformance import scenes
    assets = pytest.importorskip('unienv_sim_assets')
    layout = pytest.importorskip('unienv_sim_assets.layout')
    rooms = pytest.importorskip('unienv_sim_collection.scenes')

    pin = f'hf://UniEnvOrg/unienv-sim-assets/layouts/room@0.1.0#sha256:{DIGEST}'
    selector = 'hf://UniEnvOrg/unienv-sim-assets/layouts/room@^0.1'
    package = rap.Package(selector, tmp_path, {'kind': 'layout'})
    camera = layout.layout_review_camera([((0, 0), (4, 4))])
    baked = {'dome': 'pinned-dome', 'ev': 8}
    events = []
    frame = np.zeros((1, 480, 640, 3), dtype=np.uint8)
    frame[:, 240:] = 255
    pipeline = SimpleNamespace(render=lambda names: {names[0]: {'rgb': frame}},
                               output_metadata=lambda *a: {'renderer': route, 'lighting': {'option': 0}})
    world = SimpleNamespace(render_pipeline=pipeline, backend_name=rap.RENDERERS[route].physics, device='cpu',
                            scene=SimpleNamespace(snapshot=lambda: None, add_camera=events.append),
                            step=lambda: events.append('step'), close=lambda: events.append('closed'))
    monkeypatch.setattr(rap, '_find', lambda ref: package)
    monkeypatch.setattr(rap, 'content_hash', lambda ref: DIGEST)
    monkeypatch.setattr(rap, '_layout_camera', lambda *args: camera)
    monkeypatch.setattr(assets, 'resolve', lambda ref, offline: SimpleNamespace(ref=pin))
    monkeypatch.setattr(layout, 'read_layout', lambda path, pinned: SimpleNamespace(shell='shell', lighting=baked))
    monkeypatch.setattr(rooms, 'build_room', lambda world, ref: events.append(ref))
    monkeypatch.setattr(scenes, 'initialize', lambda world, seed: events.append('initialized'))
    monkeypatch.setattr(unienv_sim, 'make_world', lambda *args, **kwargs: world)
    result = rap.render_one(selector, route, tmp_path, None)
    assert result['written'] == ['still'] and result['frames'] == 1
    record = json.loads((rap.render_dir(tmp_path / DIGEST, route, 'layout') / 'still.json').read_bytes())
    assert record['lighting']['baked'] == baked and record['ref'] == pin and 'studio' not in record
    assert rap.render_one(selector, route, tmp_path, None)['skipped'] == ['still']
    assert events == [pin, camera, 'initialized', *(['step'] * steps), 'closed']


@pytest.mark.parametrize('name', ['ceiling_light_0', 'wall_light_1'])
def test_layout_camera_treats_mounted_light_as_decor(name):
    from types import SimpleNamespace

    from unienv_sim import Pose
    from unienv_sim.assets import Asset, AssetIR, Box, CollisionGeom, Link
    from unienv_sim.scene import ObjectSpec
    layout = pytest.importorskip('unienv_sim_assets.layout')

    shell = layout.ProceduralShell((4, 4, 3), None, None, 0.0)
    shade = Link('lamp', collisions=(CollisionGeom('shade', Box((0.4, 0.4, 0.5))),))
    light = ObjectSpec(name, Asset(AssetIR('light', 'lamp', (shade,))),
                       pose=Pose((1, 0.5, 2.75)), fixed=True)
    scene = SimpleNamespace(objects=(shell, light), robots=())
    assert rap._layout_camera(scene, shell) == layout.layout_review_camera([((-2, -2), (2, 2))],
                                                                          resolution=rap.RESOLUTION)


def test_layout_camera_uses_spec_pose_for_loose_articulation_and_rigid_robot(monkeypatch):
    from types import SimpleNamespace

    import numpy as np
    from unienv_sim import Pose
    from unienv_sim.assets import Asset, AssetIR, Box, CollisionGeom, Joint, Link
    from unienv_sim.scene import ObjectSpec, RobotSpec
    layout = pytest.importorskip('unienv_sim_assets.layout')

    shell = layout.ProceduralShell((4, 4, 3), None, None, 0.0)
    body = Link('body', collisions=(CollisionGeom('box', Box((0.2, 0.2, 0.2))),))
    hinge = Joint('hinge', 'revolute', 'body', 'lid')
    prop = Asset(AssetIR('prop', 'body', (body, Link('lid')), (hinge,)))
    loose = ObjectSpec('loose', prop, pose=Pose((1, 0, 0.1)), fixed=False)
    rigid = RobotSpec('rigid', Asset(AssetIR('rigid', 'body', (body,))), base_pose=Pose((-1, 0, 0.1)))
    scene = SimpleNamespace(objects=(shell, loose), robots=(rigid,))
    monkeypatch.setattr(layout, 'layout_review_camera', lambda floors, subjects, **kwargs: subjects)
    subjects = rap._layout_camera(scene, shell)
    np.testing.assert_allclose(np.mean(subjects, axis=1), [[1, 0, 0.1], [-1, 0, 0.1]])


@pytest.mark.parametrize('listing', [{}, {'mass': 1.875}])
def test_alias_card_reuses_exact_design_still_and_links_variants(tmp_path, listing):
    pytest.importorskip('unienv_sim_assets')
    from _asset_catalogue import _public_nc_card, link_designs

    version = '0.1.0'
    packages = {}

    def add(pid, digest, parts, **fields):
        ref = f'hf://UniEnvOrg/unienv-sim-assets/{pid}@{version}#sha256:{digest}'
        meta = {'id': pid, 'kind': 'object', 'version': version, 'licenses': {'*': 'MIT'}, **fields}
        pair = rap.Package(ref, tmp_path / pid, meta), {'digest': f'sha256:{digest}', 'parts': parts, 'tier': 'public'}
        packages[pid, version] = pair
        return pair

    design = add('objects/table', DIGEST, {})
    pin = design[0].ref
    alias = add('objects/half', 'c' * 64, {'alias': pin}, alias={'of': pin, 'scale': .5, **listing})
    variant = add('objects/blue', 'd' * 64, {}, metadata={'variant_of': 'objects/table'})
    assert not any(rap._applies(alias[0], r) for r in rap.RENDERERS)
    route = 'mujoco.gl'
    folder = rap.render_dir(design[0].path / 'renders', route, 'object', render_key=DIGEST)
    folder.mkdir(parents=True)
    receipt = {'content_hash': DIGEST, 'renderer': route, 'motion_version': rap.MOTION_VERSION,
               'render_epoch': rap.render_epoch(route, 'object', render_key=DIGEST)}
    paths = rap.outputs(folder, animated=True)
    for path in paths.values():
        path.write_bytes(b'example')
        path.with_suffix('.json').write_text(json.dumps(receipt))
    files = {}
    original, copy, blue = cards = [rap._card(*pair, packages, None, files) for pair in (design, alias, variant)]
    link_designs(cards)
    assert copy['alias_of'] == pin and copy['scale'] == .5
    for card in (copy, _public_nc_card(copy)):
        if listing:
            assert card['mass'] == listing['mass']
        else:
            assert 'mass' not in card
    assert blue['variant_of'] == 'objects/table'
    assert original['aliases'] == ['objects/half'] and original['variants'] == ['objects/blue']
    assert copy['render_key'] == original['render_key'] == DIGEST and copy['digest'] != DIGEST
    media, = copy['media'].values()
    assert files[media['still']] == paths['still'] and media['motion'] is None


@pytest.mark.parametrize('route,step', [('mujoco.gl', 2), ('mujoco.filament', 2), (rap.FRAME, 1), (OVRTX, 0)])
def test_ordinary_transform_epoch_is_an_exact_usd_proof(tmp_path, route, step):
    from types import SimpleNamespace

    def producer(importer, version):
        provenance = SimpleNamespace(importer=importer, importer_version=version)
        return rap._transformed_asset(SimpleNamespace(ir=SimpleNamespace(provenance=provenance)), route)

    assert producer('usd', '32') == bool(step)
    assert not producer('usd', '31') and not producer('usd', '33') and not producer('mjcf', '32')
    root = tmp_path / DIGEST
    legacy = rap.render_epoch(route, 'object', render_key=DIGEST)
    current = rap.render_epoch(route, 'object', render_key=DIGEST, transformed=True)
    assert current == legacy + step
    if not step:
        return
    roots = [(root, rap._committed)]
    assert rap._store_epoch(roots, route, 'object', DIGEST) == (legacy, {})
    still = rap.render_dir(root, route, epoch=current) / 'still.webp'
    still.parent.mkdir(parents=True)
    still.write_bytes(b'proof required')
    receipt = {'renderer': route, 'content_hash': DIGEST, 'render_epoch': current,
               'usd_texture_transform': 'ordinary-v1', 'motion_version': rap.MOTION_VERSION}
    for invalid in ({'renderer': OVRTX}, {'content_hash': 'b' * 64}, {'render_epoch': legacy},
                    {'usd_texture_transform': None}, {'usd_texture_transform': 'unreviewed'}):
        still.with_suffix('.json').write_text(json.dumps({**receipt, **invalid}))
        with pytest.raises(ValueError, match='invalid transformed USD receipt'):
            rap._store_epoch(roots, route, 'object', DIGEST)
    still.with_suffix('.json').write_text(json.dumps(receipt))
    epoch, edits = rap._store_epoch(roots, route, 'object', DIGEST)
    assert epoch == current
    entry = {'render_key': DIGEST, 'motion': None, 'note': '', **edits}
    record = rap._record(entry, route, 'object')
    assert record['usd_texture_transform'] == 'ordinary-v1' and record['render_epoch'] == current
    assert rap._epoch_bump(rap._identity(DIGEST, route, 'object'), entry, route,
                           {'digest': DIGEST, 'render_key': DIGEST, 'kind': 'object'}, DIGEST)
    assert rap._remote_identity(record, DIGEST, route, 'object', None)['render_epoch'] == current


def _still_pair(tmp_path, monkeypatch, *, change=None, different_ir=False):
    from hashlib import sha256
    from types import SimpleNamespace
    from unienv_sim_assets.spec import package_digest

    pid = 'objects/abo/example'
    packages = {}
    row = {}
    store = tmp_path / 'store'
    fields = ('parent', 'published', 'successor') if change == 'chain' else ('parent', 'published')
    for index, field in enumerate(fields):
        version = f'0.1.{index}'
        path = tmp_path / version
        path.mkdir()
        meta = {'id': pid, 'kind': 'object', 'version': version, 'metadata': {'noun': 'sphere' if index else 'ball'}}
        if index and change in ('metadata', 'chain'):
            meta['metadata']['mass'] = 41 + index
        (path / 'package.json').write_text(json.dumps(meta))
        (path / 'model.obj').write_text('new mesh' if index and change == 'mesh' else 'same mesh')
        hashes = {p.name: sha256(p.read_bytes()).hexdigest() for p in path.iterdir()}
        manifest = {'hashes': hashes, 'version': 1, 'sources': {'*': 'model.xml'}}
        if index and change == 'manifest':
            manifest['version'] = 2
        if index and change == 'package_hash':
            manifest['hashes']['package.json'] = '0' * 64
        (path / 'manifest.json').write_text(json.dumps(manifest))
        digest = package_digest({p.name: sha256(p.read_bytes()).hexdigest() for p in path.iterdir()})
        ref = f'local://{pid}@{version}'
        packages[ref] = rap.Package(ref, path, meta)
        row[field] = f'hf://{rap.REPOS["public"]}/{pid}@{version}#{digest}'
        if not index:
            key = row['render_key'] = digest[7:]
            for route in rap.PARENT_STILL_ROUTES:
                folder = rap.render_dir(store / key, route)
                folder.mkdir(parents=True)
                (folder / 'still.webp').write_bytes(b'irrelevant bytes')
                record = dict(ref=ref, content_hash=key, renderer=route, render_epoch=rap.render_epoch(route),
                              motion_version=1, frames=1)
                (folder / 'still.json').write_text(json.dumps(record))
    monkeypatch.setattr(rap, '_find', packages.__getitem__)
    monkeypatch.setattr(rap, '_load', lambda p: (SimpleNamespace(ir=SimpleNamespace(
        content_hash=lambda: p.ref if different_ir else DIGEST)), None))
    return f'local://{pid}@0.1.1', row, store


@pytest.mark.parametrize('change', [
    'chain', 'mass', 'collider', 'texture', 'material', 'mesh', 'transform', 'collision-source', 'standing',
    'missing', 'camera', 'studio', 'epoch', 'held', 'corrected', 'lighting', 'fallback', 'mujoco.gl', 'mujoco.filament',
])
def test_picture_only_reuse(tmp_path, monkeypatch, change):
    from hashlib import sha256
    from types import SimpleNamespace

    from PIL import Image
    from unienv_sim.assets import ir
    from unienv_sim.assets._resources import bind
    from unienv_sim_assets.publish import ovrtx

    patch = {'texture': 'mesh', 'chain': 'chain'}.get(change, 'metadata')
    ref, row, store = _still_pair(tmp_path, monkeypatch, change=patch)
    monkeypatch.syspath_prepend(str(scripts))
    monkeypatch.setattr(rap, 'hdri_path', lambda: None)
    monkeypatch.setattr(rap, '_still_studio', lambda _: {'hdri': rap.HDRI})
    monkeypatch.setattr(rap, '_groups', lambda *args: [])

    def load(package):
        child = package.ref == ref
        patch = change if child else ''
        if patch == 'standing':
            package.metadata.update(frame={'up': '+z'})
            package.metadata['metadata']['legacy_standing_quaternion_wxyz'] = [0, 0, 0, 1]
        geom = ir.Box((1., 1., 1.))
        material = ir.PBRMaterial(base_color_texture='map', roughness=.5 if patch == 'material' else 1.)
        visual = ir.VisualGeom('v', ir.Box((1., 1., 1.1)) if patch == 'mesh' else geom,
                               ir.Pose((.01 if patch == 'transform' else 0., 0., 0.)), material)
        # A changed collision name has no effect on bounds, but still disqualifies a collision-sourced link.
        collider = ir.CollisionGeom('new' if patch == 'collision-source' else 'c',
                                    ir.Box((2., 2., 2.)) if patch == 'collider' else geom)
        mass = 2. if patch == 'mass' else 1.
        if change == 'chain':
            mass = package.metadata['metadata'].get('mass', 41.)
        link = ir.Link('root', ir.Inertial(mass),
                       () if change == 'collision-source' else (visual,), (collider,))
        asset = ir.AssetIR('asset', 'root', (link,))
        return SimpleNamespace(ir=bind(asset, {'map': package.path / 'model.obj'})), None

    monkeypatch.setattr(rap, '_load', load)
    route = change if change.startswith('mujoco.') else OVRTX
    path = rap.render_dir(store / row['render_key'], route) / 'still.webp'
    frame = Image.new('RGB', rap.RESOLUTION)
    frame.putpixel((0, 0), (255, 255, 255))
    frame.save(path, lossless=True)
    data = path.read_bytes()
    card = dict(rap._identity(row['render_key'], route, 'object'), motion=False, note='')
    if change == 'collider':
        card['versions'] = {'ovrtx': 'recorded'}
    if change == 'corrected':
        card['render_realization'] = rap.render_realization.IDENTITY
    if change == 'lighting':
        card['lighting'] = {'fallbacks': ['sky']}
    if change in ('camera', 'studio'):
        card[change] = {'bad': True}
    if change == 'held':
        monkeypatch.setattr(rap, 'NATIVE_VISUAL_CORRECTIONS', {row['render_key']})
    if change == 'epoch':
        card['render_epoch'] += 1
    if change == 'fallback':
        card['note'] = 'Visual-only still: no physics or PID drive realized.'
    path.with_suffix('.json').unlink()
    if change == 'missing':
        path.unlink()
    else:
        monkeypatch.setattr(rap, '_git_parent', lambda *args: (card, sha256(data).hexdigest(), len(data)))
    options = {} if change == 'missing' else dict(parent_git=tmp_path, revision='c' * 40)
    key = row['published'].split(':')[-1]
    if change not in ('mass', 'collider', 'chain'):
        with pytest.raises(ValueError):
            rap.reuse_stills_from_parent(ref, row, store, routes=(route,), **options)
        assert not (store / key).exists()
        return
    rap.reuse_stills_from_parent(ref, row, store, routes=(route,), **options)
    image = rap.render_dir(store / key, route) / 'still.webp'
    meta = image.with_suffix('.json')
    receipt = json.loads(meta.read_bytes())
    assert receipt['versions'] == ({'ovrtx': 'recorded'} if change == 'collider' else 'not recorded on the published card')
    proof = ovrtx._check_still(image, meta, key)
    assert proof['proof'] == ('collider-and-mass-only' if change == 'collider' else 'mass-only')
    assert proof['ref'] == row['parent'] and proof['still_sha256'] == sha256(data).hexdigest()
    card = rap._record(dict(receipt, motion=None), route)
    assert card['reused_from'] == proof and 'reuse_sha256' not in card
    receipt['reused_from']['inputs_sha256'] = 'f' * 64
    meta.write_text(json.dumps(receipt))
    with pytest.raises(ValueError, match='Changed OVRTX'):
        ovrtx._check_still(image, meta, key)

    if change == 'chain':
        # The pinned card must not bypass validation of a full local receipt.
        successor = dict(parent=row['published'], published=row['successor'], render_key=key)
        target = ref.replace('@0.1.1', '@0.1.2')
        with pytest.raises(ValueError, match='Changed OVRTX'):
            rap.reuse_stills_from_parent(target, successor, store, routes=(route,), **options)
        meta.unlink()  # Only the projected card and the pinned still are available.
        rap.reuse_stills_from_parent(target, successor, store, routes=(route,), **options)
        next_key = row['successor'].split(':')[-1]
        still = rap.render_dir(store / next_key, route) / 'still.webp'
        parent = ovrtx._check_still(still, still.with_suffix('.json'), next_key)
        assert parent['ref'] == row['published'] and still.read_bytes() == data


def test_parent_still_copy_and_export_identity(tmp_path, monkeypatch):
    from hashlib import sha256

    ref, row, store = _still_pair(tmp_path, monkeypatch)
    rap.reuse_stills_from_parent(ref, row, store)
    key = row['published'].split(':')[-1]
    for route in rap.PARENT_STILL_ROUTES:
        image = rap.render_dir(store / key, route) / 'still.webp'
        assert image.read_bytes() == b'irrelevant bytes'
        record = json.loads(image.with_suffix('.json').read_bytes())
        assert record['content_hash'] == key and record['ref'] == ref
        assert record['reused_from'] == dict(ref=row['parent'], render_key=row['render_key'], ir_content_hash=DIGEST,
                                             still_sha256=sha256(image.read_bytes()).hexdigest())
        assert rap._ready_render(image, rap._committed, key, route, rap.render_epoch(route), 'object')
    assert not (store / key / rap.FRAME).exists()


@pytest.mark.parametrize('change', ['metadata', 'manifest', 'mesh', 'package_hash', 'ir', 'frame', 'epoch', 'hash'])
def test_parent_still_refusals(tmp_path, monkeypatch, change):
    ref, row, store = _still_pair(tmp_path, monkeypatch, change=change, different_ir=change == 'ir')
    if change == 'hash':
        row['still_sha256'] = {OVRTX: '0' * 64}
    if change == 'epoch':
        proof = rap.render_dir(store / row['render_key'], OVRTX) / 'still.json'
        proof.write_text(json.dumps({**json.loads(proof.read_bytes()), 'render_epoch': 0}))
    with pytest.raises(ValueError):
        rap.reuse_stills_from_parent(ref, row, store,
                                     routes=(rap.FRAME,) if change == 'frame' else rap.PARENT_STILL_ROUTES)
    assert not (store / row['published'].split(':')[-1]).exists()


@pytest.mark.parametrize('change', [None, 'epoch', 'hash', 'clip', 'revision'])
def test_pinned_parent_still(tmp_path, monkeypatch, change):
    from hashlib import sha256
    from types import SimpleNamespace
    import huggingface_hub

    ref, row, store = _still_pair(tmp_path, monkeypatch)
    image = tmp_path / 'remote.webp'
    image.write_bytes(b'pinned bytes')
    record = tmp_path / 'render.json'
    proof = rap._identity(row['render_key'], OVRTX, 'object')
    if change == 'epoch':
        proof['render_epoch'] += 1
    record.write_text(json.dumps(dict(proof, motion=change == 'clip')))
    revision = 'a' * 40
    folder = 'renders/objects/abo/example/0.1.0/ray-traced-pbr/'

    class Parent:
        def hf_hub_download(self, repo, path, **kw):
            assert kw == dict(repo_type='dataset', revision=revision) and repo == rap.RENDERS_REPO
            return {folder + 'render.json': record, folder + 'still.webp': image}[path]

        def get_paths_info(self, repo, paths, **kw):
            assert kw == dict(repo_type='dataset', revision=revision) and repo == rap.RENDERS_REPO
            assert paths == [folder + 'still.webp']
            digest = '0' * 64 if change == 'hash' else sha256(image.read_bytes()).hexdigest()
            return [SimpleNamespace(path=paths[0], lfs=SimpleNamespace(sha256=digest))]

    monkeypatch.setattr(huggingface_hub, 'HfApi', Parent)
    options = dict(parent_store=tmp_path / 'empty', routes=(OVRTX,),
                   revision='main' if change == 'revision' else revision)
    key = row['published'].split(':')[-1]
    if change:
        with pytest.raises(ValueError):
            rap.reuse_stills_from_parent(ref, row, store, **options)
        assert not (store / key).exists()
    else:
        rap.reuse_stills_from_parent(ref, row, store, **options)
        receipt = json.loads((rap.render_dir(store / key, OVRTX) / 'still.json').read_bytes())
        assert receipt['render_key'] == receipt['content_hash'] == key
        assert receipt['reused_from']['render_key'] == row['render_key']
        assert receipt['reused_from']['still_sha256'] == sha256(image.read_bytes()).hexdigest()


@pytest.mark.parametrize(('route', 'old', 'epoch'), [(OVRTX, 3, 6), (rap.OVPHYSX_STILL, 2, 3)])
def test_nested_visual_still_and_catalogue_proof(tmp_path, route, old, epoch):
    from PIL import Image

    key = next(k for k, r in rap.NESTED_VISUAL_CORRECTIONS.items() if r == route)
    assert rap.render_epoch(route, render_key=DIGEST) == old
    assert rap.render_epoch(route, render_key=key) == epoch
    assert not rap.NATIVE_VISUAL_CORRECTIONS.intersection(rap.NESTED_VISUAL_CORRECTIONS)
    for other in rap.RENDERERS.keys() - {route}:
        assert rap._identity(key, other) == {**rap._identity(DIGEST, other), 'render_key': key}

    pid, version = 'objects/demo/item', '0.1.0'
    package = rap.Package(f'{pid}@{version}', tmp_path, {'id': pid, 'version': version, 'kind': 'object'})
    sidecar = {'tier': 'public', 'digest': f'sha256:{key}', 'parts': {}}
    store = tmp_path / 'store'

    def card():
        return rap._card(package, sidecar, {(pid, version): (package, sidecar)}, store, {})

    # The legacy still and its paired motion cannot fill the new static epoch.
    for e in (old, epoch):
        folder = rap.render_dir(store / key, route, epoch=e)
        folder.mkdir(parents=True)
        for path in rap.outputs(folder, animated=True).values():
            path.write_bytes(b'legacy')
            path.with_suffix('.json').write_text('{}')
    assert not card()['media']
    still = folder / 'still.webp'
    image = Image.new('RGB', (2, 2))
    image.putpixel((0, 0), (255, 255, 255))
    image.save(still, lossless=True)
    proof = {'content_hash': key, 'renderer': route, 'render_epoch': epoch, 'isaac_nested_visuals': 'v1',
             'physics': rap.RENDERERS[route].physics, 'physics_realized': True, 'render_mode': 'loaded',
             'render_api': 'ovrtx', 'frames': 1, 'resolution': [2, 2], 'motion_version': 1}
    receipt = still.with_suffix('.json')
    for bad in ({'content_hash': DIGEST}, {'render_epoch': old}, {'isaac_nested_visuals': None},
                {'motion_version': 2}, {'frames': 2}, {'physics_realized': False}):
        receipt.write_text(json.dumps({**proof, **bad}))
        assert not card()['media']
        with pytest.raises(ValueError, match='conflicting receipt'):
            rap._needs_current_render(still, key, route, epoch)
    receipt.write_text(json.dumps(proof))
    assert not rap._needs_current_render(still, key, route, epoch)
    updated = card()
    entry = updated['media']['ray-traced-pbr']
    assert entry['motion'] is None
    record = rap._record(entry, route, 'object')
    for row in (entry, record):
        assert row['isaac_nested_visuals'] == 'v1' and row['render_epoch'] == epoch
    assert record['motion_version'] == 1 and record['motion'] is False
    assert rap._remote_identity(record, key, route, 'object', None).items() <= record.items()
    prior = {**record, 'render_epoch': old}
    del prior['isaac_nested_visuals']
    assert rap._epoch_bump(prior, entry, route, updated, key)
    assert not rap._epoch_bump(record, entry, route, updated, key)
    if route == OVRTX:
        assert rap._simulated_epoch(route, 'object', render_key=key) == 7
        motion = rap._record({**entry, 'motion_version': 2, 'motion': 'clip', 'render_epoch': 7}, route)
        assert 'isaac_nested_visuals' not in motion
        assert rap._remote_identity(motion, key, route, 'object', None).items() <= motion.items()


@pytest.mark.parametrize('full', [False, True])
@pytest.mark.parametrize('failure', [None, 'before', 'after', 'readback'])
def test_live_export_chains_media_commits_before_catalogue(tmp_path, monkeypatch, failure, full):
    hf = pytest.importorskip('huggingface_hub')
    import _asset_catalogue as catalogue
    from types import SimpleNamespace

    pid, version = 'textures/demo/tile', '0.1.0'
    package = rap.Package(f'local://{pid}@{version}', tmp_path, {'id': pid, 'version': version, 'kind': 'texture'})
    path = f'renders/{pid}/{version}/preview/still.webp'
    (tmp_path / 'still').write_bytes(b'still')
    commits, unread = [], set()
    initial = '0' * 40

    class Api:
        head = initial

        def __init__(self, *, token=None):
            self.token = token

        def get_paths_info(self, repo, paths, *, revision, repo_type):
            assert not full and self.token is False and repo_type == 'dataset'
            assert revision == str(len(commits)) * 40 and set(paths) == unread
            return [hf.RepoFile(path=p, oid=rap._blob_sha(b), size=len(b)) for p, b in commits[-1].items()]

        def repo_info(self, repo, **kwargs):
            return SimpleNamespace(sha='f' * 40 if failure == 'before' else self.head)

        def create_commit(self, repo, operations, *, parent_commit, **kwargs):
            assert self.head == parent_commit and not unread
            self.head = str(len(commits) + 1) * 40
            commits.append({op.path_in_repo: op.path_or_fileobj for op in operations})
            unread.update(commits[-1])
            return SimpleNamespace(oid=self.head)

        def hf_hub_download(self, repo, filename, *, revision, token, **kwargs):
            assert revision == self.head and token is False
            unread.remove(filename)
            target = tmp_path / filename
            target.parent.mkdir(exist_ok=True, parents=True)
            target.write_bytes(b'bad' if failure == 'readback' else commits[-1][filename])
            if failure == 'after' and not unread:
                self.head = 'f' * 40
            return target

    def frozen(api, *, inventory, **kwargs):
        inventory.append((pid, version, 'public', None, 'sha256:' + DIGEST))
        return {(pid, version): DIGEST}

    def card(package, sidecar, packages, store, files, stages):
        files[path] = tmp_path / 'still'
        return {**package.metadata, 'title': 'Tile', 'digest': DIGEST, 'render_key': DIGEST, 'published': True,
                'license_complete': True, 'snippet': {'local': None}, 'media': {'preview': {
                    'still': path, 'motion': None, 'render_key': DIGEST, 'note': ''}}}

    monkeypatch.setattr(hf, 'HfApi', Api)
    monkeypatch.setattr(rap, '_remote', lambda *a: (initial, {}))
    monkeypatch.setattr(rap, '_hub_published', frozen)
    monkeypatch.setattr(rap, 'discover', lambda: [package])
    monkeypatch.setattr(rap, '_card', card)
    monkeypatch.setattr(rap, '_readme', lambda *a: 'readme')
    options = dict(live=True, max_files_per_commit=2)
    if full:
        options['readback'] = 'full'
    assert rap.export_docs(None, dry_run=True, **options)['media_commit_files'] == [2, 2]
    assert not commits
    if failure:
        with pytest.raises(SystemExit, match='byte readback' if failure == 'readback' else 'unexpected HEAD'):
            rap.export_docs(None, **options)
        assert len(commits) == (0 if failure == 'before' else 1)
        return
    result = rap.export_docs(None, **options)
    media, readme, pages = commits
    assert set(media) == {path, path.replace('still.webp', 'render.json')}
    assert set(readme) == {'README.md', 'renders/README'}
    assert result['commit'] == '2' * 40 and result['catalogue_commit'] == '3' * 40
    assert not unread and sorted(pages) == result['catalogue_upload']
    assert json.loads(pages[catalogue.INDEX])['assets'][0]['still'].endswith(f"/{result['commit']}/{path}")


def test_media_commit_limit_keeps_class_atomic():
    assert rap._media_batches({}, 5000) == []
    for limit in (0, -1, True, 1):
        with pytest.raises(ValueError, match='max_files_per_commit'):
            rap._media_batches({'a/still.webp': b'', 'a/render.json': b''}, limit)


def test_listed_stills_require_both_exact_pins_and_provenance(tmp_path):
    from hashlib import sha256
    from types import SimpleNamespace

    pid, version = 'objects/ycb/demo', '0.1.0'
    tsv = tmp_path / 'rows.tsv'
    line = f'{pid}\t{version}\tsha256:{DIGEST}\t4\n'
    tsv.write_text('id\tversion\tdigest\tchanges\n' + line)
    with pytest.raises(ValueError, match='reason'):
        rap.RerenderList.read(tsv, ' ')
    pins = rap.RerenderList.read(tsv, 'new materials')
    assert pins.marker == {'reason': 'new materials', 'list_sha256': sha256(tsv.read_bytes()).hexdigest()}
    tsv.write_text(tsv.read_text() + line)
    with pytest.raises(ValueError, match='duplicate'):
        rap.RerenderList.read(tsv, 'new materials')
    untouched = {'id': 'objects/ycb/other', 'media': {'frame': {'still': 'original'}}}
    before = json.dumps(untouched)
    card = {'id': pid, 'version': version, 'kind': 'object', 'digest': DIGEST, 'render_key': DIGEST,
            'media': {'ray-traced-pbr': {'still': 'ovrtx pin'}, 'frame': {'still': 'frame pin'}}}
    records, remote = {}, {}
    source = SimpleNamespace(importer='usd', importer_version='36', source_path='/private')
    importer = rap._importer(SimpleNamespace(ir=SimpleNamespace(provenance=source)))
    assert importer == {'importer': 'usd', 'importer_version': '36'}
    for route, epoch in (('mujoco.gl', 9), ('mujoco.filament', 7)):
        klass = rap.class_key(rap.RENDERERS[route])
        folder = f'renders/{pid}/{version}/{klass}'
        remote[f'{folder}/still.webp'] = (None, 'different')
        records[folder] = {**rap._identity(DIGEST, route, 'object'), 'motion': False}
        card['media'][klass] = {'still': 'old pin'}
        still = rap.render_dir(tmp_path / DIGEST, route, 'object', epoch=epoch) / 'still.webp'
        still.parent.mkdir(parents=True)
        still.write_bytes(b'new still')
        proof = {'ref': f'local://{pid}@{version}', 'content_hash': DIGEST, 'renderer': route, 'render_epoch': epoch,
                 'motion_version': rap.MOTION_VERSION, 'frames': 1, 'rerender': pins.marker, **importer}
        still.with_suffix('.json').write_text(json.dumps(proof))

    def run(digest=DIGEST):
        return rap._listed_stills(pins, [card, untouched], {(pid, version): digest}, lambda *a: DIGEST,
                                  records.get, tmp_path, remote)

    with pytest.raises(SystemExit, match='invalid rerender pin'):
        run('b' * 64)
    still.with_suffix('.json').write_text(json.dumps({**proof, 'rerender': {}}))
    with pytest.raises(SystemExit, match='wrong rerender provenance'):
        run()
    assert card['media']['raster-no-pbr'] == {'still': 'old pin'}
    still.with_suffix('.json').write_text(json.dumps(proof))
    writes, replaced = run()
    assert set(replaced) == set(records) and len(writes) == 4
    assert json.dumps(untouched) == before
    assert card['media']['ray-traced-pbr'] == {'still': 'ovrtx pin'} and card['media']['frame'] == {'still': 'frame pin'}
    for folder, old in records.items():
        route = old['renderer']
        entry = card['media'][folder.split('/')[-1]]
        record = json.loads(writes[f'{folder}/render.json'])
        for item in (entry, record):
            assert item['render_epoch'] == rap.RERENDER_EPOCHS[route] > old['render_epoch']
            assert item['rerender'] == pins.marker and importer.items() <= item.items()
        assert rap._remote_identity(record, DIGEST, route, 'object', None).items() <= record.items()
        assert rap.render_epoch(route, 'object') == old['render_epoch']


@pytest.mark.parametrize('change', [None, 'unpaired', 'download', 'no_revision', 'unknown_commit', 'tree',
                                    'missing_record', 'wrong_key', 'digest', 'size', 'not_lfs', 'malformed'])
def test_parent_git_snapshot(tmp_path, monkeypatch, change):
    from hashlib import sha256
    import subprocess
    import huggingface_hub

    ref, row, store = _still_pair(tmp_path, monkeypatch)
    repo = tmp_path / 'renders'
    repo.mkdir()

    def git(*args):
        return subprocess.check_output(['git', '-C', str(repo), *args], text=True).strip()

    git('init', '-q')
    path = 'renders/objects/abo/example/0.1.0/ray-traced-pbr'
    folder = repo / path
    folder.mkdir(parents=True)
    card = dict(rap._identity(row['render_key'], OVRTX, 'object'), motion=False)
    if change == 'wrong_key':
        card['render_key'] = '0' * 64
    if change != 'missing_record':
        (folder / 'render.json').write_text(json.dumps(card))
    image = rap.render_dir(store / row['render_key'], OVRTX) / 'still.webp'
    payload = image.read_bytes()
    digest = '0' * 64 if change == 'digest' else sha256(payload).hexdigest()
    size = len(payload) + int(change == 'size')
    pointer = f'version https://git-lfs.github.com/spec/v1\noid sha256:{digest}\nsize {size}\n'
    if change == 'malformed':
        pointer += 'extra line\n'
    (folder / 'still.webp').write_bytes(payload if change == 'not_lfs' else pointer.encode())
    git('add', '.')
    git('-c', 'user.name=Test', '-c', 'user.email=test@example.com', 'commit', '-qm', 'parent')
    revision = {'no_revision': None, 'unknown_commit': 'a' * 40,
                'tree': git('rev-parse', 'HEAD^{tree}')}.get(change, git('rev-parse', 'HEAD'))
    if change == 'unpaired':
        image.with_suffix('.json').unlink()
    calls = []

    class Hub:
        def hf_hub_download(self, name, file, **kwargs):
            assert name == rap.RENDERS_REPO and file == path + '/still.webp'
            assert kwargs == dict(repo_type='dataset', revision=revision)
            calls.append(file)
            return image

    monkeypatch.setattr(huggingface_hub, 'HfApi', Hub)
    options = dict(parent_git=repo / '.git', revision=revision, routes=(OVRTX,))
    if change == 'download':
        options['parent_store'] = tmp_path / 'empty'
    key = row['published'].split(':')[-1]
    if change not in (None, 'unpaired', 'download'):
        with pytest.raises(ValueError):
            rap.reuse_stills_from_parent(ref, row, store, **options)
        assert not (store / key).exists()
    else:
        rap.reuse_stills_from_parent(ref, row, store, **options)
        still = rap.render_dir(store / key, OVRTX) / 'still.webp'
        assert still.read_bytes() == payload
        assert json.loads(still.with_suffix('.json').read_bytes())['reused_from']['still_sha256'] == digest
    assert calls == ([path + '/still.webp'] if change == 'download' else [])


def test_render_inventory_uses_pinned_unexpanded_tree():
    from types import SimpleNamespace

    head = 'e' * 40

    class Repo:
        def repo_info(self, repo, **kwargs):
            assert repo == rap.RENDERS_REPO and kwargs == {'repo_type': 'dataset'}
            return SimpleNamespace(sha=head)

        def list_repo_tree(self, repo, **kwargs):
            assert repo == rap.RENDERS_REPO
            assert kwargs == dict(repo_type='dataset', recursive=True, expand=False, revision=head)
            yield SimpleNamespace(path='renders')
            yield SimpleNamespace(path='renders/still.webp', blob_id='a' * 40, lfs={'sha256': DIGEST})
            yield SimpleNamespace(path='renders/render.json', blob_id='b' * 40, lfs=None)

    assert rap._remote(Repo(), rap.RENDERS_REPO) == (head, {
        'renders/still.webp': (DIGEST, 'a' * 40), 'renders/render.json': (None, 'b' * 40),
    })


@pytest.mark.parametrize('error', [None, 'missing', 'folder', 'duplicate', 'blob', 'sha256', 'size', 'lfs_size'])
def test_anonymous_commit_metadata(monkeypatch, error):
    from hashlib import sha1, sha256

    hf = pytest.importorskip('huggingface_hub')
    writes = {'record': b'abc', 'image': b'webp'}
    blob = sha1(b'blob 3\0abc').hexdigest()
    lfs = dict(oid=sha256(b'webp').hexdigest(), size=4, pointerSize=123)
    if error == 'sha256':
        lfs['oid'] = 'f' * 64
    if error == 'lfs_size':
        lfs['size'] += 1

    class Api:
        def __init__(self, *, token):
            assert token is False

        def get_paths_info(self, repo, paths, *, revision, repo_type):
            assert (repo, revision, repo_type) == (rap.RENDERS_REPO, 'b' * 40, 'dataset')
            assert set(paths) == writes.keys()
            yield hf.RepoFile(path='record', oid='a' * 40 if error == 'blob' else blob, size=3)
            if error == 'folder':
                yield hf.RepoFolder(path='image', oid='d' * 40)
            elif error != 'missing':
                yield hf.RepoFile(path='image', oid='d' * 40, size=5 if error == 'size' else 4, lfs=lfs)
            if error == 'duplicate':
                yield hf.RepoFile(path='record', oid=blob, size=3)

    monkeypatch.setattr(hf, 'HfApi', Api)
    if not error:
        rap._check_metadata(rap.RENDERS_REPO, 'b' * 40, writes)
    else:
        with pytest.raises(SystemExit, match='metadata'):
            rap._check_metadata(rap.RENDERS_REPO, 'b' * 40, writes)


def test_readback_chunks_and_samples_by_commit(tmp_path, monkeypatch, capsys):
    hf = pytest.importorskip('huggingface_hub')
    data = tmp_path / 'file'
    data.write_bytes(b'content')
    mandatory = {'renders/README', 'catalog/index.json', 'catalog/objects.json', 'updated'}
    paths = [f'new/{n}' for n in range(1000)] + sorted(mandatory)
    calls, downloads = [], []

    class Api:
        def __init__(self, *, token=False):
            assert token is False

        def get_paths_info(self, repo, paths, **kwargs):
            calls.append(len(paths))
            return [hf.RepoFile(path=p, oid=rap._blob_sha(b'content'), size=7) for p in reversed(paths)]

        def hf_hub_download(self, repo, path, **kwargs):
            assert kwargs == dict(token=False, revision='c' * 40, repo_type='dataset')
            downloads.append(path)
            return data

    monkeypatch.setattr(hf, 'HfApi', Api)

    def check(order, mode):
        calls.clear()
        downloads.clear()
        rap._readback(Api(), rap.RENDERS_REPO, 'c' * 40, dict.fromkeys(order, b'content'), {'updated': ()}, mode)
        return list(downloads)

    first = check(paths, 'metadata')
    assert calls == [999, 5]
    assert mandatory <= set(first) and len(set(first) - mandatory) == 64
    assert 'seed=' + 'c' * 40 in capsys.readouterr().err
    assert check(reversed(paths), 'metadata') == first
    assert check(paths, 'full') == paths and not calls


def test_picture_inputs_independent_of_usd_load_order(tmp_path):
    import subprocess

    if any(importlib.util.find_spec(name) is None for name in ('pxr', 'newton_usd_schemas', 'physx_usd_schemas')):
        pytest.skip('requires standalone USD with the Isaac Lab schema plugins')
    # PhysX defines sdfResolution as uniform. Flatten writes that qualifier
    # only if the schema was registered before the process opened its first stage.
    (tmp_path / 'manifest.json').write_text(json.dumps({'sources': {'*': 'model.usda'}}))
    (tmp_path / 'model.usda').write_text('''#usda 1.0
(
    defaultPrim = "Box"
    metersPerUnit = 1
    upAxis = "Z"
)
def Cube "Box" (prepend apiSchemas = ["PhysicsCollisionAPI", "PhysxSDFMeshCollisionAPI"]) {
    double size = 0.1
    bool physics:collisionEnabled = 0
    int physxSDFMeshCollision:sdfResolution = 256
}
''')
    code = '''
import sys
from pathlib import Path
from types import SimpleNamespace
import render_asset_previews as rap
from unienv_sim.assets import Asset

package = SimpleNamespace(path=Path(sys.argv[1]), metadata={'kind': 'object', 'id': 'objects/box'})
if sys.argv[2] == 'proof-first':
    rap._native_layers(package.path, 'model.usda')
asset = Asset.load(package.path / 'model.usda')
rap.hdri_path = lambda: None
rap._still_studio = lambda _: {'hdri': rap.HDRI}
rap._groups = lambda *args: []
_, inputs_sha256, _ = rap._static_inputs(package, asset, 'a' * 64, rap.render_realization.ROUTE)
print(inputs_sha256)
'''
    env = {k: v for k, v in os.environ.items() if k != 'PXR_PLUGINPATH_NAME'}

    def proof(order):
        return subprocess.check_output([sys.executable, '-c', code, tmp_path, order],
                                       cwd=scripts, env=env, text=True).splitlines()[-1]

    assert proof('proof-first') == proof('asset-first')


def test_picture_proof_keeps_native_shading(tmp_path):
    pytest.importorskip('pxr.Usd')

    def layer(mass, shader):
        (tmp_path / 'model.usda').write_text(f'''#usda 1.0
def Xform "root" (prepend apiSchemas = ["PhysicsMassAPI"]) {{
    float physics:mass = {mass}
    def Shader "material" {{
        token info:id = "{shader}"
    }}
}}
''')
        return rap._native_layers(tmp_path, 'model.usda')

    original = layer(1, 'UsdPreviewSurface')
    assert layer(2, 'UsdPreviewSurface') == original
    assert layer(1, 'Other') != original


def test_picture_proof_expands_nested_instances(tmp_path):
    Usd = pytest.importorskip('pxr.Usd')
    from pxr import UsdGeom, UsdPhysics

    def layer(*, material='blue', width=1., hidden=True, instance=True):
        # External references ensure the source mesh does not also appear as a
        # separate, uninstanced prim on the stage being compared.
        leaf = Usd.Stage.CreateInMemory()
        root = UsdGeom.Xform.Define(leaf, '/Leaf').GetPrim()
        leaf.SetDefaultPrim(root)
        root.SetCustomDataByKey('finish', material)
        mesh = UsdGeom.Mesh.Define(leaf, '/Leaf/Hull')
        UsdPhysics.CollisionAPI.Apply(mesh.GetPrim())
        mesh.CreatePointsAttr([(0, 0, 0), (width, 0, 0), (0, 1, 0)])
        if hidden:
            mesh.MakeInvisible()
        leaf.GetRootLayer().Export(str(tmp_path / 'leaf.usda'))
        for file, source, flag in [('middle', 'leaf', instance), ('asset', 'middle', True)]:
            stage = Usd.Stage.CreateInMemory()
            parent = UsdGeom.Xform.Define(stage, '/Root').GetPrim()
            stage.SetDefaultPrim(parent)
            child = stage.DefinePrim('/Root/Child')
            child.GetReferences().AddReference('./' + source + '.usda')
            child.SetInstanceable(flag)
            stage.GetRootLayer().Export(str(tmp_path / (file + '.usda')))
        return rap._native_layers(tmp_path, 'asset.usda')

    original = layer()
    assert rap._native_layers(tmp_path, 'asset.usda') == original
    assert original[1] == ['/Root/Child', '/Root/Child/Child']
    assert layer(instance=False) != original
    assert layer(material='red') != original
    assert layer(width=2.) == original
    assert layer(hidden=False) != layer(hidden=False, width=2.)


@pytest.mark.parametrize(('route', 'old', 'epoch'), [(OVRTX, 3, 8), (OVRTX, 6, 8), (rap.OVPHYSX_STILL, 2, 4)])
def test_glass_epoch_only_for_bound_transmissive_visuals(tmp_path, monkeypatch, route, old, epoch):
    from types import SimpleNamespace as NS
    from PIL import Image

    markers = {}
    if old == 6:  # The two laboratory bottles also need the nested-visual proof.
        monkeypatch.setitem(rap.NESTED_VISUAL_CORRECTIONS, DIGEST, route)
        markers['isaac_nested_visuals'] = 'v1'
    pid, version = 'objects/demo/glass', '0.1.0'
    package = rap.Package(f'{pid}@{version}', tmp_path, {'id': pid, 'version': version, 'kind': 'object'})
    sidecar = {'tier': 'public', 'digest': f'sha256:{DIGEST}', 'parts': {}}
    material = NS(transmission=0.)
    asset = NS(ir=NS(links=[NS(visuals=[NS(material=None), NS(material=material)])]))
    monkeypatch.setattr(rap, 'discover', lambda: [package])
    monkeypatch.setattr(rap, '_load', lambda _: (asset, None))
    monkeypatch.setattr(rap, 'content_hash', lambda _: DIGEST)
    store = tmp_path / 'store'

    def todo():
        return dict(rap.plan(route, store, still_only=True))[package.ref]

    def receipt(e, **extra):
        folder = rap.render_dir(store / DIGEST, route, epoch=e)
        folder.mkdir(parents=True)
        image = Image.new('RGB', (2, 2))
        image.putpixel((0, 0), (255, 255, 255))
        image.save(folder / 'still.webp', lossless=True)
        proof = dict(content_hash=DIGEST, renderer=route, render_epoch=e, frames=1, resolution=[2, 2],
                     physics=rap.RENDERERS[route].physics, physics_realized=True, render_mode='loaded',
                     render_api='ovrtx', motion_version=1, **markers, **extra)
        (folder / 'still.json').write_text(json.dumps(proof))
        return folder

    receipt(old)
    assert todo() == []
    material.transmission = .01
    assert todo() == ['still']
    folder = receipt(epoch, ovrtx_transmission='v1')
    assert todo() == []
    monkeypatch.setattr(rap, '_find', lambda _: package)
    monkeypatch.setattr(rap, '_motion_keys', lambda *_: (None, []))
    assert rap.render_one(package.ref, route, store, None, still_only=True)['skipped'] == ['still']
    monkeypatch.setattr(rap, '_parent_proof', lambda *_: (None, None, None, 'object', asset, None))
    with pytest.raises(ValueError, match='requires a fresh still'):
        rap.reuse_stills_from_parent(package.ref, {}, store, routes=(route,))
    card = rap._card(package, sidecar, {(pid, version): (package, sidecar)}, store, {})
    entry = card['media']['ray-traced-pbr']
    record = rap._record(entry, route, 'object')
    assert entry['render_epoch'] == epoch and markers.items() <= entry.items()
    assert markers.items() <= record.items()
    assert record['ovrtx_transmission'] == 'v1' and record['render_epoch'] == epoch
    assert record['motion'] is False and record['motion_version'] == 1
    assert rap._remote_identity(record, DIGEST, route, 'object', None).items() <= record.items()
    prior = rap._identity(DIGEST, route, 'object')
    assert prior['render_epoch'] == old and 'ovrtx_transmission' not in prior
    assert not rap._remote_identity(prior, DIGEST, route, 'object', entry).items() <= prior.items()
    assert rap._epoch_bump(prior, entry, route, card, DIGEST)
    assert rap._simulated_epoch(OVRTX, 'object', render_key=DIGEST) == (7 if old == 6 else 4)
    receipt_file = folder / 'still.json'
    proof = json.loads(receipt_file.read_bytes())
    if markers:
        receipt_file.write_text(json.dumps({**proof, 'isaac_nested_visuals': None}))
        assert todo() == ['still']
    del proof['ovrtx_transmission']
    receipt_file.write_text(json.dumps(proof))
    assert todo() == ['still']
    with pytest.raises(ValueError, match='conflicting receipt'):
        rap._needs_current_render(folder / 'still.webp', DIGEST, route, epoch)
