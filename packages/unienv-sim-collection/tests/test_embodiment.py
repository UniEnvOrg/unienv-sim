"""B7 acceptance for the authored FR3 and Franka Hand (no network or bundled meshes)."""
import json
import tomllib
from contextlib import closing
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from unienv_sim import Asset, Pose, SceneSpec, make_env, make_world
from unienv_sim.assets import Frame
from unienv_sim.assets.composition import Composition, Mount
from unienv_sim.assets.overrides import AssetOverrides
from unienv_sim.conformance.controllers import contract_arm, errors
from unienv_sim.conformance.scenes import host, initialize
from unienv_sim.controllers import EEFPoseController, PortableIK
from unienv_sim.plugins import BackendSpec, registry
from unienv_sim.scene import PhysicsSpec
from unienv_sim.state import fields
from unienv_sim_collection import embodiments
from unienv_sim_collection.embodiments import (
    EEFS,
    ArmControl,
    EefControl,
    Embodiment,
    EmbodimentHandle,
    assemble,
)
from unienv_sim_collection.embodiments._profiles import A50_ADAPTERS, EEF_SEATS


@pytest.mark.parametrize("mode", [None, "linear"])
def test_recorded_target_interpolation(tmp_path, mode):
    pytest.importorskip("mujoco")
    pytest.importorskip("h5py")
    from unienv_sim.nodes import RecordingNode
    from unienv_sim.recording import Episode

    robot = Embodiment("arm", Asset(contract_arm()), {}, {}, {})
    world = make_world(SceneSpec(.02), physics="mujoco", device="cpu")
    options = {} if mode is None else {"target_interpolation": mode}
    robot.attach(world, keyframe=None, **options)
    recorder = RecordingNode(world, directory=tmp_path, level="L0")
    with make_env(world, [recorder]) as env:
        env.reset()
        env.step(None)
    with Episode(recorder.episodes[0]) as episode:
        spec, = episode.metadata["scene"]["robots"]["_tuple"]
        assert ("target_interpolation" in spec) == (mode is not None)
        assert spec.get("target_interpolation") == mode
        assert episode.scene().robots[0].target_interpolation == mode
        decisions = episode.metadata["build_report"]["decisions"]
        rules = [d["rule_id"] for d in decisions if d["feature"] == "actuator.target_interpolation"]
        assert rules == ([] if mode is None else ["world.target_interpolation.native"])


def test_tabletop_target_interpolation():
    from unienv_sim_collection.scenes import TabletopRecipe

    robot = Embodiment("arm", Asset(replace(contract_arm(), keyframes={"home": {"q0": .1}})), {}, {}, {})
    with closing(make_world(SceneSpec(.02), physics="reference")) as world:
        with pytest.raises(ValueError, match="target_interpolation"):
            robot.attach(world, target_interpolation="cubic")
        TabletopRecipe(robot=robot, cameras=()).build(world, target_interpolation="linear")
        spec, = world.scene.snapshot().robots
        assert spec.target_interpolation == "linear"
        assert spec.initial_joint_positions == {"q0": .1}


def test_nodes_does_not_forward_home_keyword_to_legacy_override(monkeypatch):
    class LegacyController(EEFPoseController):
        def __init__(self, world, name, entity, links, joints, *, mode, frame, rotation, solver, max_joint_speed):
            assert solver == "native"
            super().__init__(world, name, entity, links, joints, mode=mode, frame=frame, rotation=rotation,
                             solver=PortableIK(), max_joint_speed=max_joint_speed)

    reference = registry.get_backend("reference")
    spec = BackendSpec("legacy-eef", reference.contracts,
                       physics=replace(reference.physics, overrides={"EEFPoseController": "local:LegacyController"}))
    monkeypatch.setitem(registry._RUNTIME, spec.name, spec)
    arm = Asset(replace(contract_arm(), frames=(Frame("tool", "tcp", Pose()),)))
    embodiment = Embodiment("arm", arm, {"arm": ArmControl(tuple(f"q{i}" for i in range(6)))}, {}, {"arm": "tool"})
    with closing(make_world(SceneSpec(.02), physics=spec.name)) as world:
        monkeypatch.setattr(registry, "load_symbol", lambda _: LegacyController)
        handle = EmbodimentHandle("arm", embodiment, world)
        default, = handle.nodes(observe=())
        assert type(default) is LegacyController
        assert default.home_joint_speed is None
        # Only explicit opt-in forwards the new keyword.
        opted_in, = handle.nodes(observe=(), solver="portable", home_joint_speed=1.6)
        assert opted_in.home_joint_speed == 1.6


