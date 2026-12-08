"""Tests limited to the MuJoCo representation; portable tests live in the kit."""

import numpy as np
import pytest
from unienv_sim import (
    ObjectSlot,
    ObjectSpec,
    PhysicsSpec,
    Pose,
    SceneSpec,
    make_env,
    make_world,
)
from unienv_sim.conformance.scenes import arm_scene, asset, initialize
from unienv_sim.plugins import resolve_component
from unienv_sim.state import fields as f
from unienv_sim_mujoco.model import mj


def test_actuator_gear_converts_physical_gains_and_targets():
    world = initialize(make_world(arm_scene(), physics="mujoco", num_envs=2))
    try:
        world.write_state({"arm": {f.JOINT_POS: [[0, -.12]], f.JOINT_VEL: [[0, .35]]}}, [False, True])
        world.set_actuator_targets("arm", "position", [[.24]], actuator_ids=[0], mask=[False, True])
        with pytest.warns(RuntimeWarning, match="switches to per-row MjData stepping"):
            model, (a, b) = world.native
        assert world.native_batch is None
        assert world.native_model(0) is world.native_model(1) is model
        aid = model.actuator("__entity0:bend").id
        jid = world.index["arm"].native_joint_ids[1]
        assert b.ctrl[aid] == pytest.approx(.48)  # gear times target in radians
        assert a.ctrl[aid] != b.ctrl[aid]
        mj.mj_forward(model, b)
        assert b.qfrc_actuator[model.jnt_dofadr[jid]] == pytest.approx(56*(.24+.12)-6*.35, abs=2e-6)
    finally:
        world.close()


def test_slot_parking_is_row_scoped_immobile_and_collision_free():
    box = asset("box.urdf")
    scene = SceneSpec(.02, objects=[ObjectSpec("floor", asset("floor.xml"), fixed=True)],
        slots=[ObjectSlot("slot", [ObjectSpec("a", box), ObjectSpec("b", box)],
                          mode="park", p=[1, 0], pose=Pose((0, 0, .13)))])
    world = initialize(make_world(scene, physics="mujoco", num_envs=2))
    try:
        world.write_state({"slot": {f.SLOT_CHOICE: [1]}}, [False, True])
        model, data = world.native
        parts = world._slots["slot"]
        initial_masks = model.geom_contype.copy()
        saved_parked = np.stack([data[row].qpos[parts[1-row].qroot:parts[1-row].qroot+7] for row in range(2)])
        assert np.linalg.norm(saved_parked[0, :3] - saved_parked[1, :3]) >= 1e6
        for row, sim in enumerate(data):
            hidden = parts[1-row]
            private = world.native_model(row)
            assert not private.geom_contype[hidden.gids].any()
            assert not private.geom_conaffinity[hidden.gids].any()
            assert private.geom_contype[parts[row].gids].any()
            # Put the parked variant on top of the active one and the floor:
            # no collision even when geometric spacing is removed.
            sl = slice(hidden.qroot, hidden.qroot+7)
            sim.qpos[sl] = (0., 0., .04, 1., 0., 0., 0.)
            mj.mj_forward(private, sim)
            assert not np.isin(sim.contact.geom, hidden.gids).any()
            sim.qpos[sl] = saved_parked[row]
            np.testing.assert_array_equal(model.geom_contype, initial_masks)
        for _ in range(190):
            world.step()
        for row, sim in enumerate(data):
            p = parts[1-row]
            np.testing.assert_array_equal(sim.qpos[p.qroot:p.qroot+7], saved_parked[row])
            np.testing.assert_array_equal(sim.qvel[p.vroot:p.vroot+6], 0.)
            assert not np.isin(sim.contact.geom, p.gids).any()
            assert len(sim.contact) > 0
        assert world.capabilities.per_env_collision_toggle
    finally:
        world.close()


