from dataclasses import replace
import json
from itertools import combinations
from pathlib import Path
import os
import shutil

import numpy as np
import pytest

from unienv_sim import Asset, ObjectSpec, Pose, SceneSpec
from unienv_sim.assets import AssetError, Frame, Joint, Link
from unienv_sim.assets.composition import Composition, Mount, PartInterface, check_realization, eligible_pairs, graft
from unienv_sim.assets.importers.primitives import compose_pose
from unienv_sim.state.kinematics import link_pose_map


def _part(root, model, role, frames, xml, *, ref=None):
    root.mkdir()
    (root / "model.xml").write_text(f'<mujoco model="{model}">{xml}</mujoco>')
    manifest = {"sources": {"*": "model.xml"}, "interface": {"role": role, "frames": frames}}
    if ref:
        manifest["package"] = {"ref": ref, "example": {"unchanged": True}}
    (root / "manifest.json").write_text(json.dumps(manifest))
    return Asset.load(root)


def _frame(link, position=(0, 0, 0), quat=(1, 0, 0, 0)):
    return {"link": link, "pose": [*position, *quat]}


def _recipe(tmp_path, *, refs=False):
    pytest.importorskip("mujoco")
    arm = _part(tmp_path / "arm", "arm", "arm", {"flange": _frame("wrist", (0, 0, 1))}, '''
      <worldbody><body name="wrist"><joint name="raise" type="slide" axis="0 0 1"/>
        <geom name="wrist_shape" type="box" size=".1 .1 .1" contype="0" conaffinity="2" mass="1"/>
      </body></worldbody><keyframe><key name="home" qpos=".2"/><key name="reach" qpos=".3"/></keyframe>''',
                ref="test-comp:arm@1.0.0" if refs else None)
    hand = _part(tmp_path / "eef", "eef", "eef", {"mount": _frame("hand", (0, 0, .1)), "tcp": _frame("hand", (0, 0, .4))}, '''
      <worldbody><body name="hand"><geom name="palm" type="sphere" size=".1" contype="1" conaffinity="1"/>
        <body name="finger"><joint name="jaw" type="slide" axis="1 0 0"/><geom name="pad" type="box"
              size=".02 .05 .1" contype="2" conaffinity="0" mass="1"/></body>
        <body name="follower"><joint name="slave" type="slide" axis="-1 0 0"/><geom name="other_pad" type="box"
              size=".02 .05 .1" contype="2" conaffinity="0" mass="1"/></body>
      </body></worldbody><equality><joint joint1="slave" joint2="jaw" polycoef="0 1 0 0 0"/></equality>
      <keyframe><key name="home" qpos=".04 .04"/><key name="close" qpos="0 0"/></keyframe>''',
                 ref="test-comp:eef@1.0.0" if refs else None)
    return Composition("arm", {"arm": arm, "eef": hand}, (Mount("eef", "arm", "flange", prefix="g_"),))


def test_graft_orders_links_matches_fk_and_merges_keys(tmp_path):
    c = _recipe(tmp_path)
    ir, names = graft(c, {key: part.ir for key, part in c.parts.items()})
    assert names["g_follower"] == ("eef", "follower")
    assert names["raise"] == ("arm", "raise")
    assert [j.name for j in ir.movable_joints] == ["raise", "g_jaw", "g_slave"]
    assert ir.couplings[0].follower == "g_slave" and ir.couplings[0].leader == "g_jaw"
    assert ir.keyframes == {"home": {"raise": .2, "g_jaw": .04, "g_slave": .04},
                            "reach": {"raise": .3, "g_jaw": .04, "g_slave": .04},
                            "close": {"raise": .2, "g_jaw": 0., "g_slave": 0.}}
    assert [j.default_position for j in ir.movable_joints] == [.2, .04, .04]
    np.testing.assert_allclose(link_pose_map(ir)["g_hand"].position, [0., 0., 1.1], atol=1e-12)
    assert ("g_finger", "wrist") in eligible_pairs(ir)
    assert ("g_finger", "g_follower") not in eligible_pairs(ir)
    changed = replace(ir, frames=(), couplings=(), default_keyframe="close", keyframes={"home": {"raise": 0.}})
    problems = "\n".join(check_realization(ir, changed, names).problems)
    assert "semantic frame 'g_tcp'" in problems and "joint coupling 'g_slave'" in problems
    assert "default keyframe" in problems and "keyframe 'home'" in problems
    assert check_realization(ir, ir, names).ok
    asset = Asset.compose(c, name="robot")
    file = asset.export("mjcf", tmp_path / "export", role="physics").path
    actual = Asset.load(file).ir
    assert actual.keyframes == ir.keyframes
    assert check_realization(ir, actual, names).ok
    # A different insertion order is the same IR and must assign the same key IDs.
    reversed_keys = replace(asset.ir, keyframes=dict(reversed(tuple(ir.keyframes.items()))))
    assert reversed_keys.content_hash() == asset.ir.content_hash()
    assert Asset(reversed_keys).export("mjcf", tmp_path / "same-keys", role="physics").path.read_bytes() == file.read_bytes()