def test_assembly_gripper_targets_use_author_prefix(tmp_path):
    def part(name, role, frames):
        path = tmp_path / name
        path.mkdir()
        model = replace(contract_arm(), name=name)
        (path / "model.json").write_text(json.dumps(model.to_dict()))
        (path / "manifest.json").write_text(json.dumps({
            "package": {"id": f"robots/parts/{role}s/{name}"}, "sources": {"*": "model.json"},
            "interface": {"role": role, "frames": frames},
        }))
        return Asset.load(path)

    arm = part("fr3", "arm", {"flange": {"link": "tcp"}})
    jaw = part("umi_gripper", "eef", {"mount": {"link": "base"}, "tcp": {"link": "tcp"}})
    mount = Mount("jaw", "arm", "flange", prefix="tool_")
    asset = Asset.compose(Composition("arm", {"arm": arm, "jaw": jaw}, (mount,), controllers={
        "tool_gripper": {"joints": ["tool_q6"], "open_targets": {"tool_q6": .01},
                         "close_targets": {"tool_q6": .05}},
    }), name="arm_with_gripper")
    grip = Embodiment.from_assembled(asset).eefs["arm"].gripper
    assert grip.joints == ("tool_q6",)
    assert grip.offset[0] + grip.scale[0] * grip.open == pytest.approx(.01)
    assert grip.offset[0] + grip.scale[0] * grip.close == pytest.approx(.05)


@pytest.fixture
def part(tmp_path):
    def part(name, role, model, frames, version=None):
        package = {"id": f"robots/parts/{role}s/{name}"}
        if version:
            package["version"] = version
        path = tmp_path / name
        path.mkdir()
        (path / "model.xml").write_text(model)
        (path / "manifest.json").write_text(json.dumps({
            "package": package, "sources": {"*": "model.xml"},
            "interface": {"role": role, "frames": frames},
        }))
        return Asset.load(path)
    return part


def test_gripper_axes_follow_reexported_tcp(part):
    model = '<mujoco><worldbody><body name="link"/></worldbody></mujoco>'
    arm = part("fr3", "arm", model, {"flange": {"link": "link"}})
    jaw = part("franka_hand", "eef", model, {"mount": {"link": "link"}, "tcp": {"link": "link"}})
    (jaw.manifest.path.parent / "package.json").write_text(json.dumps({"frame": {"approach": "+z", "open": "-y"}}))
    # The control TCP, unlike the hand's own TCP, is rotated about mount X.
    tcp = Frame("tcp", "tool_link", Pose(quat=(2**-.5, 2**-.5, 0., 0.)))
    mount = Mount("jaw", "arm", "flange", prefix="tool_")
    asset = Asset.compose(Composition("arm", {"arm": arm, "jaw": jaw}, (mount,), (tcp,)), name="rotated")
    grip = Embodiment.from_assembled(asset).eefs["arm"].gripper
    np.testing.assert_allclose(grip.approach_axis, (0., 1., 0.), atol=1e-7)
    np.testing.assert_allclose(grip.open_axis, (0., 0., 1.), atol=1e-7)


