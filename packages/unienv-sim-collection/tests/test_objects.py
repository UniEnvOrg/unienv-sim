"""Local catalogue acceptance. Only source metadata and assets from the pinned checkout."""
from contextlib import closing
import json
import os
from pathlib import Path

import numpy as np
import pytest

from unienv_sim import Pose, SceneSpec, make_world
from unienv_sim.conformance.scenes import host, initialize
from unienv_sim.state import fields
from unienv_sim_collection.objects import ObjectEntry, ObjectSet, load_catalog
from unienv_sim_collection.objects._stage import stage_catalogue


@pytest.fixture(scope="module")
def staged(tmp_path_factory):
    legacy = os.getenv("UNIENV_SIM_LEGACY_GENESIS")
    if not legacy:
        pytest.skip("set UNIENV_SIM_LEGACY_GENESIS to the local e8d0530 checkout")
    dst = tmp_path_factory.mktemp("catalogue")
    for name, ids in (("ycb", ["cracker_box", "hammer", "power_drill"]),
                      ("gso", ["2_of_Jenga_Classic_Game"]), ("abo", ["B00X4SCCFG"])):
        stage_catalogue(Path(legacy), dst, name, ids)
    return dst


@pytest.fixture
def catalogue(staged, monkeypatch):
    monkeypatch.setenv("UNIENV_SIM_ASSETS_LOCAL", str(staged))
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    monkeypatch.chdir(staged)
    return staged