def test_contact_force_sign_and_world_frame_on_tilted_plane():
    theta = .45
    quat = (np.cos(theta/2), np.sin(theta/2), 0, 0)
    normal = np.array([0., -np.sin(theta), np.cos(theta)])
    scene = SceneSpec(.02, physics=PhysicsSpec(gravity=tuple(-9.81 * normal)),
        objects=[ObjectSpec("floor", asset("floor.xml"), pose=Pose(quat=quat), fixed=True),
                 ObjectSpec("box", asset("box.urdf"), pose=Pose(tuple(.12*normal), quat))])
    world = make_world(scene, physics="mujoco")
    contact = resolve_component("mujoco", "Contact")
    box = contact(world, "box_touch", "box", native_force=True)
    plane = contact(world, "plane_touch", "floor", native_force=True)
    env = make_env(world, [box, plane])
    try:
        env.reset()
        assert box._dense and plane._dense
        assert np.isnan(box.get_observation()["net_force"]).all()
        for _ in range(240):
            world.step()
        force = box.get_observation()["net_force"][0, 0]
        np.testing.assert_allclose(force, 2*9.81*normal, atol=.05)
        np.testing.assert_allclose(plane.get_observation()["net_force"][0, 0], -force, atol=1e-6)
        assert world.native_state()[f.NATIVE]["mujoco"]["contact_force"].shape == (1, 0, 3)
        late = contact(world, "late", "box")
        late.after_reload()
        assert late._dense is None
        np.testing.assert_allclose(late.get_observation()["net_force"][0, 0], force, atol=1e-6)
        saved = world.native_state()
        world.step()
        world.write_native_state(saved)
        np.testing.assert_allclose(late.get_observation()["net_force"][0, 0], force, atol=1e-6)
    finally:
        env.close()


def test_batched_properties_scale_inertia_without_private_models():
    from unienv_sim import Uniform
    from unienv_sim.conformance.scenes import contact_scene

    scene = contact_scene()
    world = initialize(make_world(scene, physics="mujoco", num_envs=3))
    try:
        base = world.native_model(0)
        batch = world.native_batch
        assert batch.expanded("body_mass") is None
        properties = resolve_component("mujoco", "BodyProperties")(world, "properties")
        bid = world.index["box"].native_body_ids[0]
        inertia = base.body_inertia[bid].copy()
        properties.set("box", "mass", [[5.]], [False, True, False])
        private, data = world.native_snapshot(1)
        assert world.native_batch is batch
        np.testing.assert_array_equal(batch.expanded("body_mass")[:, bid], [2., 5., 2.])
        data.qpos[:] = 100
        assert not np.any(batch.bind("qpos")[1] == 100)
        assert private.body_mass[bid] == 5. and base.body_mass[bid] == 2.
        np.testing.assert_allclose(private.body_inertia[bid], inertia * 2.5)
        vroot = world._ordinary["box"].vroot
        world.native_batch.qfrc_applied[:, vroot] = 2.
        dt = world.step()
        np.testing.assert_allclose(world.state()["box"][f.ROOT_TWIST][:,0], 2. * dt / np.array([2.,5.,2.]))
        properties.set("box", "friction", [[.22]], [False, True, False])
        assert world.native_batch is batch
        properties.set("box", "mass", [[3.], [3.], [3.]])
        np.testing.assert_allclose(properties.get("box", "mass"), 3.)
        np.testing.assert_allclose(world.native_model(1).body_inertia[bid], inertia * 1.5)
        np.testing.assert_allclose(private.body_inertia[bid], inertia * 2.5)
    finally:
        world.close()
    scene.objects[1].mass = Uniform(1., 4.)
    other = initialize(make_world(scene, physics="mujoco", num_envs=3), seed=5)
    try:
        props = resolve_component("mujoco", "BodyProperties")(other, "props")
        before = props.get("box", "mass")[:,0]
        assert len(set(before)) == 3
        other.reset(mask=[True, False, True], seed=12)
        after = props.get("box", "mass")[:,0]
        np.testing.assert_allclose(after, other.sampled_scene().values["box"]["mass"], rtol=1e-14)
        assert before[1] == after[1] and before[0] != after[0] and before[2] != after[2]
    finally:
        other.close()