def _published_rig(monkeypatch, assembly, *, nc=False):
    pytest.importorskip("unienv_sim_assets")
    from unienv_sim_assets.errors import GatedAccessRequired, PackageNotFound
    from unienv_sim_assets.licenses import LicensePolicyError

    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    root = Path(__file__).resolve().parents[3] / "library/robots/assembled" / assembly
    spec = tomllib.loads((root / "package.toml").read_text())
    digest = json.loads((root / "package.lock.json").read_text())["digest"]
    repo = "unienv-sim-assets-nc" if nc else "unienv-sim-assets"
    ref = f"hf://UniEnvOrg/{repo}/{spec['id']}@{spec['version']}#{digest}"
    try:
        return Embodiment.from_assembled(ref)
    except PackageNotFound as exc:
        pytest.skip(f"Stage {assembly} and its parts for offline testing: {exc}")
    except (GatedAccessRequired, LicensePolicyError) as exc:
        if not nc:
            raise
        pytest.skip(f"NC assembly unavailable: {exc}")


@pytest.mark.parametrize("name", [name for name, eef in EEFS.items() if eef.gripper])
def test_published_fr3_gripper_axes_match_tcp_defaults(name, monkeypatch):
    # Make falling back to the registry observable even when its axes agree.
    default = EEFS[name].gripper
    other = replace(default, approach_axis=(1., 0., 0.), open_axis=(0., 0., -1.))
    monkeypatch.setitem(EEFS, name, replace(EEFS[name], gripper=other))
    grip = _published_rig(monkeypatch, f"fr3__{name}").eefs["arm"].gripper
    np.testing.assert_allclose(grip.approach_axis, default.approach_axis, atol=1e-7)
    np.testing.assert_allclose(grip.open_axis, default.open_axis, atol=1e-7)


def test_published_marvin_franka_hand_tcp_axes(monkeypatch):
    rig = _published_rig(monkeypatch, "marvin_ccs_696_dual__franka_hand", nc=True)
    # Marvin 0.2.0 exports both legacy UCMA TCPs rotated 179.798° about hand Z.
    # The signed opening axis intentionally differs from the registry's +Y.
    for side in ("left", "right"):
        grip = rig.eefs[side].gripper
        np.testing.assert_allclose(grip.approach_axis, (0., 0., 1.), rtol=0., atol=1e-9)
        np.testing.assert_allclose(grip.open_axis, (.00353001606309, -.99999376947389, 0.), rtol=0., atol=1e-9)


_GEN3_ADAPTER = "robots/parts/mounts/kinova_gen3_a50_adapter@^0.1"


@pytest.fixture
def gen3_adapter(part, monkeypatch):
    # Exercise the authored plate frames without requiring a published package.
    path = Path(__file__).resolve().parents[3] / "library" / _GEN3_ADAPTER.split("@")[0]
    spec = tomllib.loads((path / "package.toml").read_text())
    plate = part(path.name, "mount", '<mujoco><worldbody><body name="plate"/></worldbody></mujoco>',
                 spec["interface"]["frames"])

    def load(selector):
        assert selector == _GEN3_ADAPTER
        return plate

    monkeypatch.setattr(embodiments, "_load_package", load)
    return plate


def test_gen3_a50_plain_eef_and_native_bypass(part, gen3_adapter, monkeypatch):
    arm = part("kinova_gen3_7dof", "arm", '<mujoco><worldbody><body name="wrist"/></worldbody></mujoco>',
               {"flange": {"link": "wrist"}})
    monkeypatch.setitem(EEFS, "box", EefControl())
    hand = part("box", "eef", '<mujoco><worldbody><body name="box"/></worldbody></mujoco>',
                {"mount": {"link": "box"}, "tcp": {"link": "box"}})
    asset = assemble(arm, hand).asset
    plate, eef = asset.composition.mounts
    assert (plate.parent, plate.at, plate.pose) == ("body", "flange", Pose())
    assert (eef.parent, eef.at, eef.pose) == (plate.child, "child", Pose())
    assert gen3_adapter.interface.frames["parent"].origin == Pose()
    child = gen3_adapter.interface.frames["child"].origin
    assert child.position == (0, 0, .030)
    np.testing.assert_allclose(child.quat, (np.cos(3 * np.pi / 8), 0, 0, np.sin(3 * np.pi / 8)))
    pairs = asset.ir.collision_filter.exclude_pairs
    assert ("a_plate", "wrist") in pairs and ("a_plate", "g_box") in pairs
    pose = Pose((0, .01, .02))
    native = assemble(arm, hand, eef_poses={"arm": pose}).asset.composition
    assert native.mounts == (Mount("eef_arm", "body", "flange", pose, "g_"),)
    assert set(native.parts) == {"body", "eef_arm"}