@pytest.mark.parametrize("case, message", [("unmounted", "unmounted"), ("cycle", "cycle"),
                                            ("missing", "no attachment frame"), ("role", "cannot attach"),
                                            ("duplicate", "duplicates")])
def test_invalid_composition_roles_and_mounts(tmp_path, case, message):
    c = _recipe(tmp_path)
    if case == "unmounted":
        c = replace(c, mounts=())
    elif case == "cycle":
        mount = replace(c.mounts[0], parent="eef")
        c = replace(c, mounts=(mount,))
    elif case == "missing":
        c = replace(c, mounts=(replace(c.mounts[0], at="missing"),))
    elif case == "role":
        base = _part(tmp_path / "base", "base", "base", {"mount": _frame("world")}, "<worldbody/>")
        c = Composition("base", {"base": base, "eef": c.parts["eef"]}, (Mount("eef", "base", "mount", prefix="g_"),))
    else:
        c = replace(c, mounts=(replace(c.mounts[0], prefix=""),))
    with pytest.raises(AssetError, match=message):
        Asset.compose(c, name="broken")


def test_nested_mounts_preserve_pose_and_defaults(tmp_path):
    recipe = _recipe(tmp_path)
    adapter = _part(tmp_path / "adapter", "adapter", "mount",
                    {"parent": _frame("adapter", (0, 0, .1)), "child": _frame("adapter", (0, 0, .2))},
                    '<worldbody><body name="adapter"><geom type="box" size=".01 .01 .01"/>'
                    '</body></worldbody>')
    eef = recipe.parts["eef"]
    outer_mount = Mount("adapter", "arm", "flange", prefix="a_")
    inner_mount = Mount("eef", "adapter", "child", prefix="g_",
                        keyframes={"home": {"jaw": .03, "slave": .03}, "close": {"jaw": 0, "slave": 0}})
    c = replace(recipe, parts={**recipe.parts, "adapter": adapter}, mounts=(inner_mount, outer_mount),
                keyframes={"home": {"raise": .25}})
    ir = Asset.compose(c, name="nested").ir
    assert ir.keyframes["home"] == {"raise": .25, "g_jaw": .03, "g_slave": .03}
    assert ir.keyframes["reach"] == {"raise": .3, "g_jaw": .03, "g_slave": .03}
    np.testing.assert_allclose(link_pose_map(ir)["g_hand"].position, [0., 0., 1.25], atol=1e-12)
    assert Asset.compose(replace(c, mounts=(outer_mount, inner_mount)), name="nested").ir.content_hash() == ir.content_hash()
    # The re-exported interface just needs a fixed path from its root.
    subassembly = Asset.compose(Composition(
        "adapter", {"adapter": adapter, "eef": eef}, (inner_mount,),
        interface=PartInterface("mount", {"parent": Frame("parent", "adapter", Pose((0, 0, .1))),
                                          "child": Frame("child", "adapter", Pose((0, 0, .2)))})), name="bracket")
    nested = Asset.compose(replace(recipe, parts={"arm": recipe.parts["arm"], "adapter": subassembly},
                                   mounts=(outer_mount,)), name="nested")
    np.testing.assert_allclose(link_pose_map(nested.ir)["a_g_hand"].position, [0., 0., 1.2], atol=1e-12)


def test_grafted_collision_namespace_matches_mjspec_attach(tmp_path):
    mj = pytest.importorskip("mujoco")
    recipe = _recipe(tmp_path)
    combined = Asset.compose(recipe, name="graft")
    native = mj.MjSpec()
    def source(part):
        spec = mj.MjSpec.from_file(str(tmp_path / part / "model.xml"))
        for key in tuple(spec.keys):
            spec.delete(key)
        return spec

    native.attach(source("arm"), prefix="r_", frame=native.worldbody.add_frame())
    native.attach(source("eef"), prefix="g_", frame=native.body("r_wrist").add_frame(pos=(0, 0, .9)))
    # Native attaches the second model's world to the frame rather than
    # allocating a new geom-mask namespace for it.
    native.option.disableflags |= int(mj.mjtDisableBit.mjDSBL_FILTERPARENT)
    native.compile()
    file = tmp_path / "attached.xml"
    file.write_text(native.to_xml())
    expected = frozenset({("g_finger", "wrist"), ("g_follower", "wrist")})
    native_pairs = {tuple(sorted((a.removeprefix("r_"), b.removeprefix("r_"))))
                    for a, b in eligible_pairs(Asset.load(file).ir)}
    assert native_pairs == expected
    assert eligible_pairs(combined.ir) == expected
    # The direct graft mount is wrist → empty g_world.  The native weld
    # extends the exclusion to its fixed g_hand child.
    assert ("g_hand", "wrist") in combined.ir.collision_filter.exclude_pairs

    # Two colliders can belong to the same mounted part and still have a
    # common cross-part weld ID. Include empty links when finding that island.
    irs = {name: part.ir for name, part in recipe.parts.items()}
    hand = irs["eef"]
    palm = next(link for link in hand.links if link.name == "hand")
    irs["eef"] = replace(hand, links=(*hand.links, Link("spacer"), replace(palm, name="end")),
                         joints=(*hand.joints, Joint("spacer", "fixed", "hand", "spacer"),
                                 Joint("end", "fixed", "spacer", "end")))
    island, _ = graft(recipe, irs)
    assert ("g_end", "g_hand") in island.collision_filter.exclude_pairs
    assert ("g_end", "g_hand") not in eligible_pairs(island)


