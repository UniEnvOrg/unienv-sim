from dataclasses import replace
import json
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
    # Neither the strict comparison nor a name-bound one may collapse extra
    # native link/fixed-joint rows into a name-keyed dictionary.
    for field, duplicate in (("links", actual.links[-1]),
                             ("joints", next(j for j in actual.joints if j.type == "fixed"))):
        corrupt = replace(actual, **{field: (*getattr(actual, field), duplicate)})
        for state_by_name in (False, True):
            report = check_realization(ir, corrupt, names, state_by_name=state_by_name)
            assert not report.ok and any(duplicate.name in problem for problem in report.problems)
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


@pytest.mark.parametrize("backend", ["mujoco", "mjwarp", "mjx"])
def test_legacy_fr3_franka_hand_golden(backend, monkeypatch):
    # The legacy model and mesh files are not redistributed in these tests.
    directory = os.environ.get("UNIENV_SIM_LEGACY_GENESIS_ROBOTS")
    if not directory:
        pytest.skip("set UNIENV_SIM_LEGACY_GENESIS_ROBOTS to the e8d0530 checkout's collection assets/robots")
    pytest.importorskip("mujoco")
    from unienv_sim import RobotSpec, make_world
    from unienv_sim.conformance.scenes import initialize
    from unienv_sim_mujoco import model as assembly

    if backend != "mujoco" and not os.getenv("UNIENV_SIM_REQUIRE_GPU"):
        pytest.skip("set UNIENV_SIM_REQUIRE_GPU=1 for GPU composition acceptance")
    root = Path(directory)
    arm = Asset.load(root / "franka_fr3_arm/fr3_arm.xml")
    hand = Asset.load(root / "eef/hand.xml")
    arm._interface = PartInterface("arm", {"flange": Frame(
        "flange", "fr3_link7", Pose((0, 0, .107), (.9238795325112867, 0, 0, -.3826834323650898)))})
    hand._interface = PartInterface("eef", {"mount": Frame("mount", "hand"),
                                           "tcp": Frame("tcp", "hand", Pose((0, 0, .1114)))})
    recipe = Composition("arm", {"arm": arm, "hand": hand}, (Mount("hand", "arm", "flange", prefix="g_"),))
    asset = Asset.compose(recipe, name="fr3_hand")
    ir = asset.ir
    assert len(ir.links) == len(arm.ir.links) + len(hand.ir.links)
    assert len(ir.joints) == len(arm.ir.joints) + len(hand.ir.joints) + 1
    assert len(ir.actuators) == len(arm.ir.actuators) + len(hand.ir.actuators)
    assert [(x.follower, x.leader, x.offset, x.multiplier) for x in ir.couplings] == [
        ("g_finger_joint1", "g_finger_joint2", 0., 1.)]
    assert ir.keyframes["home"]["g_finger_joint1"] == .04
    assert ("fr3_link7", "g_hand") in ir.collision_filter.exclude_pairs
    observed = []
    read = assembly.read_spec

    def read_back(spec):
        actual = read(spec)
        observed.append(eligible_pairs(actual))
        assert actual.keyframes == ir.keyframes
        return actual

    monkeypatch.setattr(assembly, "read_spec", read_back)
    world = make_world(SceneSpec(.02, robots=[RobotSpec("robot", asset, fixed_base=True)]), physics=backend,
                       device=None if backend == "mujoco" else "cuda:0")
    try:
        initialize(world)
        assert world.physics_assets["robot"].composition.realization == "verbatim"
        assert observed == [eligible_pairs(ir)] and len(observed[0]) == 45
        world.step()
    finally:
        world.close()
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

