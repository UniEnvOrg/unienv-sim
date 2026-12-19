import json
from dataclasses import replace

import numpy as np
import pytest

from unienv_sim import (Asset, AssetIR, CameraSpec, ClothGrid, DeformableSpec, Intrinsics,
                        ObjectSlot, ObjectSpec, Pose, RobotSpec, SceneSpec, make_env, make_world)
from unienv_sim.assets import AssetOverrides, LinkOverride
from unienv_sim.assets.ir import Box, Joint, Link, VisualGeom
from unienv_sim.world._asset_plan import _assets, _sources
from unienv_sim.world.segmentation import SegmentationTable


def _asset():
    box = VisualGeom("shell", Box((.2, .2, .2)))
    return Asset(AssetIR("fixture", "body", (Link("body", visuals=(box, replace(box, name="detail"))),
                  Link("tip", visuals=(box,))), (Joint("hinge", "fixed", "body", "tip"),)))


def test_scene_codec_and_canonical_ids():
    asset = _asset()
    patch = AssetOverrides(links={"re:.*": LinkOverride(semantic="robot"), "tip": LinkOverride(semantic="finger")})
    scene = SceneSpec(.02, robots=[RobotSpec("arm", asset, semantic="override-me", overrides=patch)],
        objects=[ObjectSpec("cup", asset, semantic="cup")],
        slots=[ObjectSlot("target", [ObjectSpec("a", asset), ObjectSpec("b", asset, semantic="bowl")])],
        deformables=[DeformableSpec("cloth", "cloth", ClothGrid((.2, .3), (3, 4)), semantic="fabric")],
        cameras=[CameraSpec("camera", (30, 20), Intrinsics(20, 20, 15, 10),
                            outputs={"seg_entity": None, "seg_link": None, "seg_visual": None, "seg_class": None})])
    round_trip = SceneSpec.from_dict(json.loads(json.dumps(scene.to_dict())))
    assert round_trip.to_dict() == scene.to_dict()
    assert round_trip.robots[0].semantic == "override-me"
    assert round_trip.robots[0].overrides.links["tip"].semantic == "finger"
    assert round_trip.objects[0].semantic == "cup"
    assert round_trip.slots[0].choices[1].semantic == "bowl"
    assert round_trip.deformables[0].semantic == "fabric"
    visuals = _assets(_sources(scene), "reference", "render")
    table = SegmentationTable(round_trip, visuals)
    assert table.labels["entity"] == {0: "background", 1: "arm", 2: "cup", 3: "target", 4: "cloth"}
    assert table.labels["class"] == {0: "background", 1: "bowl", 2: "cup", 3: "fabric", 4: "finger", 5: "robot"}
    assert table.labels["link"][6] == "target.a/tip"
    assert table.labels["link"][7] == "target.b/body"
    assert table.labels["visual"][8] == "target.a/body/detail"
    assert table.labels["visual"][11] == "target.b/body/detail"
    assert "cloth/surface/surface" in table.labels["visual"].values()
    assert table.lookups["visual", "entity"][[8, 11]].tolist() == [3, 3]
    assert table.lookups["visual", "link"][[8, 11]].tolist() == [5, 7]
    assert table.lookups["visual", "class"][[0, 1, 3, 8, 11]].tolist() == [0, 5, 4, 0, 1]


def test_only_finest_needed_id_image_and_class_metadata(monkeypatch):
    from unienv_sim._reference.backend import ReferenceWorld
    from unienv_sim.nodes import CameraNode

    calls = []
    render = ReferenceWorld.render

    def track(self, requests, mask=None):
        calls.append(requests)
        return render(self, requests, mask)

    monkeypatch.setattr(ReferenceWorld, "render", track)
    scene = SceneSpec(.02, objects=[ObjectSpec("cup", _asset(), fixed=True, pose=Pose((0, 0, 2)), semantic="cup")],
                      cameras=[CameraSpec("camera", (30, 20), Intrinsics(20, 20, 15, 10),
                                          outputs={"seg_entity": None, "seg_link": None, "seg_class": None})])
    world = make_world(scene, physics="reference", num_envs=2)
    node = CameraNode(world, "images", "camera")
    env = make_env(world, [node])
    try:
        _, frames, _ = env.reset()
        assert calls[-1] == {"camera": {"seg_link": "points"}}
        assert frames["seg_class"].dtype == np.int32
        assert env.observation_space["seg_class"].metadata["labels"] == {0: "background", 1: "cup"}
        assert env.observation_space["seg_class"].metadata["segmentation_level"] == "class"
        before = len(world.render_pipeline._seg_lookups)
        world.render_pipeline.schedule("camera", ["seg_link"])
        world.render_pipeline.observation("camera", ["seg_link"])
        assert len(world.render_pipeline._seg_lookups) == before
    finally:
        env.close()


@pytest.mark.parametrize("output, error", [("seg", "unknown output"), ("seg_visual", "seg_levels")])
def test_reject_removed_and_unsupported_outputs(output, error):
    scene = SceneSpec(.02, cameras=[CameraSpec("camera", (30, 20), Intrinsics(20, 20, 15, 10),
                                              outputs={output: None})])
    with pytest.raises(ValueError, match=error):
        make_world(scene, physics="reference").freeze_scene()


def test_native_usd_visual_groups_are_link_local_and_ordered_by_name():
    from unienv_sim.world.segmentation import NativeUsdLabels

    asset = _asset()
    base, tip = asset.ir.links
    source = base.visuals[0]
    names = ('part__zinc', 'part__amber', 'part_other', 'parts__glass')
    base = replace(base, visuals=tuple(replace(source, name=n) for n in names))
    asset = Asset(replace(asset.ir, links=(base, tip)))
    scene = SceneSpec(.02, objects=[ObjectSpec('cup', asset)])
    groups = NativeUsdLabels(SegmentationTable(scene, _assets(_sources(scene), 'reference', 'render')))
    assert groups.resolve('cup', 'body', 'part', names) == 'part__amber'
    assert groups.merges == {2: (2, 1)}
    assert groups.resolve('cup', 'body', 'part', ('part_other', 'parts__glass')) is None
    assert groups.resolve('cup', 'body', 'part__amber', names) == 'part__amber'
    assert groups.merges == {2: (2, 1)}