def test_native_fixed_tendon_actuator_uses_canonical_position_target(tmp_path):
    from unienv_sim import Asset

    path = tmp_path / "gripper.xml"
    path.write_text('''<mujoco><worldbody>
      <body name="leader"><joint name="lead" type="slide"/><geom size=".05" mass=".1"/></body>
      <body name="follower"><joint name="follow" type="slide"/><geom size=".05" mass=".1"/></body>
      </worldbody><tendon><fixed name="pair"><joint joint="lead" coef="2"/>
      <joint joint="follow" coef="1"/></fixed></tendon>
      <equality><joint joint1="follow" joint2="lead" polycoef=".1 .5 0 0 0"/></equality>
      <actuator><general name="close" tendon="pair" gainprm=".25" biastype="affine"
      biasprm="0 -10 -2"/></actuator></mujoco>''')
    gripper = Asset.load({"*": path, "mujoco": path})
    world = make_world(SceneSpec(.02, objects=[ObjectSpec("gripper", gripper, fixed=True)]), physics="mujoco")
    try:
        initialize(world)
        model, data = world.native
        assert model.actuator_trntype[0] == int(mj.mjtTrn.mjTRN_TENDON)
        world.set_actuator_targets("gripper", "position", [[.02]])
        assert data[0].ctrl[0] == pytest.approx(.02 * 2.5 * 10 / .25)
    finally:
        world.close()


def test_single_row_park_properties_survive_reset_and_masked_reload():
    from unienv_sim import Uniform

    props = dict(friction=Uniform(.3, 1.), restitution=Uniform(.1, .5))
    scene = SceneSpec(.02, slots=[ObjectSlot("s", [ObjectSpec("a", asset("box.urdf"), **props),
                                                   ObjectSpec("b", asset("box.xml"), **props)],
                                           mode="park", p=[1, 0], pose=Pose((0, 0, .3)))])
    world = initialize(make_world(scene, physics="mujoco", num_envs=1, seed=5))
    try:
        for reload in (False, True):
            world.reset(seed=10 + reload, reload=reload, mask=np.array([True]))
            sampled = world.sampled_scene().values["s"]["choices"]
            for choice, part in zip(("a", "b"), world._slots["s"]):
                effective = world.native_model(0)
                values = sampled[choice]
                gids = part.gids[world._base_collision["geom_contype"][part.gids] != 0]
                assert len(gids)
                np.testing.assert_allclose(effective.geom_friction[gids, 0], values["friction"][0])
                mapped = effective.geom_solref[gids, 1]
                np.testing.assert_allclose(-mapped * effective.opt.timestep - 1., values["restitution"][0])
                np.testing.assert_allclose(effective.geom_solimp[gids, 0], .995)
            assert not effective.geom_contype[world._slots["s"][1].gids].any()
    finally:
        world.close()


def test_unparking_after_mass_randomization_restores_floor_contact():
    from unienv_sim import Uniform

    scene = SceneSpec(.02, objects=[ObjectSpec("floor", asset("floor.xml"), fixed=True)],
                      slots=[ObjectSlot("s", [ObjectSpec("a", asset("box.urdf"), mass=Uniform(1., 3.)),
                                               ObjectSpec("b", asset("box.xml"), mass=Uniform(.3, 1.))],
                                        mode="park", p=[1, 0], pose=Pose((0, 0, .3)))])
    world = initialize(make_world(scene, physics="mujoco", num_envs=3, seed=5))
    try:
        world.reset(seed=8)  # recompute mass constants while choice b is parked
        hidden = world._slots["s"][1]
        bids = world._host.geom_bodyid[hidden.gids]
        assert not world.native_model(1).body_contype[bids].any()
        world.write_state({"s": {f.SLOT_CHOICE: [1]}}, [False, True, False])
        model = world.native_model(1)
        assert model.body_contype[bids].any() and model.body_conaffinity[bids].any()
        assert not world.native_model(0).body_contype[bids].any()
        for _ in range(round(1.5 / world.world_timestep)):
            world.step()
        assert np.all(world.state()["s"][f.ROOT_POSE][:, 2] > 0.03)
    finally:
        world.close()