def test_a50_seats_match_fr3_recipes():
    library = Path(__file__).resolve().parents[3] / "library/robots/assembled"
    # No downloads: check the authored mount and actuator values, not the mesh assets.
    checked = set()
    for recipe in library.glob("fr3__*/package.toml"):
        composition = tomllib.loads(recipe.read_text())["composition"]
        parts = composition["parts"]
        if "adapter" in parts:
            continue
        mount, = composition["mounts"]
        name = parts[mount["child"]].split("@", 1)[0].rsplit("/", 1)[1]
        checked.add(name)
        seat = EEF_SEATS[name]
        pose = mount.get("pose", {})
        assert seat.pose == Pose(tuple(pose.get("position", (0, 0, 0))), tuple(pose.get("quat", (1, 0, 0, 0))))
        assert [["fr3_link7", "g_" + link] for link in seat.exclude] == mount.get("exclude", [])
        overrides = AssetOverrides(actuators={"g_" + j: row for j, row in seat.overrides.items()})
        assert overrides == AssetOverrides.from_dict(composition.get("overrides", {}))
    assert checked == set(EEF_SEATS)


@pytest.mark.parametrize("name", ["fr3", "panda", "universal_robots_ur5e", "ufactory_xarm7", "kuka_iiwa_14",
                                  "kinova_gen3_7dof", "marvin_ccs_696_left", "marvin_ccs_696_right"])
def test_default_seat_and_explicit_identity(part, name, gen3_adapter):
    body = part(name, "arm", '<mujoco><worldbody><body name="wrist_2_link"><body name="tool"/>'
                '</body></worldbody></mujoco>', {"flange": {"link": "tool"}})
    jaw = part("robotiq_2f85", "eef", '<mujoco><worldbody><body name="base_mount"><body name="base"/>'
               '</body></worldbody></mujoco>', {"mount": {"link": "base_mount"}, "tcp": {"link": "base"}})
    support = part("stand", "base", '<mujoco><worldbody><body name="post"/></worldbody></mujoco>',
                   {"mount": {"link": "post"}})
    recipe = assemble(body, jaw, mount=support).asset.composition
    seated = recipe.mounts[-1]
    if name == "kinova_gen3_7dof":
        assert recipe.mounts[1].exclude == (("b_tool", "a_plate"),)
        assert (seated.parent, seated.at) == ("adapter", "child")
        assert seated.pose == EEF_SEATS["robotiq_2f85"].pose
        assert seated.exclude == (("a_plate", "g_base_mount"), ("a_plate", "g_base"))
    elif name.startswith("marvin"):
        assert seated.pose == Pose() and not seated.exclude
    else:
        assert seated.pose == Pose((0, 0, .007), (.38268343236508984, 0, 0, .9238795325112867))
        links = ("b_tool", "b_wrist_2_link") if name == "universal_robots_ur5e" else ("b_tool",)
        assert seated.exclude == tuple((link, g) for link in links for g in ("g_base_mount", "g_base"))
    explicit, = assemble(body, jaw, eef_poses={"arm": Pose()}).asset.composition.mounts
    assert explicit.pose == Pose()
    assert explicit.exclude == ((("wrist_2_link", "g_base_mount"),) if name == "universal_robots_ur5e" else ())