def test_legacy_fr3_franka_hand_golden():
    # The legacy model and mesh files are not redistributed in these tests.
    directory = os.environ.get("UNIENV_SIM_LEGACY_GENESIS_ROBOTS")
    if not directory:
        pytest.skip("set UNIENV_SIM_LEGACY_GENESIS_ROBOTS to the e8d0530 checkout's collection assets/robots")
    mj = pytest.importorskip("mujoco")
    from unienv_sim_mujoco.model import _materialize_parent_excludes

    root = Path(directory)
    arm = Asset.load(root / "franka_fr3_arm/fr3_arm.xml")
    hand = Asset.load(root / "eef/hand.xml")
    arm._interface = PartInterface("arm", {"flange": Frame(
        "flange", "fr3_link7", Pose((0, 0, .107), (.9238795325112867, 0, 0, -.3826834323650898)))})
    hand._interface = PartInterface("eef", {"mount": Frame("mount", "hand"),
                                           "tcp": Frame("tcp", "hand", Pose((0, 0, .1114)))})
    recipe = Composition("arm", {"arm": arm, "hand": hand}, (Mount("hand", "arm", "flange", prefix="g_"),))
    ir = Asset.compose(recipe, name="fr3_hand").ir
    assert len(ir.links) == len(arm.ir.links) + len(hand.ir.links)
    assert len(ir.joints) == len(arm.ir.joints) + len(hand.ir.joints) + 1
    assert len(ir.actuators) == len(arm.ir.actuators) + len(hand.ir.actuators)
    assert [(x.follower, x.leader, x.offset, x.multiplier) for x in ir.couplings] == [
        ("g_finger_joint1", "g_finger_joint2", 0., 1.)]
    assert ir.keyframes["home"]["g_finger_joint1"] == .04
    assert ("fr3_link7", "g_hand") in ir.collision_filter.exclude_pairs
    native = mj.MjSpec()
    native.option.disableflags |= int(mj.mjtDisableBit.mjDSBL_FILTERPARENT)
    arm_spec = mj.MjSpec.from_file(str(root / "franka_fr3_arm/fr3_arm.xml"))
    hand_spec = mj.MjSpec.from_file(str(root / "eef/hand.xml"))
    for part in (arm_spec, hand_spec):
        _materialize_parent_excludes(part)
        for key in tuple(part.keys):
            part.delete(key)  # Compare collision topology, not native key merging (C9).
    native.attach(arm_spec, prefix="r_", frame=native.worldbody.add_frame())
    flange = arm.interface.frames["flange"].origin
    wrapper = native.body("r_fr3_link7").add_body(name="g_world", pos=flange.position, quat=flange.quat)
    native.attach(hand_spec, prefix="g_", frame=wrapper.add_frame())
    model = native.compile()
    excluded = {frozenset((x.bodyname1, x.bodyname2)) for x in native.excludes}
    masks = {}
    for gid in range(model.ngeom):
        t, a = int(model.geom_contype[gid]), int(model.geom_conaffinity[gid])
        if t or a:
            masks.setdefault(int(model.geom_bodyid[gid]), []).append((t, a))
    pairs = set()
    for first, second in combinations(masks, 2):
        if model.body_weldid[first] == model.body_weldid[second]:
            continue
        a, b = model.body(first).name, model.body(second).name
        if frozenset((a, b)) in excluded:
            continue
        if any((ta & ab) or (tb & aa) for ta, aa in masks[first] for tb, ab in masks[second]):
            pairs.add(tuple(sorted((a.removeprefix("r_"), b.removeprefix("r_")))))
    assert eligible_pairs(ir) == pairs and len(pairs) == 45
    tcp = next(frame for frame in ir.frames if frame.name == "g_tcp")
    pose = compose_pose(link_pose_map(ir)[tcp.link], tcp.origin)
    # Legacy franka_fr3_hand/fr3_hand.xml, home key, composed with the TCP offset.
    np.testing.assert_allclose(pose.position, (.5544994780317353, 0., .5131024294875896), rtol=0, atol=1e-6)
    np.testing.assert_allclose(pose.quat, (0., .707141498682236, .7070720619862167, 0.), rtol=0, atol=1e-6)