def test_mujoco_composite_generated_and_checked(tmp_path, monkeypatch):
    pytest.importorskip("unienv_sim_mujoco")
    from unienv_sim import RobotSpec, make_world
    from unienv_sim.assets.composition import CompositionMismatch
    from unienv_sim.conformance.scenes import initialize
    from unienv_sim.scene.alternatives import SelectionError
    from unienv_sim_mujoco import model

    recipe = _recipe(tmp_path)
    directory = tmp_path / "mixed-arm"
    directory.mkdir()
    (directory / "arm.urdf").write_text('''<robot name="arm"><link name="root"/>
      <link name="wrist"><inertial><mass value="1"/><inertia ixx=".1" ixy="0" ixz="0" iyy=".1" iyz="0" izz=".1"/></inertial>
        <collision name="wrist_shape"><geometry><box size=".2 .2 .2"/></geometry></collision></link>
      <joint name="raise" type="prismatic"><parent link="root"/><child link="wrist"/>
        <axis xyz="0 0 1"/><limit lower="-1" upper="1" effort="1" velocity="1"/></joint></robot>''')
    (directory / "manifest.json").write_text(json.dumps({"sources": {"*": "arm.urdf"}, "interface":
        {"role": "arm", "frames": {"flange": _frame("wrist", (0, 0, 1))}}}))
    mixed = replace(recipe, parts={**recipe.parts, "arm": Asset.load(directory)})

    def world_for(c):
        asset = Asset.compose(c, name="composed")
        return make_world(SceneSpec(.02, robots=[RobotSpec("robot", asset, fixed_base=True)]), physics="mujoco")

    world = world_for(mixed)
    try:
        initialize(world)
        assert world.physics_assets["robot"].composition.realization == "generated"
        world.write_state({"robot": {"joint_vel": [[2., 0., 0.]]}})
        world.step()
        assert abs(world.state()["robot"]["joint_vel"][0, 0]) <= 1.
        assert any(row["rule_id"] == "physics.mujoco.speed.device_substep_clamp" and
                   row["subject_id"] == "entity/robot/joint/raise" for row in world.build_report()["fallbacks"])
    finally:
        world.close()

    # The mixed-format graft still builds without a physical speed cap.
    urdf = directory / "arm.urdf"
    urdf.write_text(urdf.read_text().replace(' velocity="1"', ''))
    mixed = replace(mixed, parts={**mixed.parts, "arm": Asset.load(directory)})
    world = world_for(mixed)
    try:
        initialize(world)
        handle = world.physics_assets["robot"]
        assert handle.composition.realization == "generated" and not handle.native
        np.testing.assert_allclose(world.state()["robot"]["joint_pos"][0], [0., .04, .04], atol=1e-6)
    finally:
        world.close()

    # A linear passive spring survives a generated graft and still adds no
    # command channels. A nonlinear spring needs a verbatim native path.
    source = tmp_path / "eef" / "model.xml"
    original = source.read_text()

    def with_spring(stiffness):
        source.write_text(original.replace('name="jaw" type="slide"',
                                           f'name="jaw" type="slide" stiffness="{stiffness}" springref=".125"'))
        return replace(mixed, parts={**mixed.parts, "eef": Asset.load(source.parent)})

    linear = with_spring("10")
    world = world_for(linear)
    try:
        initialize(world)
        handle = world.physics_assets["robot"]
        assert handle.composition.realization == "generated"
        assert handle.consistency.ok
        jaw = next(j for j in handle.ir.joints if j.name == "g_jaw")
        assert (jaw.stiffness, jaw.springref) == (10., .125)
        assert all(a.joint != jaw.name for a in handle.ir.actuators)
    finally:
        world.close()

    inexact = with_spring("10 20")
    exported = inexact.parts["eef"].export("mjcf", tmp_path / "lossy-direct-export", role="physics")
    spring_loss, = (entry for entry in exported.loss.entries if entry.feature == "joint_spring")
    assert spring_loss.category == "refused"
    world = world_for(inexact)
    try:
        with pytest.raises(SelectionError) as caught:
            initialize(world)
        assert caught.value.items[0].rule_id == "asset.composition.inexact_graft"
    finally:
        world.close()

    # A supplied composed MJCF wins over otherwise-verbatim parts.
    supplied = Asset.compose(recipe, name="supplied").export("mjcf", tmp_path / "supplied", role="physics").path
    world = world_for(replace(recipe, sources={"mujoco:physics": supplied}))
    try:
        initialize(world)
        handle = world.physics_assets["robot"]
        assert handle.composition.realization == "supplied" and handle.source_path == supplied
    finally:
        world.close()

    from unienv_sim.assets.overrides import AssetOverrides, GeomOverride

    source = tmp_path / "arm" / "model.xml"
    aliased_file = tmp_path / "aliases.xml"
    aliased_file.write_text(source.read_text().replace('name="wrist"', 'name="renamed_wrist"'))
    aliased = Asset.load({"*": source, "mujoco:physics": aliased_file},
                         body_map={"mujoco:physics": {"renamed_wrist": "wrist"}})
    aliased._interface = recipe.parts["arm"].interface
    grouped = AssetOverrides(geoms={"g_finger/g_pad": GeomOverride(groups=("private",))})
    for c, overrides, reason in (
        (replace(recipe, parts={**recipe.parts, "arm": aliased}), None, "native aliases"),
        (recipe, grouped, "shared collider groups"),
    ):
        asset = Asset.compose(c, name="fallback", overrides=overrides)
        world = make_world(SceneSpec(.02, robots=[RobotSpec("robot", asset, fixed_base=True)]), physics="mujoco")
        try:
            initialize(world)
            row = world.build_report()["assets"]["mujoco:physics"]["robot"]
            assert any(d["rule_id"] == "asset.composition.generated" and reason in d["detail"] for d in row["decisions"])
        finally:
            world.close()

    real_read_spec = model.read_spec

    def drift(spec):
        actual = real_read_spec(spec)
        return replace(actual, frames=tuple(f for f in actual.frames if f.name != "g_tcp"))

    monkeypatch.setattr(model, "read_spec", drift)
    for strict in (True, False):
        world = world_for(replace(recipe, strict=strict))
        try:
            context = (pytest.raises(CompositionMismatch, match="g_tcp") if strict else
                       pytest.warns(UserWarning, match="g_tcp"))
            with context:
                initialize(world)
        finally:
            world.close()