@pytest.mark.parametrize("pose", [None, Pose((0, 0, .01))])
@pytest.mark.parametrize("version,legacy", [(None, True), ("0.2.0", True), ("0.3.0", False), ("0.10.0", False)])
def test_ur5e_flange_excludes_unseated_box(part, monkeypatch, pose, version, legacy):
    arm = part("universal_robots_ur5e", "arm", '<mujoco><worldbody><body name="wrist_2_link">'
               '<body name="wrist_3_link"><joint/><geom size=".01"/></body></body></worldbody></mujoco>',
               {"flange": {"link": "wrist_3_link"}}, version)
    monkeypatch.setitem(EEFS, "box", EefControl())
    box = part("box", "eef", '<mujoco><worldbody><geom type="box" size=".02 .02 .02"/></worldbody></mujoco>',
               {"mount": {"link": "world"}, "tcp": {"link": "world"}})
    assert box.ir.root == "world" and len(box.ir.links) == 1
    asset = assemble(arm, box, eef_poses=None if pose is None else {"arm": pose}).asset
    mount, = asset.composition.mounts
    assert mount.pose == (pose or Pose())
    assert mount.exclude == ((("wrist_2_link", "g_world"),) if legacy else ())
    assert (("g_world", "wrist_2_link") in asset.ir.collision_filter.exclude_pairs) == legacy
    control = embodiments.ARMS["universal_robots_ur5e"]
    assert control.flange_excludes == ("wrist_2_link",)
    assert control.excludes_for(version) == (("wrist_2_link",) if legacy else ())


@pytest.mark.parametrize("version,legacy", [(None, True), ("0.1.0", True), ("0.2.0", False)])
def test_dex3_seat_keeps_part_drives_and_side_local_proxy_exclusion(part, version, legacy):
    body = part("kuka_iiwa_14", "arm", '<mujoco><worldbody><body name="a"/><body name="b"/></worldbody></mujoco>',
                {"flange_left": {"link": "a"}, "flange_right": {"link": "b"}}, version)
    fingers = ""
    for finger, segments in (("thumb", ("base", "middle", "distal")), ("index", ("base", "distal")),
                             ("middle", ("base", "distal"))):
        for i, segment in enumerate(segments):
            fingers += (f'<body name="{finger}_{segment}"><joint name="{finger}_{i}"/>'
                        '<geom size=".01" mass="1"/>')
        fingers += '</body>' * len(segments)
    model = f'<mujoco><worldbody><body name="housing">{fingers}</body></worldbody></mujoco>'
    frames = {"mount": {"link": "housing"}, "tcp": {"link": "housing"}}
    hand = part("dex3_right", "eef", model, frames)
    asset = assemble(body, {"left": hand, "right": hand}, eef_poses={"left": Pose()}).asset
    left, right = asset.composition.mounts
    assert not left.exclude and left.pose == Pose()
    thumb = (("b", "right_g_thumb_base"),) if legacy else ()
    assert right.exclude == (("b", "right_g_housing"), *thumb)
    assert not asset.overrides.actuators and not EEF_SEATS["dex3_right"].overrides
    # No corresponding recipe for the left hand: keep identity, not a mirrored guess.
    unseated = assemble(body, {"left": part("dex3_left", "eef", model, frames)}).asset
    assert unseated.composition.mounts[0].pose == Pose() and not unseated.overrides.actuators


@pytest.mark.parametrize("eef", ["franka_hand", "shadow_dexee", "shadow_dexee_pd"])
def test_r1d_refuses_intersecting_default_seats(part, eef):
    model = '<mujoco><worldbody><body name="link"/></worldbody></mujoco>'
    body = part("unitree_r1_a7_d", "arm", model, {"flange_left": {"link": "link"}, "flange_right": {"link": "link"}})
    hand = part(eef, "eef", model, {"mount": {"link": "link"}, "tcp": {"link": "link"}})
    for side in ("left", "right"):
        with pytest.raises(ValueError, match=rf"{eef}.*overlap.*R1-D.*mm.*dex3_left.*robotiq_2f85.*eef_poses.*{side}"):
            assemble(body, {side: hand})
    # An explicit caller-supplied placement bypasses only its own side.
    with pytest.raises(ValueError, match="eef_poses.*right"):
        assemble(body, {"left": hand, "right": hand}, eef_poses={"left": Pose()})


