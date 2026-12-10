"""B7: original Marvin FK, hierarchical TCP ownership, bilateral IK and rendering."""
from contextlib import closing
from dataclasses import replace
import json
import os
from pathlib import Path

import numpy as np
import pytest

from unienv_sim import Asset, CameraSpec, DistantLight, Intrinsics, Lighting, ObjectSpec, Pose, SceneSpec, make_world
from unienv_sim.assets._kinematics import matrix, quaternion
from unienv_sim.assets.composition import Mount, eligible_pairs
from unienv_sim.assets.ir import Frame
from unienv_sim.assets._loaded_model import array
from unienv_sim.conformance.scenes import host, initialize
from unienv_sim.controllers import EEFPoseController
from unienv_sim.scene import PhysicsSpec
from unienv_sim.state import fields as f
from unienv_sim.state.kinematics import link_pose_map
from unienv_sim_assets import resolve
from unienv_sim_collection.embodiments import Embodiment, assemble, marvin_ccs_696
from unienv_sim_collection.stage_marvin_ccs_696 import DUAL, STAND, VERSION

_ROUTES = {"mujoco": "mujoco.filament", "mjwarp": "mjwarp.raytrace", "mjx": "mujoco.filament",
           "genesis": "genesis.raster", "isaaclab": "isaaclab.rtx", "isaaclab-newton": "isaaclab-newton.warp",
           "ovphysx": "ovphysx.ovrtx"}
_SIDES = ("left", "right")


def _prepare(backend, device):
    if backend in {"isaaclab", "isaaclab-newton", "ovphysx"}:
        from unienv_sim_isaaclab._runtime import prepare_kit_assets, prepare_newton_assets, prepare_ovphysx_assets

        if backend == "isaaclab":
            prepare_kit_assets(device=device)
        else:
            prepare_newton_assets()
            if backend == "ovphysx":
                prepare_ovphysx_assets()


def _matrix_poses(root, frames, poses):
    return {f.name: root @ matrix(poses[f.link]) @ matrix(f.origin) for f in frames}


def _native_poses(world, entity):
    state = world.state()[entity]
    names, ids = world.index[entity].body_names, world.index[entity].native_body_ids
    if f.BODY_POSE in state:
        poses = host(state[f.BODY_POSE])[0]
    else:
        world.native.forward()
        poses = array(world.native_assets[entity].data.body_link_pose_w)[0, list(ids)][:, [0, 1, 2, 6, 3, 4, 5]]
    return {name: Pose(tuple(pose[:3]), tuple(pose[3:])) for name, pose in zip(names, poses)}


def _nested_and_flat(body, hand):
    c = body.composition
    stations, flat_mounts = dict(c.parts), list(c.mounts)
    frames = dict(c.interface.frames)
    flat_parts = dict(c.parts)
    hand_flange = hand.interface.frames["tcp"]
    for side, prefix in zip(_SIDES, ("left_", "right_")):
        arm = c.parts[side]
        # Two unsided stations mounted at child_left / child_right. Outermost
        # re-exports intentionally move both TCPs away from the leaf origins.
        stations[side] = assemble(arm, hand).asset
        flat_parts[side + "_hand"] = hand
        flat_mounts.append(Mount(side + "_hand", side, "flange", prefix=prefix + "g_"))
        frames[side + "_tcp"] = Frame(side + "_tcp", prefix + "g_" + hand_flange.link,
                                      Pose((.0, .0, .02), hand_flange.origin.quat))
    interface = replace(c.interface, frames=frames)
    nested = Asset.compose(replace(c, parts=stations, interface=interface), name="nested", overrides=body.overrides)
    # A flat recipe contains the same mount joints but no station composites.
    flat = Asset.compose(replace(c, parts=flat_parts, mounts=tuple(flat_mounts), interface=interface), name="flat",
                         overrides=body.overrides)
    return nested, flat