def test_mujoco_composite_second_build_reuses_check(tmp_path, monkeypatch):
    from unienv_sim import RobotSpec, make_world
    from unienv_sim.assets import composition
    from unienv_sim.conformance.scenes import initialize

    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    recipe = _recipe(tmp_path)
    asset = Asset.compose(recipe, name="cached")
    scene = SceneSpec(.02, robots=[RobotSpec("robot", asset, fixed_base=True)])
    first = make_world(scene, physics="mujoco")
    try:
        initialize(first)
    finally:
        first.close()

    def unexpected_check(*args):
        pytest.fail("second build missed the realization cache")

    monkeypatch.setattr(composition, "_semantic_differences", unexpected_check)
    second = make_world(scene, physics="mujoco")
    try:
        initialize(second)
        assert second.physics_assets["robot"].composition.realization == "verbatim"
    finally:
        second.close()


def test_hosted_g7_uses_effective_composition_after_override_fallback(tmp_path, monkeypatch):
    pytest.importorskip('pxr')
    pytest.importorskip('mujoco')
    from types import SimpleNamespace
    from unienv_sim.assets import _loaded_model
    from unienv_sim.assets.asset import Assets
    from unienv_sim.assets.loaded_parity import Audit, ParityTolerances, _publication_evidence
    from unienv_sim.assets.overrides import ActuatorOverride, AssetOverrides
    from unienv_sim.plugins.registry import get_backend
    from unienv_sim.remote.documents import archive_assets, open_assets
    from unienv_sim_isaaclab._composition import composed_stage

    arm_dir, hand_dir = tmp_path / 'arm', tmp_path / 'hand'
    arm_dir.mkdir()
    hand_dir.mkdir()
    arm_file, hand_file = arm_dir / 'arm.xml', hand_dir / 'hand.xml'
    arm_file.write_text('<mujoco><worldbody><body name="arm"><geom type="box" size=".1 .1 .1"/>'
                        '</body></worldbody></mujoco>')
    hand_file.write_text('''<mujoco><worldbody><body name="hand"><body name="finger">
      <joint name="hinge" range="-90 90"/><geom type="box" size=".05 .05 .05"/>
      </body></body></worldbody><actuator><position name="drive" joint="hinge" kp="2"/></actuator></mujoco>''')
    for path, role, link, frames in ((arm_file, 'arm', 'arm', ('flange',)), (hand_file, 'eef', 'hand', ('mount', 'tcp'))):
        path.with_name('manifest.json').write_text(json.dumps({
            'version': 1, 'sources': {'*': path.name},
            'interface': {'role': role, 'frames': {name: {'link': link} for name in frames}}}))
    arm, hand = Asset.load(arm_dir), Asset.load(hand_dir)
    recipe = Composition('arm', {'arm': arm, 'hand': hand}, (Mount('hand', 'arm', 'flange', prefix='g_'),))
    # As on FR3×Allegro, a graft-level hand drive override forces the
    # adapter to flatten what the pre-build client selects as verbatim.
    a = Asset.compose(recipe, name='demo', overrides=AssetOverrides(actuators={'g_hinge': ActuatorOverride(kp=3)}))
    client = a.handle('ovphysx', 'physics')
    archive = archive_assets(get_backend('ovphysx'), Assets({'asset': client}, 'physics'), Assets({}, 'render'), {'physics'})
    hosted = open_assets(json.loads(json.dumps(archive)))[0]['asset']
    assert client.native and client.composition.realization == 'verbatim'
    _, _, paths = composed_stage(hosted, consumer='ovphysx', newton=False)
    assert paths and hosted.composition.realization == 'generated' and not hosted.native and hosted.consistency_passed

    # Only the simulator array reader is stubbed. Exercise the real hosted
    # handle selection, host snapshot serializer and client G7 consumer.
    monkeypatch.setattr(_loaded_model, '_isaac', lambda *_: {})
    world = SimpleNamespace(_compiled=True, index={'asset': None}, backend_name='ovphysx', physics_assets={'asset': hosted})
    snapshot = _loaded_model.snapshot(world, 'asset')
    audit = Audit('ovphysx', a.ir, ParityTolerances())
    key = 'ovphysx:physics'
    audit.evidence['asset_selection'] = {key: client.provenance.to_metadata()}
    _publication_evidence(audit, client, snapshot, 0, assembled=True)
    effective = audit.evidence['asset_selection'][key]
    assert effective == hosted.provenance.to_metadata() and effective['target'] == 'usd' and not effective['native']
    assert 'asset.composition.generated' in {item['rule_id'] for item in effective['decisions']}
    assert audit.evidence['realization']['status'] == 'passed'
    assert client.composition.realization == 'verbatim'  # not the authority