@pytest.mark.parametrize("eef", ["allegro_right", "aloha_gripper", "leap_v1_right", "umi_gripper"])
@pytest.mark.parametrize("arm", ["fr3", "kinova_gen3_7dof"])
def test_a50_requires_adapter_or_explicit_pose(part, eef, arm):
    model = '<mujoco><worldbody><body name="link"/></worldbody></mujoco>'
    body = part(arm, "arm", model, {"flange": {"link": "link"}})
    hand = part(eef, "eef", model, {"mount": {"link": "link"}, "tcp": {"link": "link"}})
    with pytest.raises(ValueError, match=rf"{A50_ADAPTERS[eef]}.*fr3__{eef}.*eef_poses"):
        assemble(body, hand)
    if eef == "umi_gripper":
        pose = Pose((0., 0., .1))
        assert assemble(body, hand, eef_poses={"arm": pose}).asset.composition.mounts[0].pose == pose


@pytest.mark.parametrize("name, joints", [
    ("panda", tuple(f"joint{i}" for i in range(1, 8))),
    ("universal_robots_ur5e", ("shoulder_pan_joint", "shoulder_lift_joint", "elbow_joint",
                               "wrist_1_joint", "wrist_2_joint", "wrist_3_joint")),
    ("ufactory_xarm7", tuple(f"joint{i}" for i in range(1, 8))),
    ("kinova_gen3_7dof", tuple(f"joint_{i}" for i in range(1, 8))),
    ("kuka_iiwa_14", tuple(f"joint{i}" for i in range(1, 8))),
])
def test_bare_and_franka_hand_profiles(part, name, joints, gen3_adapter):
    n = len(joints)
    home = " ".join(str(i / 10) for i in range(n))
    chain = ''.join(f'<body name="link{i}"><joint name="{j}" range="-2 2"/>'
                    '<geom size=".01" mass="1"/>' for i, j in enumerate(joints, 1))
    if name == "universal_robots_ur5e":
        chain = chain.replace('"link5"', '"wrist_2_link"')
    drives = ''.join(f'<position name="{j}_drive" joint="{j}" forcerange="-12 12"/>' for j in joints)
    arm = part(name, "arm", '<mujoco><compiler angle="radian"/><worldbody><body name="link0">'
               f'{chain}{"</body>" * (n + 1)}</worldbody><actuator>{drives}</actuator>'
               f'<keyframe><key name="home" qpos="{home}"/></keyframe></mujoco>',
               {"flange": {"link": f"link{n}"}}, version="0.3.0" if name == "universal_robots_ur5e" else None)
    bare = Asset.compose(Composition("body", {"body": arm}, (), interface=arm.interface), name=name)
    profile = Embodiment.from_assembled(bare)
    gen3 = name == "kinova_gen3_7dof"
    control = ArmControl(joints, reference_speed=.4, flange="kinova_gen3" if gen3 else "iso9409_a50",
                         flange_excludes_below="0.3.0" if name == "universal_robots_ur5e" else None,
                         a50_adapter=_GEN3_ADAPTER if gen3 else None)
    assert profile.arms == {"arm": control}
    assert profile.frames == {"arm": "flange"}
    assert not profile.eefs

    grip_body = ''.join(f'<body name="{side}_finger"><joint name="finger_joint{i}" type="slide" range="0 .04"/>'
                        '<geom size=".01" mass="1"/></body>' for i, side in enumerate(("left", "right"), 1))
    hand = part("franka_hand", "eef", f'<mujoco><worldbody><body name="hand">{grip_body}</body></worldbody></mujoco>',
                {"mount": {"link": "hand"}, "tcp": {"link": "hand"}})
    emb = assemble(arm, hand)
    assert emb.arms["arm"] == control
    assert emb.flanges == {"arm": "flange"}
    grip = emb.eefs["arm"].gripper
    assert grip.joints == ("g_finger_joint1", "g_finger_joint2")
    assert grip.pads == ("g_left_finger", "g_right_finger")
    assert [m * grip.open + b for m, b in zip(grip.scale, grip.offset)] == pytest.approx([.04, .04])
    assert [m * grip.close + b for m, b in zip(grip.scale, grip.offset)] == pytest.approx([0., 0.])
    assert all(emb.robot_spec().initial_joint_positions[j] == arm.ir.keyframes["home"][j] for j in joints)
    assert [(j.limits.lower, j.limits.upper) for j in emb.asset.ir.movable_joints[:n]] == [(-2., 2.)] * n
    assert [a.effort_limit for a in emb.asset.ir.actuators[:n]] == [12.] * n