def test_legacy_native_shares_both_unedited_and_equal_models_until_write():
    from unienv_sim.conformance.scenes import contact_scene

    world = initialize(make_world(contact_scene(), physics="mujoco", num_envs=6))
    try:
        props = resolve_component("mujoco", "BodyProperties")(world, "properties")
        props.set("box", "mass", [[5.], [5.]], [False, True, False, False, True, False])
        with pytest.warns(RuntimeWarning, match="switches to per-row"):
            base, _ = world.native
        assert world.native_model(0) is world.native_model(2) is world.native_model(3) is world.native_model(5) is base
        assert world.native_model(1) is world.native_model(4) is not base
        props.set("box", "mass", [[8.]], [False, False, False, False, True, False])
        np.testing.assert_array_equal(props.get("box", "mass")[:, 0], [2, 5, 2, 2, 8, 2])
        assert world.native_model(4) is not world.native_model(1)
    finally:
        world.close()


def test_native_snapshot_refreshes_poses_on_contact_path_without_losing_batch():
    from unienv_sim.conformance.scenes import contact_scene

    scene = contact_scene()
    world = initialize(make_world(scene, physics="mujoco", num_envs=2))
    try:
        world._enable_contacts()
        box = world._ordinary["box"]
        world.write_state({"box": {f.ROOT_TWIST: np.tile([1., 0, 0, 0, 0, 0], (2, 1))}})
        world.step()
        batch = world.native_batch
        model, data = world.native_snapshot(1)
        np.testing.assert_allclose(data.xpos[box.root], data.qpos[box.qroot:box.qroot + 3], rtol=0, atol=1e-12)
        np.testing.assert_array_equal(data.qacc_warmstart, batch.bind("qacc_warmstart")[1])
        assert world.native_batch is batch
    finally:
        world.close()


def test_legacy_native_keeps_models_installed_through_the_native_batch_handle():
    world = initialize(make_world(arm_scene(), physics="mujoco", num_envs=2))
    try:
        base, different = world.native_model(0), world.native_model(1)
        different.opt.gravity[:] = (0., 0., -3.)
        world.native_batch.set_models((base, different))
        with pytest.warns(RuntimeWarning, match="switches to per-row"):
            world.native
        assert world.native_model(0) is base
        assert world.native_model(1) is different
    finally:
        world.close()


@pytest.mark.parametrize("num_envs", [1, 3], ids=["single", "legacy-native"])
def test_live_mass_edit_refreshes_constants_and_contact_trajectory(num_envs):
    from copy import copy

    from unienv_sim.conformance.scenes import contact_scene

    world = initialize(make_world(contact_scene(), physics="mujoco", num_envs=num_envs, seed=91))
    try:
        if num_envs > 1:
            with pytest.warns(RuntimeWarning, match="switches to per-row MjData"):
                _, live = world.native
        else:
            _, live = world.native
        assert world.native_batch is None
        props = resolve_component("mujoco", "BodyProperties")(world, "properties")
        original = world.native_model(0).dof_invweight0.copy()
        mask = np.arange(num_envs) == 0
        props.set("box", "mass", [[2.45]], mask=mask)
        model, data = world.native_model(0), live[0]
        reference = copy(model)
        # This is the original live-row contract: refresh MjModel constants
        # with separate scratch data, without mutating the live integration state.
        mj.mj_setConst(reference, mj.MjData(reference))
        for name in ("dof_invweight0", "body_invweight0", "body_subtreemass", "dof_M0"):
            np.testing.assert_array_equal(getattr(model, name), getattr(reference, name))
        assert np.any(model.dof_invweight0 != original)
        if num_envs > 1:
            np.testing.assert_array_equal(world.native_model(1).dof_invweight0, original)
        expected = copy(data)
        touched_floor = False
        for _ in range(250):
            mj.mj_step(reference, expected)
            world.step()
            np.testing.assert_array_equal(data.qpos, expected.qpos)
            np.testing.assert_array_equal(data.qvel, expected.qvel)
            touched_floor |= bool(data.ncon)
        assert touched_floor
    finally:
        world.close()