def test_camera_mount_graft_uses_declared_mechanical_frame(tmp_path):
    c = _recipe(tmp_path)
    eef = c.parts["eef"]
    eef._interface = PartInterface("eef", {**eef.interface.frames,
        "camera_mount": Frame("camera_mount", "hand", Pose((0, .2, 0)))})
    bracket = _part(tmp_path / "bracket", "bracket", "mount", {"parent": _frame("bracket"),
                    "camera_mount": _frame("bracket", (0, .1, 0))},
                    '<worldbody><body name="bracket"><geom size=".01"/></body></worldbody>')
    camera = _part(tmp_path / "camera", "camera", "camera", {"mount": _frame("housing", (0, -.01, 0)),
                   "optical": _frame("housing", (0, .02, 0))},
                   '<worldbody><body name="housing"><geom size=".02"/></body></worldbody>')
    recipe = replace(c, parts={**c.parts, "bracket": bracket, "camera": camera}, mounts=(*c.mounts,
                     Mount("bracket", "eef", "camera_mount", prefix="b_"),
                     Mount("camera", "bracket", "camera_mount", prefix="c_")))
    irs = {name: p.ir for name, p in recipe.parts.items()}
    ir, _ = graft(recipe, irs)
    view = next(f for f in ir.frames if f.name == "c_optical")
    p = compose_pose(link_pose_map(ir)[view.link], view.origin)
    np.testing.assert_allclose(p.position, [0, .33, 1.1], atol=1e-12)
    camera._interface = PartInterface("camera", {"optical": camera.interface.frames["optical"]})
    with pytest.raises(AssetError, match="no mechanical 'mount' frame"):
        graft(recipe, irs)