@pytest.mark.b7
def test_fr3_franka_hand(collection_backend, tmp_path, fr3_parts, record_property):
    refs = fr3_parts
    # Compare ad hoc assembly with loading the equivalent sources-only package.
    adhoc = assemble(refs["arm"], refs["eef"])
    assembled = tmp_path / "assembled"
    assembled.mkdir()
    recipe = adhoc.asset.to_dict()
    (assembled / "composition.json").write_text(json.dumps(recipe))
    (assembled / "manifest.json").write_text(json.dumps({"composition": "composition.json"}))
    emb = Embodiment.from_assembled(assembled)
    assert emb.arms == adhoc.arms and emb.eefs == adhoc.eefs and emb.frames == adhoc.frames
    assert emb.arms["arm"].reference_speed == .4

    # Match the 25 mm control-validation circle. This is an API test: turn off
    # gravity to isolate tracking from the documented PD gravity residual.
    spec = SceneSpec(.02, physics=PhysicsSpec(gravity=(0., 0., 0.)))
    device = None if collection_backend == "mujoco" else "cuda:0"
    world = make_world(spec, physics=collection_backend, num_envs=2, device=device)
    with closing(world):
        handle = emb.attach(world)
        assert min(handle.footprint().half) > 0
        env = make_env(world, handle.nodes(solver=PortableIK()), render_mode=None, direct_return=False)
        with env:
            _, obs, _ = env.reset()
            xp = env.backend
            entity, grip = handle.entity, emb.eefs["arm"].gripper
            realized = world.physics_assets[entity].composition
            record_property("realization", realized.realization)
            record_property("realization_reason", realized.reason)
            ir = world.asset_ir(entity)
            indices = {j.name: i for i, j in enumerate(ir.movable_joints)}  # all scalar on this robot
            gripper_ids = [indices[j] for j in grip.joints]
            home = np.array([0, 0, 0, -1.57079, 0, 1.57079, -.7853, .04, .04])
            def home_q():
                return np.array(xp.to_numpy(world.state()[entity][fields.JOINT_POS]))

            np.testing.assert_allclose(home_q(), np.broadcast_to(home, (2, 9)), atol=3e-5)

            def pose(observation):
                tcp = observation[entity + "_tcp"]
                return np.concatenate([xp.to_numpy(tcp[k])[:, 0] for k in ("position", "orientation")], axis=-1)

            start = pose(obs).copy()
            def step(target, grip_command):
                action = {entity + "_arm": target, entity + "_gripper": np.asarray(grip_command).reshape(2, 1)}
                return env.step({
                    key: xp.asarray(value, device=env.device, dtype=env.action_space[key].dtype)
                    for key, value in action.items()})[0]

            max_position = max_rotation = 0.
            for angle in np.linspace(0, 2 * np.pi, 36):
                target = start.copy()
                target[:, :3] += .025 * np.array([np.sin(angle), 1 - np.cos(angle), 0.])
                for _ in range(12):
                    obs = step(target, [grip.open] * 2)
                p, r = errors(pose(obs), target)
                max_position, max_rotation = max(max_position, float(p.max())), max(max_rotation, float(r.max()))
            record_property("circle_m", max_position)
            record_property("circle_rad", max_rotation)

            for command, widths in (([grip.open, 0.], [.08, .04]), ([grip.close, 0.], [0., .04])):
                for _ in range(45):
                    step(start, command)
                measured = home_q()[:, gripper_ids].sum(axis=1)
                record_property("widths_open_m" if command[0] == grip.open else "widths_closed_m", measured.tolist())
                np.testing.assert_allclose(measured, widths, atol=.001)
            before = home_q()
            mask = xp.asarray([True, False], dtype=xp.default_boolean_dtype, device=env.device)
            env.reset(mask=mask)
            np.testing.assert_allclose(home_q()[0], home, atol=3e-5)
            np.testing.assert_array_equal(home_q()[1], before[1])
            assert max_position <= .001 and max_rotation <= .01, (max_position, max_rotation)