def test_catalogue_filters_and_round_trips(catalogue, monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("tag filtering must read metadata only")
    monkeypatch.setattr("unienv_sim_assets.store._hashed", unexpected)
    tools = ObjectSet.from_catalog("ycb", tags=("tool", "box_gripper_graspable"))
    assert [entry.id for entry in tools] == ["hammer", "power_drill"]
    assert [entry.id for entry in ObjectSet.from_catalog("ycb", tags="tool", limit=1)] == ["hammer"]
    assert len(ObjectSet.from_catalog("ycb", ids="cracker_box", tags="tool")) == 0
    assert not load_catalog("abo")
    nc = ObjectSet.from_catalog("abo", tier="nc")
    (abo,) = nc
    assert "shelf" in abo.tags and not abo.graspable
    assert nc.spec(0, "stand").asset == abo.ref
    assert [choice.asset for choice in tools.slot("tool").choices] == [entry.ref for entry in tools]
    with monkeypatch.context() as public_only:
        public_only.setenv("UNIENV_SIM_ASSETS_POLICY", "public-only")
        assert not ObjectSet.from_catalog("abo", tier="nc")
        assert not load_catalog("abo", tier=None)
    gso = load_catalog("gso")["2_of_jenga_classic_game"]
    assert gso.graspable and "consumer_goods" in gso.tags
    assert gso.mass == 1.2
    assert gso.radius == pytest.approx(.151951, abs=1e-6)
    assert gso.obb[1][2] < gso.obb[1][0]
    drill = tools[1]
    assert drill.language_annotations == ("tool", "drill", "power drill")
    s = np.sqrt(.5)
    np.testing.assert_allclose(drill.standing[0].quat, (s, s, 0., 0.), atol=1e-12)
    for entry in (*tools, gso):
        center, extents, _ = entry.obb
        np.testing.assert_allclose(center, (0, 0, extents[2] / 2), atol=1e-8)
    for entry in (*tools, gso, abo):
        assert entry.obb is not None and entry.radius > 0 and not entry.functional
        assert entry.radius == pytest.approx(np.linalg.norm(entry.obb[1][:2]) / 2)
        doc = json.loads(json.dumps(entry.to_metadata()))
        assert ObjectEntry.from_metadata(entry.id, entry.ref, doc) == entry


def test_room_catalogue_metadata_and_fixed_defaults(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("UNIENV_SIM_ASSETS_LOCAL", str(tmp_path))
    monkeypatch.setenv("UNIENV_SIM_ASSETS_POLICY", "public-only")
    for name, meta, frame in (
        ("chair", {"category": "floor_furniture", "material_class": "wood", "fixed": True},
         {"up": "+z", "front": "-y"}),
        ("planter", {"category": "tabletop_object", "material_class": "ceramic", "mass": .9},
         {"up": "+z", "front": "none"}),
        ("uncategorized", {}, {}),
    ):
        path = tmp_path / "objects" / "abo" / name
        path.mkdir(parents=True)
        (path / "manifest.json").write_text("{}")
        (path / "package.json").write_text(json.dumps({"id": f"objects/abo/{name}", "version": "0.1.0",
            "licenses": {"model.xml": "MIT", "model.obj": "CC-BY-4.0"}, "metadata": meta, "frame": frame}))
    objects = ObjectSet.from_catalog("abo")
    chair, planter, uncategorized = objects
    assert (chair.category, chair.material_class, chair.front, chair.up) == ("floor_furniture", "wood", "-y", "+z")
    assert chair.fixed and chair.mass is None and objects.spec(0, chair.id).fixed
    assert not objects.spec(0, chair.id, fixed=False).fixed
    assert not planter.fixed and planter.front == "none" and objects.spec(1, planter.id).mass == .9
    assert not uncategorized.fixed and uncategorized.front is None and uncategorized.up is None
    for entry in objects:
        assert ObjectEntry.from_metadata(entry.id, entry.ref, entry.to_metadata()) == entry


@pytest.mark.parametrize("metadata", [{"fixed": "true"}, {"category": "Wall art"}, {"up": "none"}, {"front": "+v"}])
def test_invalid_room_catalogue_metadata(metadata):
    with pytest.raises(ValueError):
        ObjectEntry.from_metadata("invalid", "local://objects/abo/invalid@0.1.0", metadata)


@pytest.mark.b7
def test_catalogue_slot_builds(catalogue, collection_backend, record_property):
    # Exercise the real YCB mesh packages, including the drill's upright pose.
    tools = ObjectSet.from_catalog("ycb", tags="tool")
    origin = Pose((0., 0., .5))
    mode = "reload" if collection_backend == "mjx" else None
    slot = tools.slot("tool", pose=origin, mode=mode)
    slot.p = [0., 1.]
    assert [choice.name for choice in slot.choices] == ["hammer", "power_drill"]
    world = make_world(SceneSpec(.02, slots=[slot]), physics=collection_backend, num_envs=2,
                       device=None if collection_backend == "mujoco" else "cuda:0")
    with closing(world):
        initialize(world, seed=1)
        actual = world.state()["tool"]
        np.testing.assert_array_equal(host(actual[fields.SLOT_CHOICE]), [1, 1])
        pose = host(actual[fields.ROOT_POSE])
        np.testing.assert_allclose(pose[:, :3], [origin.position] * 2, atol=1e-6)
        np.testing.assert_allclose(np.abs(pose[:, 3:] @ tools[1].standing[0].quat), 1., atol=1e-6)
        record_property("slot_choice", host(actual[fields.SLOT_CHOICE]).tolist())
        world.step()
        assert np.isfinite(host(world.state()["tool"][fields.ROOT_POSE])).all()


def test_catalogue_alias_lists_package_size_once(tmp_path, monkeypatch):
    monkeypatch.setenv('UNIENV_SIM_ASSETS_LOCAL', str(tmp_path))
    folder = tmp_path / 'objects' / 'test' / 'mini'
    folder.mkdir(parents=True)
    target = 'hf://UniEnvOrg/unienv-sim-assets/objects/test/original@0.1.0'
    alias = {'of': target + '#sha256:' + 'a' * 64, 'scale': .5, 'mass': .3}
    (folder / 'manifest.json').write_text(json.dumps({'version': 1, 'alias': alias}))
    (folder / 'package.toml').write_text(f'''id = "objects/test/mini"
kind = "object"
version = "0.1.0"
[alias]
of = "{target}"
scale = 0.5
mass = 0.3
[licenses]
"**" = "MIT"
[metadata]
radius = 0.02
scale = 1.0
''')
    entry = load_catalog('test')['mini']
    assert entry.scale == 1. and entry.radius == .02 and entry.mass == .3


def test_object_noun_aliases_parts_and_provenance():
    base = {"language_annotations": ["microwave", "white countertop microwave"]}
    provenance = {"source": "visual-review", "reviewed": "2026-12-13", "basis": "render and model link names"}
    doc = {**base, "noun": "microwave", "noun_aliases": ["microwave oven"], "part_nouns": {"door": "door"},
           "language_provenance": provenance}
    entry = ObjectEntry.from_metadata("microwave_1", "local://x@0.1.0", doc)
    assert entry.noun == "microwave" and entry.noun_aliases == ("microwave oven",)
    assert entry.part_nouns == {"door": "door"} and entry.language_provenance == provenance
    assert ObjectEntry.from_metadata(entry.id, entry.ref, json.loads(json.dumps(entry.to_metadata()))) == entry
    legacy = ObjectEntry.from_metadata("old", "local://y@0.1.0", base)
    assert legacy.noun is None and "noun" not in legacy.to_metadata()
    for bad in ({"noun": "Microwave", "language_provenance": provenance},
                {"noun": "microwave"},
                {"noun_aliases": ["oven"]},
                {"noun": "microwave", "noun_aliases": ["microwave"], "language_provenance": provenance},
                {"noun": "microwave", "language_provenance": {"source": "guess"}},
                {"noun": "microwave", "part_nouns": {"door": ""}, "language_provenance": provenance}):
        with pytest.raises(ValueError):
            ObjectEntry.from_metadata("bad", "local://z@0.1.0", {**base, **bad})