def test_attached_mesh_fit_preserves_child_compiler_and_frame(tmp_path):
    from unienv_sim import Asset

    (tmp_path / 'pyr.obj').write_text('v .3 .4 .7\nv 2 .4 .7\nv .3 1.1 .7\nv .6 .55 1.2\n'
                                     'f 1 3 2\nf 1 2 4\nf 2 3 4\nf 3 1 4\n')
    path = tmp_path / 'fit.xml'
    path.write_text('''<mujoco><compiler fitaabb="true"/>
      <asset><mesh name="p" file="pyr.obj"/></asset>
      <worldbody><body name="base"><frame pos=".2 .3 .4" euler="0 0 24">
        <frame pos=".1 0 0" euler="13 0 0"><geom name="fitted" type="box" mesh="p"/></frame>
      </frame></body></worldbody></mujoco>''')
    expected = mj.MjModel.from_xml_path(str(path)).geom('fitted')
    scene = SceneSpec(.01, objects=[ObjectSpec('asset', Asset.load({'mujoco': path, '*': path}), fixed=True)])
    world = initialize(make_world(scene, physics='mujoco', render=False))
    try:
        assert world.roles == frozenset({'physics'})
        got = world.native_model(0).geom('__entity0:fitted')
        np.testing.assert_allclose(got.size, expected.size, atol=1e-12)
        np.testing.assert_allclose(got.pos, expected.pos, atol=1e-12)
        assert abs(got.quat @ expected.quat) == pytest.approx(1.)
    finally:
        world.close()


@pytest.mark.parametrize('vertices', [6, 11])
@pytest.mark.parametrize('axial', [10., 40.])
@pytest.mark.parametrize('backend', ['mujoco', 'mjwarp'])
def test_rod_axial_stiffness_under_distributed_load(vertices, axial, backend):
    from unienv_sim import Attachment, DeformableMaterial, DeformableSpec, Rod
    from unienv_sim.assets import Asset, AssetIR, Link

    length, radius, density = .50, .008, 1000.
    mount = ObjectSpec('mount', Asset(AssetIR('mount', 'base', (Link('base'),))), fixed=True)
    rod = DeformableSpec('rod', 'rod', Rod(length, vertices),
        DeformableMaterial(radius=radius, density=density, stretch_stiffness=axial),
        Pose(quat=(2**-.5, 0, 2**-.5, 0)), attachments=[Attachment([0], 'mount', 'base')])
    if backend == 'mjwarp' and not __import__('os').environ.get('UNIENV_TEST_MJWARP_GPU'):
        pytest.skip('set UNIENV_TEST_MJWARP_GPU to run the CUDA calibration')
    world = initialize(make_world(SceneSpec(.001, objects=[mount], deformables=[rod]), physics=backend))
    try:
        for _ in range(6500):
            world.step()
        from unienv_sim.conformance.scenes import host

        points = host(world.state()['rod'][f.VERTEX_POS][0])
        lengths = np.linalg.norm(np.diff(points, axis=0), axis=1)
        delta = sum(lengths) - length
        # A vertical uniform rod fixed at one end has force decreasing linearly
        # to zero at its free end: integral (rho*A*g*(L-x)/EA) dx.
        reference = density * np.pi * radius**2 * 9.81 * length**2 / (2 * axial)
        assert delta == pytest.approx(reference, rel=.26, abs=.0005), (vertices, axial, delta, reference)
    finally:
        world.close()