def test_structural_consistency_cache_skips_mesh_payload_but_detects_changed_joint(tmp_path, monkeypatch):
    from dataclasses import replace
    from unienv_sim.assets import AssetIR, CollisionGeom, Joint, Link, TriangleMesh, VisualGeom
    from unienv_sim.assets._consistency import compare_cached
    from unienv_sim.assets import _stat_cache
    from unienv_sim.scene.spec import Pose

    class VertexPayload(tuple):
        def __iter__(self):
            pytest.fail('structural consistency walked the mesh payload')

    monkeypatch.setattr(_stat_cache, 'cache_dir', lambda name: tmp_path / name)
    mesh = TriangleMesh(VertexPayload(((0.,0.,0.), (1.,0.,0.), (0.,1.,0.))), ((0,1,2),))
    base = Link('base', visuals=(VisualGeom('render', geometry=mesh),), collisions=(CollisionGeom('hull', geometry=mesh),))
    joint = Joint('hinge', 'revolute', 'base', 'child')
    expected = AssetIR('asset', 'base', (base, Link('child')), (joint,))
    same = replace(expected, links=(Link('base'), Link('child')))
    changed = replace(same, joints=(replace(joint, origin=Pose((.1,0.,0.))),))
    assert not compare_cached(expected, same)
    assert 'forward kinematics position' in compare_cached(expected, changed)[0]
    reasons = compare_cached(expected, changed)
    assert len(tuple((tmp_path / 'consistency').glob('*/*.json'))) == 2
    assert compare_cached(expected, changed) == reasons


