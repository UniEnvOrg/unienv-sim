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