def test_recipe_manifest_and_scene_round_trip_preserve_exact_refs(tmp_path, monkeypatch):
    c = _recipe(tmp_path, refs=True)
    import importlib.metadata as metadata

    # Move the resolver cache and ensure the exact recipe still resolves both
    # the part topology and the bytes of its resources.
    hand = tmp_path / "eef"
    model = hand / "model.xml"
    model.write_text(model.read_text().replace(
        "<worldbody>", '<asset><mesh name="mesh" file="mesh.obj"/></asset><worldbody>').replace(
        'type="sphere" size=".1"', 'type="mesh" mesh="mesh"'))
    mesh = hand / "mesh.obj"
    mesh.write_text("v 0 0 0\nv 0 .1 0\nv 0 0 .1\nv .1 0 0\nf 1 3 2\nf 1 2 4\nf 1 4 3\nf 2 3 4\n")
    c = replace(c, parts={**c.parts, "eef": Asset.load(hand)})
    cache = tmp_path / "other-cache"
    for part in ("arm", "eef"):
        shutil.copytree(tmp_path / part, cache / part)

    def resolve(uri, package):
        assert package["ref"] == uri and package["example"]["unchanged"]
        part = uri.split(":")[1].split("@")[0]
        return tmp_path / "recipe" if part == "assembled" else cache / part

    class TestResolver:
        name = "test-comp"

        def load(self):
            return resolve

    original = metadata.entry_points
    monkeypatch.setattr(metadata, "entry_points", lambda *, group: [TestResolver()] if group == "unienv_sim.asset_resolvers"
                        else original(group=group))
    asset = Asset.compose(c, name="assembled")
    scene = SceneSpec(.02, objects=[ObjectSpec("robot", asset)])
    doc = json.loads(json.dumps(scene.to_dict()))
    scene2 = SceneSpec.from_dict(doc)
    restored = scene2.objects[0].asset
    assert restored.ir.content_hash() == asset.ir.content_hash()
    parts = restored.to_dict()["composition"]["parts"]
    assert parts["arm"]["ref"] == "test-comp:arm@1.0.0"
    assert parts["eef"]["ref"] == "test-comp:eef@1.0.0"
    assert all("sources" not in part for part in parts.values())
    original_hash = asset.ir.content_hash()
    original_mesh = mesh.read_text()
    mesh.unlink()
    exported = restored.export("ir-json", tmp_path / "bundle").path
    assert Asset.load(exported).ir.content_hash() == restored.ir.content_hash()
    assert any(p.read_text() == original_mesh for p in exported.parent.rglob("*.obj"))
    root = tmp_path / "recipe"
    root.mkdir()
    recipe = root / "composition.json"
    recipe.write_text(json.dumps(restored.to_dict()))
    bundled = shutil.copytree(exported.parent, root / "composed") / exported.name
    package = {"ref": "test-comp:assembled@1.0.0", "tier": "nc", "example": {"unchanged": True}}
    sources = {"reference:physics": bundled.relative_to(root).as_posix()}
    manifest = {"composition": "composition.json", "package": package, "sources": sources}
    (root / "manifest.json").write_text(json.dumps(manifest))
    loaded = Asset.load(root)
    assert set(loaded.manifest.files()) == {recipe, bundled}
    assert loaded.ir.content_hash() == original_hash
    packed = loaded.to_dict()
    assert packed["ref"] == package["ref"] and packed["package"] == package
    assert packed["composition"]["sources"] == sources
    assert str(tmp_path) not in json.dumps(packed)
    replayed = Asset.from_dict(json.loads(json.dumps(packed)))
    assert replayed.manifest.package == package and replayed.ir.content_hash() == original_hash
    author = json.loads(recipe.read_text())
    author["composition"]["mounts"][0]["pose"]["position"][0] += 2
    recipe.write_text(json.dumps(author))
    with pytest.raises(AssetError, match="recorded recipe or provenance"):
        Asset.from_dict(packed)
    author["composition"]["mounts"][0]["pose"]["position"][0] -= 2
    recipe.write_text(json.dumps(author))
    manifest["package"]["tier"] = "public"
    (root / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(AssetError, match="recorded recipe or provenance"):
        Asset.from_dict(packed)