@pytest.mark.parametrize("physics", ["mujoco", "genesis"])
def test_l0_composition_replays_across_collision_variants(tmp_path, physics, caplog, genesis_available):
    pytest.importorskip("unienv_data.replay_buffer")
    pytest.importorskip("h5py")
    pytest.importorskip("mujoco")
    pytest.importorskip("unienv_sim_mujoco")
    if physics == "genesis":
        if not genesis_available:
            pytest.skip("requires genesis-world>=1.5.1,<1.8")
        pytest.importorskip("unienv_sim_genesis")
    from unienv_sim import CameraSpec, Intrinsics, RobotSpec, make_env, make_world
    from unienv_sim.assets._resources import fingerprint
    from unienv_sim.nodes import RecordingNode
    from unienv_sim.recording import Episode, EpisodeRenderer, StateReplay
    from unienv_sim.world.graphics import GraphicsUnavailable

    root = tmp_path / "arm"
    _part(root, "arm", "arm", {"flange": _frame("wrist", (0, 0, .25))}, '''
      <worldbody><body name="base">
        <geom name="seat" type="box" size=".1 .1 .1"/>
        <body name="wrist" pos="0 0 .3"><joint name="turn" axis="0 0 1"/>
          <inertial mass="1" diaginertia=".01 .01 .01" pos="0 0 0"/>
          <geom name="surface" type="box" size=".1 .1 .1" contype="0" conaffinity="0"/>
          <geom name="contact" type="box" size=".1 .1 .1" group="3"/>
        </body>
      </body></worldbody>''')
    xml = (root / "model.xml").read_text()
    (root / "variant.xml").write_text(xml.replace('name="contact" type="box" size=".1 .1 .1"',
                                                 'name="proxy" type="sphere" size=".1"'))
    path = root / "manifest.json"
    manifest = json.loads(path.read_text())
    manifest["sources"][physics] = {"file": "variant.xml", "strict": False}
    path.write_text(json.dumps(manifest))
    hand = _part(tmp_path / "hand", "hand", "eef", {"mount": _frame("palm"), "tcp": _frame("palm")}, '''
      <worldbody><body name="palm"><geom name="tip" type="sphere" size=".05"/></body></worldbody>''')
    recipe = Composition("arm", {"arm": Asset.load(root), "eef": hand},
                         (Mount("eef", "arm", "flange", prefix="tool_"),))
    robot = RobotSpec("robot", Asset.compose(recipe, name="assembled"))
    camera = CameraSpec("front", (32, 24), Intrinsics(15, 15, 16, 12), Pose((0, 0, 2), (0, 1, 0, 0)), outputs={})
    world = make_world(SceneSpec(.02, robots=[robot], cameras=[camera]), physics=physics)
    recorder = RecordingNode(world, directory=tmp_path / "episodes", level="L0")
    with make_env(world, [recorder], render_mode=None) as env:
        env.reset()
        env.step(None)
        handle = world.physics_assets["robot"]
        selected = fingerprint(handle.ir)
        canonical = fingerprint(handle.canonical_ir)
        assert selected != canonical
        recorder.close_recordings()
        with Episode(recorder.episodes[0]) as episode:
            StateReplay(world, episode)
            assert "differs from the recording (canonical content hash)" not in caplog.text

    with Episode(recorder.episodes[0]) as episode:
        record = episode.metadata["assets"]["physics"]["robot"]
        assert record["content_hash"] == canonical
        outputs = {"front": {"depth": None}}
        try:
            renderer = EpisodeRenderer(episode, "mujoco.gl", outputs=outputs)
        except GraphicsUnavailable as exc:
            pytest.skip(str(exc))
        with renderer:
            assert renderer.seek(0)["front"]["depth"].shape == (1, 24, 32)
        # A new recording must never accept the selected hash instead. Only
        # legacy manifests used that basis, and still require an exact match.
        del record["replay_hash_version"], record["replay_hash"]
        del record["portable_hash"]
        record["content_hash"] = selected
        with pytest.raises(ValueError, match="recorded content hash"):
            EpisodeRenderer(episode, "mujoco.gl", outputs=outputs)
        del record["hash_basis"]
        with EpisodeRenderer(episode, "mujoco.gl", outputs=outputs) as renderer:
            assert renderer.seek(0)["front"]["depth"].shape == (1, 24, 32)
        record["content_hash"] = "0" * 64
        with pytest.raises(ValueError, match="recorded content hash"):
            EpisodeRenderer(episode, "mujoco.gl", outputs=outputs)


def test_frozen_composition_regenerates_native_sources(tmp_path):
    pytest.importorskip('unienv_sim_mujoco')
    from contextlib import closing
    from unienv_sim import RobotSpec, make_world
    from unienv_sim.assets import AssetOverrides, JointOverride
    from unienv_sim.conformance.scenes import initialize

    patch = AssetOverrides(joints={'raise': JointOverride(fixed=True)})
    asset = Asset.compose(_recipe(tmp_path), name='composed', overrides=patch)
    scene = SceneSpec(.02, robots=[RobotSpec('fixture', asset, fixed_base=True)])
    with closing(make_world(scene, physics='mujoco', render=False)) as world:
        initialize(world)
        assert world.asset_ir('fixture').frozen_joints == {'raise': .2}
        assert world.native[0].nv == 2