@pytest.mark.b7
def test_marvin_ccs_696_dual(collection_backend, monkeypatch, record_property):
    if not (staged := os.environ.get("UNIENV_SIM_MARVIN_CCS_696_LIBRARY")):
        pytest.skip("set UNIENV_SIM_MARVIN_CCS_696_LIBRARY to the verified NC Marvin stage with ALOHA for the mixed-side fixture")
    monkeypatch.setenv("UNIENV_SIM_ASSETS_LOCAL", staged)
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    backend = collection_backend
    device = None if backend == "mujoco" else "cuda:0"
    _prepare(backend, device)
    ref = f"local://{DUAL}@{VERSION}"
    assert resolve(ref).tier == "nc"
    body = Asset.load(ref)
    assert body.composition.root == "base" and set(body.composition.parts) == {"base", "left", "right"}
    for side in _SIDES:
        home = body.composition.parts[side].ir.keyframes["home"]
        assert home == {name.removeprefix(side + "_"): value for name, value in body.ir.keyframes["home"].items()
                        if name.startswith(side + "_")}
    # The centre block owns no shoulder. Each shell attaches to its own
    # fixed mount, and restores the supplier's base/Link1 exclusion there.
    base = body.composition.parts["base"].ir
    assert {Path(g.geometry.path).stem for l in base.links for g in l.collisions} == {"BASE_696"}
    for side in _SIDES:
        label = side[0].upper()
        arm = body.composition.parts[side].ir
        mount, link1 = f"{side}_arm_mount", f"Link1_{label}"
        assert any(set(p) == {mount, link1} for p in arm.collision_filter.exclude_pairs)
        assert {Path(g.geometry.path).stem for g in next(l for l in arm.links if l.name == mount).collisions} == {f"Base_{label}"}
        other = "right" if side == "left" else "left"
        assembled_excludes = {frozenset(p) for p in body.ir.collision_filter.exclude_pairs}
        assert all(frozenset((fixed, f"{side}_{link1}")) in assembled_excludes
                   for fixed in ("base", f"{side}_{mount}", f"{other}_{other}_arm_mount"))
    stand = ObjectSpec("marvin_ccs_696_stand", f"local://{STAND}@{VERSION}", fixed=True)
    hand = Asset.load("local://robots/parts/eefs/aloha_gripper@0.1.0")
    bare = marvin_ccs_696(left=None, right=None)
    assert bare.frames == {"left": "flange_left", "right": "flange_right"}
    mixed = marvin_ccs_696(left="aloha_gripper", right=None)
    assert mixed.frames == {"left": "left_tcp", "right": "flange_right"} and set(mixed.arms) == set(_SIDES)
    nested, flat = _nested_and_flat(body, hand)
    nested_emb = Embodiment.from_assembled(nested)
    assert nested_emb.frames == {"left": "left_tcp", "right": "right_tcp"}
    assert all(nested_emb.eefs[side].gripper.joints[0].startswith(side + "_g_") for side in _SIDES)
    joint_names = tuple(j.name for j in body.ir.movable_joints)
    golden = json.loads(Path(__file__).with_name("data").joinpath("marvin_ccs_696-fk.json").read_text())
    bare_frames = tuple(body.interface.frames[f"flange_{side}"] for side in _SIDES)
    for label, row in golden.items():
        arm_q = dict(zip(joint_names, row["q"]))
        bare_fk = _matrix_poses(np.eye(4), bare_frames, link_pose_map(body.ir, arm_q))
        for side in _SIDES:
            np.testing.assert_allclose(bare_fk[f"flange_{side}"], row[side], atol=3e-6)
        assert eligible_pairs(nested.ir) == eligible_pairs(flat.ir)
        n = link_pose_map(nested.ir, {**nested.ir.keyframes["home"], **arm_q})
        m = link_pose_map(flat.ir, {**flat.ir.keyframes["home"], **arm_q})
        assert n.keys() == m.keys()
        for key in n:
            np.testing.assert_allclose(matrix(n[key]), matrix(m[key]), atol=1e-9)
    assert nested.ir.keyframes == flat.ir.keyframes
    assert {a.name: a for a in nested.ir.actuators} == {a.name: a for a in flat.ir.actuators}
    per_arm = [(2000., 200.)] * 2 + [(1600., 160.)] * 2 + [(800., 80.)] * 3
    expected_gains = dict(zip(joint_names, per_arm * 2, strict=True))
    for ir in (body.ir, nested.ir):
        assert {a.joint: (a.kp, a.kd) for a in ir.actuators if a.joint in expected_gains} == expected_gains

    xyz = np.array([1.4, .85, .68])
    z = np.array([0., 0., -.25]) - xyz
    z /= np.linalg.norm(z)
    x = np.cross(z, [0., 0., 1.])
    x /= np.linalg.norm(x)
    y = np.cross(z, x)
    camera = CameraSpec("main", (320, 256), Intrinsics(235, 235, 160, 128),
                        Pose(tuple(xyz), quaternion(np.stack((x, y, z), axis=1))),
                        outputs=dict.fromkeys(("rgb", "depth", "seg_link"), _ROUTES[backend]))
    # Exercise a normally lit scene with a key directed into the visible
    # faces, and collect colour evidence at both audited configurations.
    key_light = Pose(quat=quaternion(np.stack((x, -y, -z), axis=1)))
    lighting = Lighting(lights=[DistantLight("key", pose=key_light, illuminance=1600.)])
    scene = SceneSpec(.02, objects=[stand], cameras=[camera], lighting=lighting, physics=PhysicsSpec(gravity=(0., 0., 0.)))
    with closing(make_world(scene, physics=backend, device=device, seed=0)) as world:
        entity = nested_emb.attach(world).entity
        initialize(world, seed=0)
        handle = world.physics_assets[entity]
        if backend == "mujoco":
            model = world.native_model(0)
            part = world._part_at(entity, 0)
            gains = {}
            for drive in nested.ir.actuators:
                if drive.joint not in expected_gains:
                    continue
                aid = model.actuator(part.prefix + drive.name).id
                gains[drive.joint] = (model.actuator_gainprm[aid, 0], -model.actuator_biasprm[aid, 2])
            assert gains == expected_gains
            record_property("native_arm_gains", {joint: list(map(float, pair)) for joint, pair in gains.items()})
        pipeline = world.render_pipeline
        home_image = pipeline.render([camera.name])[camera.name]
        home_rgb_max = int(host(home_image["rgb"]).max())
        record_property("home_rgb_max", home_rgb_max)
        record_property("realization", handle.composition.realization)
        record_property("reason", handle.composition.reason)
        tcp = tuple(nested.interface.frames[f"{side}_tcp"] for side in _SIDES)
        control = EEFPoseController(world, "both", entity, tcp, joint_names,
                                    mode="absolute", rotation="quat_wxyz", solver="portable")
        control.after_reload()
        native = _matrix_poses(np.eye(4), bare_frames, _native_poses(world, entity))
        fk_error = max(float(np.max(np.abs(native[f"flange_{side}"] - golden["home"][side]))) for side in _SIDES)
        assert fk_error < 1e-4
        record_property("native_home_max_matrix_error", fk_error)
        q = dict(zip(joint_names, golden["articulated"]["q"]))
        poses = link_pose_map(nested.ir, {**nested.ir.keyframes["home"], **q})
        goals = _matrix_poses(np.eye(4), tcp, poses)
        action = [item for goal in goals.values() for item in (*goal[:3, 3], *quaternion(goal[:3, :3]))]
        control.set_next_action([action])
        control.pre_environment_step(world.world_timestep)
        info = control.get_info()
        assert not host(info["unreachable"]).any(), {key: host(value) for key, value in info.items()}
        record_property("ik_position_m", host(info["position_error"])[0].tolist())
        record_property("ik_rotation_rad", host(info["rotation_error"])[0].tolist())

        # Render the baked native scene at the second audited configuration.
        # A solve tests the command at q, not convergence under contact/dynamics.
        all_q = {**nested.ir.keyframes["home"], **q}
        q_native = [[all_q[j.name] for j in nested.ir.movable_joints]]
        world.write_state({entity: {f.JOINT_POS: np.asarray(q_native)}})
        native = _matrix_poses(np.eye(4), tcp, _native_poses(world, entity))
        # Compare the two live TCP surfaces and orientations, not only link origins.
        tcp_error = max(float(np.max(np.abs(native[frame.name] - goals[frame.name]))) for frame in tcp)
        assert tcp_error < 1e-4
        record_property("native_tcp_max_matrix_error", tcp_error)
        variants = dict(pipeline._routed_visual_assets())
        render_asset = variants[_ROUTES[backend]][entity]
        leaves = list(render_asset.composition.leaves())
        # The audited MJCF model names are unchanged; identify the leaves
        # by their slots in the nested assembly, not the asset package ID.
        sources = [part.source_key for slot, part in leaves if slot in {"base", "left/body", "right/body"}]
        assert sources == ["*:render"] * 3
        assert eligible_pairs(render_asset.ir) == eligible_pairs(nested.ir)
        record_property("marvin_ccs_696_render_keys", sources)
        frame = pipeline.render([camera.name])[camera.name]
        seg, depth, rgb = (host(frame[k])[0] for k in ("seg_link", "depth", "rgb"))
        labels = pipeline.segmentation_labels(camera.name, "link")
        seen = {labels[i].partition("/")[2] for i in np.unique(seg) if i > 0}
        for stem in ("base", "left_Link", "right_Link"):
            assert any(label.startswith(stem) for label in seen), seen
        assert any(labels[i].startswith("marvin_ccs_696_stand/") for i in np.unique(seg) if i > 0)
        # Separate raster passes can disagree on silhouette edge pixels. Check
        # the co-registered interior and record the full overlap fraction.
        overlap = np.isfinite(depth[seg > 0]).mean()
        rgb_max = int(rgb[seg > 0].max())
        record_property("segmented_depth_overlap", float(overlap))
        record_property("foreground_rgb_max", rgb_max)
        assert overlap > .95 and rgb_max > 0, (overlap, rgb_max, home_rgb_max)
        record_property("render_links", sorted(seen))
        record_property("render_foreground_pixels", int((seg > 0).sum()))