def test_embedded_mocap_refuses_with_typed_decision(tmp_path):
    from unienv_sim import Asset
    from unienv_sim.scene.alternatives import SelectionError

    path = tmp_path / 'mocap.xml'
    path.write_text('<mujoco><worldbody><body name="target" mocap="true">'
                    '<geom type="sphere" size=".1"/></body></worldbody></mujoco>')
    scene = SceneSpec(.01, objects=[ObjectSpec('asset', Asset.load({'mujoco': path, '*': path}), fixed=True)])
    world = make_world(scene, physics='mujoco', render=False)
    try:
        with pytest.raises(SelectionError) as error:
            world.freeze_scene()
        item, = error.value.items
        assert item.rule_id == 'asset.mocap.unsupported' and item.category == 'refused'
    finally:
        world.close()


def test_attach_physics_rejects_mocap_without_plan(tmp_path):
    from types import SimpleNamespace

    import mujoco as mj
    from unienv_sim.scene.alternatives import SelectionError
    from unienv_sim_mujoco.model import attach_physics

    path = tmp_path / "mocap.xml"
    path.write_text('<mujoco><worldbody><body name="target" mocap="true">'
                    '<geom type="sphere" size=".1"/></body></worldbody></mujoco>')
    parent = mj.MjSpec()
    part = SimpleNamespace(key="asset")
    with pytest.raises(SelectionError) as caught:
        attach_physics(parent, path, part, (0., 0., 0., 1., 0., 0., 0.),
                       SimpleNamespace(source_path=path), backend="mujoco")
    item, = caught.value.items
    assert (item.rule_id, item.category, item.subject) == ("asset.mocap.unsupported", "refused", "target")
    assert len(parent.bodies) == 1  # Never mutate the destination spec.


def test_explicit_pair_with_two_parked_endpoints_is_masked_per_world(tmp_path):
    from unienv_sim import NativeElement

    ball = tmp_path / 'ball.xml'
    ball.write_text('<mujoco><worldbody><geom name="collider" size=".1" '
                    'contype="0" conaffinity="0" mass="1"/></worldbody></mujoco>')

    def pair(ctx, _):
        return ctx.builder.add_pair(name='authored', geomname1='__entity0:collider',
                                   geomname2='__entity2:collider', margin=.01)

    slots = [ObjectSlot(name, [ObjectSpec(c, str(ball)) for c in ('hit', 'other')],
                        mode='park', p=[1, 0], pose=Pose((0, 0, z)))
             for name, z in [('low', 0.), ('high', .18)]]
    scene = SceneSpec(.002, slots=slots, native_elements=[NativeElement('pair', 'mujoco', 'pair', callback=pair)])
    world = initialize(make_world(scene, physics='mujoco', num_envs=3))
    try:
        world.write_state({'low': {f.SLOT_CHOICE: [1]}}, [False, True, False])
        world.write_state({'high': {f.SLOT_CHOICE: [1]}}, [False, False, True])
        active = [True, False, False]
        for row, on in enumerate(active):
            model, data = world.native_snapshot(row)
            assert (model.pair_margin[0] > 0.) == on
            for name, pos in [('low', (0., 0., 0.)), ('high', (0., 0., .18))]:
                # Co-locate even the parked choice to test the filter, not the distance.
                a = world._slots[name][0].qroot
                data.qpos[a:a+7] = (*pos, 1., 0., 0., 0.)
            mj.mj_forward(model, data)
            assert bool(data.nefc) == on
        world.write_state({'low': {f.SLOT_CHOICE: [0]}, 'high': {f.SLOT_CHOICE: [1]}}, [False, True, False])
        assert world.native_snapshot(1)[0].pair_margin[0] < 0.
        world.write_state({'high': {f.SLOT_CHOICE: [0]}}, [False, True, False])
        assert world.native_snapshot(1)[0].pair_margin[0] == pytest.approx(.01)
    finally:
        world.close()