@pytest.mark.b7
def test_fr3_gravity_compensation(collection_backend, fr3_parts, record_property):
    robot = assemble(fr3_parts["arm"], fr3_parts["eef"])
    uncompensated = replace(robot, name="uncompensated")
    compensated = replace(robot, name="compensated")
    # Keep scene gravity on and build both robots in the same environment,
    # separated enough to avoid contact. One entity's flag must not affect the other.
    device = None if collection_backend == "mujoco" else "cuda:0"
    # Avoid compiling unused contact pairs between the two separated robots on MJX.
    options = {"option": {"disableflags": ["contact"]}} if collection_backend == "mjx" else None
    world = make_world(SceneSpec(.02), physics=collection_backend, device=device, options=options)
    with closing(world):
        uncompensated.attach(world)
        compensated.attach(world, base_pose=Pose((2., 0., 0.)), disable_gravity=True)
        initialize(world, seed=0)
        initial, drift, arm_ids = {}, {}, {}
        arm_joints = set(robot.arms["arm"].joints)
        for name in (uncompensated.name, compensated.name):
            ir = world.asset_ir(name)
            initial[name] = host(world.state()[name][fields.JOINT_POS]).copy()
            drift[name] = 0.
            indices = {j.name: i for i, j in enumerate(ir.movable_joints)}
            position = [a.joint for a in ir.actuators if a.kind == "position"]
            assert arm_joints <= set(position)
            arm_ids[name] = [indices[j] for j in robot.arms["arm"].joints]
            world.set_actuator_targets(name, "position", initial[name][:, [indices[j] for j in position]])
        ticks = round(.2 / world.world_timestep)
        record_property("hold_ticks", ticks)
        record_property("tick_s", world.world_timestep)
        for _ in range(ticks):
            world.step()
            state = world.state()
            for name, q0 in initial.items():
                ids = arm_ids[name]
                error = abs(host(state[name][fields.JOINT_POS])[:, ids] - q0[:, ids]).max()
                assert np.isfinite(error), f"Nonfinite joint positions for {name}"
                drift[name] = max(drift[name], float(error))
        for name, radians in drift.items():
            record_property(f"{name}_max_arm_drift_rad", radians)
        assert drift["uncompensated"] > 1e-4, drift
        assert drift["compensated"] < .2 * drift["uncompensated"], drift


def test_latency_after_gripper_mapping():
    pytest.importorskip('mujoco')
    from unienv_sim.conformance.scenes import asset
    from unienv_sim.nodes import CommandLatency
    from unienv_sim_collection.embodiments import EEFS, EefControl

    # Two scalar drives, one as an arm and one as a gripper. No downloads.
    robot = Asset(replace(asset('arm.xml').ir, frames=(Frame('tool', 'lower', Pose()),)))
    grip = replace(EEFS['umi_gripper'].gripper, joints=('elbow',), scale=(.3,), offset=(.1,), open=-1., close=1.)
    emb = Embodiment('bot', robot, {'arm': ArmControl(('shoulder',))},
                      {'arm': EefControl(gripper=grip)}, {'arm': 'tool'})
    world = make_world(SceneSpec(.02), physics='mujoco')
    handle = emb.attach(world, keyframe=None)
    latency = CommandLatency(world, handle.entity, {'arms': 0., 'hands': .02}, embodiment=handle.embodiment)
    with make_env(world, [*handle.nodes(action='joint', observe=()), latency]) as env:
        env.reset()
        before = world.state()['bot'][fields.ACTUATOR_TARGET_POS].copy()
        for gripper in (1., 0.):
            env.step({'bot_gripper': np.array([[gripper]], np.float32), 'bot_arm': np.array([[.2]], np.float32)})
            targets = world.state()['bot'][fields.ACTUATOR_TARGET_POS]
            np.testing.assert_allclose(targets, [[before[0, 0] if gripper else .4, .2]])
