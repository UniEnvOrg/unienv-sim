"""Regression probes for Genesis's portable state and camera contracts."""
from dataclasses import replace
from functools import partial

import numpy as np
import pytest
from genesis_test_helpers import box_link
from unienv_sim import (
    Asset,
    CameraSpec,
    HostConfig,
    Intrinsics,
    ObjectSlot,
    ObjectSpec,
    Pose,
    SceneSpec,
    Uniform,
    make_world,
)
from unienv_sim.assets import (
    AssetIR,
    Box,
    CollisionGeom,
    Inertial,
    Joint,
    JointLimits,
    Link,
    VisualGeom,
)
from unienv_sim.assets.ir import Frame
from unienv_sim.conformance.scenes import host, initialize
from unienv_sim.state.kinematics import body_poses_from_joints

_link = partial(box_link, size=(.12, .12, .12), mass=1., visual_name='surface', collision_name='solid')


@pytest.mark.parametrize('variant', ['raster', pytest.param('batch', marks=[pytest.mark.gpu, pytest.mark.madrona])])
def test_depth_miss_and_sparse_mask_with_overlay(variant, genesis_device):
    from unienv_sim.conformance.helpers import projection_scene

    scene = projection_scene(f'genesis.{variant}', {'rgb', 'depth', 'seg_link'})
    camera, = scene.cameras
    camera = replace(camera, outputs={**camera.outputs, 'rgb_debug': 'overlay'})
    mask = np.array([False, True, False])
    w = make_world(replace(scene, cameras=[camera]), physics='reference', render='genesis',
                   render_mask=mask, num_envs=3, device='cpu' if genesis_device == 'cpu' else None)
    try:
        initialize(w)
        pipe = w.render_pipeline
        pipe.schedule(camera.name, camera.outputs)
        out = {k: host(v) for k, v in pipe.observation(camera.name, camera.outputs).items()}
        assert np.isnan(out['depth'][~mask]).all()
        depth, seg = out['depth'][1], out['seg_link'][1]
        assert (seg > 0).any() and (seg == 0).any()
        # Raster RGB/depth is multisampled, the ID pass isn't. Compare mask
        # interiors, not isolated silhouette pixels in different passes.
        from scipy.ndimage import binary_erosion

        assert np.isposinf(depth[binary_erosion(seg == 0)]).all()
        assert np.isfinite(depth[binary_erosion(seg > 0)]).all()
        assert not np.any(np.isfinite(depth) & (depth > 3.))
        np.testing.assert_array_equal(out['rgb_debug'][1], out['rgb'][1])
        assert not out['rgb_debug'][~mask].any()
    finally:
        w.close()


def _camera(entity):
    return CameraSpec('camera', (80, 64), Intrinsics(60., 60., 40., 32.), mount=(entity, 'optical'),
                      outputs={'seg_link': 'genesis.raster'}, near=.02, far=6.)


def _marker_center(world, mask=None):
    pipe = world.render_pipeline
    labels = pipe.segmentation_labels('camera', 'link')
    marker = next(idx for idx, name in labels.items() if name == 'marker/cube')
    seg = host(pipe.render(['camera'], mask)['camera']['seg_link'])
    return np.array([np.nonzero(image == marker)[1].mean() for image in seg])


@pytest.mark.parametrize('pairing', ['fused', 'split', pytest.param('hosted', marks=pytest.mark.hosting)])
def test_scaled_prismatic_default_and_named_mount(pairing, genesis_device):
    device = genesis_device
    slide = Joint('slide', 'prismatic', 'base', 'carriage', axis=(1., 0., 0.),
                  default_position=.13, origin=Pose((.11, 0., 0.)), limits=JointLimits(-.3, .6))
    ir = AssetIR('gantry', 'base', (_link('base', visible=False), _link('carriage', visible=False)),
                 joints=(slide,), frames=(Frame('optical', 'carriage', Pose((.17, 0., 0.))),))
    marker = Asset(AssetIR('box', 'cube', (_link('cube'),)))
    scene = SceneSpec(.02, objects=[ObjectSpec('gantry', Asset(ir), scale=2., fixed=True),
                                    ObjectSpec('marker', marker, fixed=True, pose=Pose((.56, 0., 2.)))],
                      cameras=[_camera('gantry')])
    # The split case deliberately uses another physics solver. Hosted fused
    # exercises both remote build-time scale propagation and native projection.
    w = make_world(scene, physics='mujoco' if pairing == 'split' else 'genesis', render='genesis',
                   device=device if pairing != 'split' or device == 'cpu' else None, num_envs=2,
                   physics_host=HostConfig() if pairing == 'hosted' else None)
    try:
        initialize(w)
        state = w.state()['gantry']
        np.testing.assert_allclose(host(state['joint_pos']), .26, atol=1e-6)
        ir = w.asset_ir('gantry')
        fk = body_poses_from_joints(ir, host(state['root_pose']), host(state['joint_pos']))
        np.testing.assert_allclose(host(w.body_poses('gantry')), fk, atol=1e-6)
        np.testing.assert_allclose(w.render_pipeline.camera_world_poses(scene.cameras[0], np.arange(2))[:, 0], .56, atol=1e-6)
        np.testing.assert_allclose(_marker_center(w), 40., atol=1.)
    finally:
        w.close()


@pytest.mark.parametrize('pairing', ['fused', 'split', pytest.param('hosted', marks=pytest.mark.hosting)])
def test_masked_slot_switch_uses_selected_frame(pairing, genesis_device):
    device = genesis_device
    rigid = AssetIR('rig', 'base', (_link('base', visible=False),),
                    frames=(Frame('optical', 'base', Pose((-.25, 0., 0.))),))
    shifted = replace(rigid, frames=(Frame('optical', 'base', Pose((.25, 0., 0.))),))
    marker = Asset(AssetIR('box', 'cube', (_link('cube'),)))
    slot = ObjectSlot('rig', [ObjectSpec('left', Asset(rigid), fixed=True), ObjectSpec('right', Asset(shifted), fixed=True)],
                      mode='park', p=(1., 0.))
    scene = SceneSpec(.02, slots=[slot], cameras=[_camera('rig')],
                      objects=[ObjectSpec('marker', marker, fixed=True, pose=Pose((0., 0., 2.)))])
    w = make_world(scene, physics='mujoco' if pairing != 'fused' else 'genesis', render='genesis',
                   device=device if pairing == 'fused' or device == 'cpu' else None,
                   render_host=HostConfig() if pairing == 'hosted' else None, num_envs=2)
    try:
        initialize(w)
        np.testing.assert_allclose(_marker_center(w), 47.5, atol=1.)
        w.write_state({'rig': {'choice': [1], 'root_pose': [[0., 0., 0., 1., 0., 0., 0.]]}}, [False, True])
        np.testing.assert_allclose(w.render_pipeline.camera_world_poses(scene.cameras[0], np.arange(2))[:, 0], [-.25, .25])
        np.testing.assert_allclose(_marker_center(w), [47.5, 32.5], atol=1.)
        np.testing.assert_allclose(_marker_center(w, [False, True]), [32.5], atol=1.)
    finally:
        w.close()


def test_scale_distribution_refused_before_build(genesis_device):
    pytest.importorskip('genesis')
    marker = Asset(AssetIR('box', 'cube', (_link('cube'),)))
    scene = SceneSpec(.02, objects=[ObjectSpec('marker', marker, scale=Uniform(.5, 2.))])
    with pytest.raises(ValueError, match='scale.*structural'):
        make_world(scene, physics='genesis', device=genesis_device).freeze_scene()


def _floor(visual=None, contact=None):
    from unienv_sim.assets.ir import ContactParams, Plane

    return Asset(AssetIR('floor', 'ground', (Link('ground',
        visuals=(VisualGeom('surface', Plane((.8, .8)), material=visual),) if visual else (),
        collisions=(CollisionGeom('plane', Plane(), contact=contact or ContactParams()),)),)))


def test_textured_floor_keeps_analytic_collision(tmp_path, genesis_device):
    from genesis import GEOM_TYPE
    from PIL import Image
    from unienv_sim.assets import PBRMaterial

    path = tmp_path / 'floor.png'
    Image.new('RGB', (4, 4), (255, 32, 16)).save(path)
    floor = _floor(PBRMaterial(base_color_texture=str(path)))
    box = Asset(AssetIR('box', 'cube', (_link('cube'),)))
    scene = SceneSpec(.02, objects=[ObjectSpec('floor', floor, fixed=True),
                                    ObjectSpec('box', box, pose=Pose((15., 0., .3)))],
                      cameras=[CameraSpec('view', (32, 32), Intrinsics(30., 30., 16., 16.),
                                          outputs={'seg_visual': 'genesis.raster'})])
    w = make_world(scene, physics='genesis', device=genesis_device)
    try:
        initialize(w)
        link = w.native.entities[0].get_link('ground')
        assert link.geoms[0].type == GEOM_TYPE.PLANE
        assert len(link.vgeoms) == 1
        assert link.vgeoms[0].desc.vmesh.trimesh.visual.material.baseColorTexture is not None
        for _ in range(220):
            w.step()
        np.testing.assert_allclose(host(w.state()['box']['root_pose'])[0, 2], .06, atol=.015)
    finally:
        w.close()


def test_named_colliders_keep_distinct_authored_friction(genesis_device):
    from unienv_sim.assets.ir import ContactParams, Sphere

    link = replace(_link('base'), collisions=(
        CollisionGeom('left', Box((.12, .12, .12)), Pose((-.1, 0., 0.)), ContactParams(friction=.21)),
        CollisionGeom('right', Sphere(.06), Pose((.1, 0., 0.)), ContactParams(friction=.83)),
    ))
    asset = Asset(AssetIR('multi', 'base', (link,)))
    w = make_world(SceneSpec(.02, objects=[ObjectSpec('multi', asset, fixed=True)]), physics='genesis', device=genesis_device)
    try:
        initialize(w)
        geoms = w.native.entities[0].get_link('base').geoms
        assert len(geoms) == 2
        np.testing.assert_allclose([g.desc.friction for g in sorted(geoms, key=lambda g: g.desc.pos[0])], [.21, .83])
    finally:
        w.close()


def test_explicit_unsupported_contact_and_unsafe_park_refused(genesis_device):
    from unienv_sim.assets.ir import ContactParams

    def fail(scene, error):
        w = make_world(scene, physics='genesis', device=genesis_device)
        try:
            with pytest.raises(ValueError, match=error):
                initialize(w)
        finally:
            w.close()

    floor = ObjectSpec('floor', _floor(), fixed=True)
    box = ObjectSpec('box', Asset(AssetIR('box', 'cube', (_link('cube'),))), fixed=True)
    fail(SceneSpec(.02, slots=[ObjectSlot('slot', [box, floor], mode='park')]), 'infinite plane.*cannot be parked')
    fail(SceneSpec(.02, objects=[replace(floor, restitution=Uniform(.2, .4))]), 'per-environment restitution')
    contact = ContactParams(backends={'genesis': {'unknown': 1}})
    fail(SceneSpec(.02, objects=[replace(floor, asset=_floor(contact=contact))]), 'unsupported Genesis-specific contact')


@pytest.mark.parametrize(('restitution', 'expected_peak'), [(0., .05), (.5, .177), (.8, .294)])
def test_static_restitution_changes_drop_rebound(restitution, expected_peak, genesis_device):
    from unienv_sim.assets.ir import ContactParams, Sphere

    contact = ContactParams(restitution=restitution)
    ball = Asset(AssetIR('ball', 'ball', (Link('ball', inertial=Inertial(.18, inertia=(.0002, .0002, .0002, 0., 0., 0.)),
                                             collisions=(CollisionGeom('sphere', Sphere(.05), contact=contact),)),)))
    scene = SceneSpec(.002, objects=[ObjectSpec('floor', _floor(), fixed=True, restitution=restitution),
                                     ObjectSpec('ball', ball, pose=Pose((0., 0., .4)))])
    w = make_world(scene, physics='genesis', device=genesis_device)
    try:
        initialize(w)
        z = []
        for _ in range(235):
            w.step()
            z.append(host(w.state()['ball']['root_pose'])[0, 2])
        # The first contact is at about .267 s. Compare the first rebound apex.
        assert max(z[145:]) == pytest.approx(expected_peak, abs=.025)
        assert max(z[135:]) < .4  # no numerical gain of rebound height
        if restitution:
            assert {row['category'] for row in w.build_report()['fallbacks']
                    if row['rule_id'] == 'physics.genesis.restitution'} == {'approximated'}
    finally:
        w.close()


def test_signed_transmission_bounds_are_intersected_in_physical_units():
    import torch
    from unienv_sim.assets import Actuator
    from unienv_sim_genesis._rigid import RigidBinding

    a = Actuator('drive', 'slide', 'velocity', gear=-2., ctrl_range=(-2., 1.))
    # Negative gear swaps the physical ends: [-.5, 1.] intersect [-.8, .8].
    torch.testing.assert_close(RigidBinding.command(a, torch.tensor([-3., 0., 3.]), .8), torch.tensor([-.5, 0., .8]))
    sampled = torch.tensor([[-1., 1.], [-4., -2.]])
    with pytest.raises(ValueError, match='do not intersect'):
        RigidBinding._validate_bounds(a, torch.tensor([1., .4]), sampled)

    from unienv_sim import UnsupportedError
    from unienv_sim.assets import ActuatorOverride, AssetOverrides
    from unienv_sim.conformance.helpers import mechanism
    from unienv_sim_genesis._asset_parity import _validate_drive_bounds

    source = mechanism(kind="velocity")
    patch = AssetOverrides(actuators={"slide": ActuatorOverride(velocity_limit=Uniform(.4, 1.),
                                                                   ctrl_range=Uniform((2., 3.), (3., 4.)))})
    with pytest.raises(UnsupportedError, match="do not intersect for all draws"):
        _validate_drive_bounds("slide", source.with_overrides(patch))
    patch.actuators["slide"].ctrl_range = Uniform((-1., .5), (-.5, 1.))
    _validate_drive_bounds("slide", source.with_overrides(patch))


def test_raster_distant_shadows_can_be_enabled(genesis_device):
    from unienv_sim import DistantLight, Lighting
    from unienv_sim.assets import PBRMaterial

    def box(name, size, z):
        geom = VisualGeom('surface', Box(size), material=PBRMaterial(base_color=(.7, .7, .7, 1.)))
        return ObjectSpec(name, Asset(AssetIR(name, name, (Link(name, visuals=(geom,)),))),
                          fixed=True, pose=Pose((0., 0., z)))

    sun = DistantLight('sun', illuminance=1000., angle=0., cast_shadows=False,
                       pose=Pose(quat=(np.cos(np.pi / 8), 0., np.sin(np.pi / 8), 0.)))
    scene = SceneSpec(.02, objects=[box('card', (2., 2., .02), 0.), box('occluder', (.25, .25, .25), .5)],
                      cameras=[CameraSpec('view', (128, 128), Intrinsics(112, 112, 64, 64),
                          pose=Pose((0., 0., 2.), (0., 1., 0., 0.)), outputs={'rgb': 'genesis.raster'})],
                      lighting=Lighting(lights=[sun], dome=None))
    images = []
    for shadow in (False, True):
        lit = replace(scene, lighting=Lighting(lights=[replace(sun, cast_shadows=shadow)], dome=None))
        w = make_world(lit, physics='genesis', num_envs=2, device=genesis_device)
        try:
            initialize(w)
            images.append(host(w.render_pipeline.render(['view'])['view']['rgb']).copy())
        finally:
            w.close()
    before, after = images
    assert ((before.astype(float) - after).mean(axis=-1) > 40.).sum() > 100


def test_named_range_with_mount_collision_automatically_uses_derived(genesis_device, world_factory):
    from unienv_sim import make_env
    from unienv_sim.conformance.helpers import sensor_case
    from unienv_sim.nodes import RangeNode

    scene, config = sensor_case('Range')
    eye = Asset(AssetIR('eye', 'eye', (_link('eye'),)))
    scene = replace(scene, objects=(replace(scene.objects[0], asset=eye), scene.objects[1]))
    w = world_factory(scene, physics='genesis', num_envs=2, device=genesis_device)
    sensor = RangeNode(w, 'ranges', **config)
    assert sensor.computed == 'derived'
    env = make_env(w, [sensor])
    try:
        env.reset()
        np.testing.assert_allclose(host(sensor.get_observation()['range']), [[2., np.inf]] * 2, atol=.001)
    finally:
        env.close()


def test_contact_points_are_body_local_and_masked(genesis_device, world_factory):
    from unienv_sim import make_env
    from unienv_sim.conformance.scenes import contact_scene
    from unienv_sim_genesis.components import Contact

    w = world_factory(contact_scene(), physics='genesis', num_envs=2, device=genesis_device)
    touch = Contact(w, 'touch', 'box', points=8)
    env = make_env(w, [touch])
    try:
        env.reset()
        assert np.isnan(host(touch.get_observation()['points'])).all()
        for _ in range(210):
            w.step()
        pts = host(touch.get_observation()['points'])
        valid = pts[1, 0, np.isfinite(pts[1, 0, :, 0])]
        assert len(valid)
        np.testing.assert_allclose(valid[:, 3:], np.broadcast_to([0., 0., 1.], valid[:, 3:].shape), atol=.02)
        w.write_state({'box': {'root_pose': host(w.state()['box']['root_pose'][:1])}}, [True, False])
        obs = host(touch.get_observation()['points'])
        assert np.isnan(obs[0]).all()
        np.testing.assert_array_equal(obs[1], pts[1])
    finally:
        env.close()


def test_masked_geom_friction_only_updates_its_collision_source(genesis_device):
    from unienv_sim import Fixed
    from unienv_sim.assets import AssetOverrides, GeomOverride
    from unienv_sim.assets.ir import ContactParams

    link = replace(_link('base'), collisions=(
        CollisionGeom('left', Box((.12, .12, .12)), Pose((-.1, 0., 0.)), ContactParams(friction=.21)),
        CollisionGeom('right', Box((.12, .12, .12)), Pose((.1, 0., 0.)), ContactParams(friction=.83))))
    patches = AssetOverrides(geoms={'base/left': GeomOverride(friction=Uniform(.2, .4)),
                                   'base/right': GeomOverride(friction=Fixed(.83))})
    scene = SceneSpec(.02, objects=[ObjectSpec('multi', Asset(AssetIR('multi', 'base', (link,))),
                                             fixed=True, overrides=patches)])
    w = make_world(scene, physics='genesis', num_envs=2, device=genesis_device)
    try:
        initialize(w)
        solver = w.native.rigid_solver
        geoms = w.native.entities[0].get_link('base').geoms
        ids = tuple(g.idx for g in sorted(geoms, key=lambda g: g.desc.pos[0]))
        effective = lambda: host(solver.get_geoms_friction(ids) * solver.get_geoms_friction_ratio(ids)).copy()
        before = effective()
        w.reset(seed=42, mask=[False, True])
        after = effective()
        np.testing.assert_array_equal(before[0], after[0])
        np.testing.assert_allclose(after[:, 1], .83, atol=1e-6)
        assert .2 <= after[1, 0] <= .4 and after[1, 0] != before[1, 0]
    finally:
        w.close()


@pytest.mark.parametrize('physics', ['genesis', 'reference'])
def test_ranked_mesh_backdrop_has_visual_ids_but_no_collision(physics, genesis_device):
    from unienv_sim import (
        Alternative,
        Alternatives,
        MeshBackdrop,
        SplatBackdrop,
        SplatSpec,
    )

    room = Asset(AssetIR('room', 'wall', (_link('wall'),)))
    camera = CameraSpec('cam', (32, 32), Intrinsics(40, 40, 16, 16),
                        outputs={'depth': 'genesis.raster', 'seg_visual': 'genesis.raster'})
    scene = SceneSpec(.02, cameras=[camera], backdrop=Alternatives(
        Alternative(10, SplatBackdrop(SplatSpec('not_loaded', 'unused.ply')), 'splat'),
        Alternative(0, MeshBackdrop(room, Pose((0., 0., 1.))), 'room')))
    w = make_world(scene, physics=physics, render='genesis', device=genesis_device if physics == 'genesis' or genesis_device == 'cpu' else None)
    try:
        initialize(w)
        assert '_backdrop' not in w.state() and '_backdrop' not in w.physics_assets
        pipe = w.render_pipeline
        renderer = pipe.renderer_for_route(('genesis', 'raster'))
        assert not renderer.native.rigid_solver.geoms
        out = pipe.render(['cam'])['cam']
        assert host(out['depth'])[0, 16, 16] == pytest.approx(.94, abs=.002)
        assert pipe.segmentation_labels('cam', 'visual')[host(out['seg_visual'])[0, 16, 16]] == '_backdrop/wall/surface'
        assert pipe.output_metadata('cam', 'depth')['backdrop']['option'] == 'room'
    finally:
        w.close()


def test_masked_park_switch_changes_collision_and_visible_choice(genesis_device):
    solid = Asset(AssetIR('solid', 'base', (_link('base'),)))
    ghost = Asset(AssetIR('ghost', 'base', (_link('base', collision=False),)))
    slot = ObjectSlot('support', [ObjectSpec('solid', solid, fixed=True), ObjectSpec('ghost', ghost, fixed=True)],
                      mode='park', p=(1., 0.))
    camera = CameraSpec('cam', (32, 32), Intrinsics(60., 60., 16., 16.), pose=Pose((0., 0., .8), (0., 1., 0., 0.)),
                        outputs={'seg_visual': 'genesis.raster'}, far=4.)
    scene = SceneSpec(.02, slots=[slot], cameras=[camera],
                      objects=[ObjectSpec('drop', solid, pose=Pose((0., 0., .4)))])
    w = make_world(scene, physics='genesis', device=genesis_device, num_envs=2)
    try:
        initialize(w)
        mask = [False, True]
        # Move the probe out of the field of view until after checking IDs.
        offscreen = [[.5, 0., .4, 1., 0., 0., 0.]] * 2
        w.write_state({'drop': {'root_pose': offscreen}})
        w.write_state({'support': {'choice': [1]}}, mask)
        pipe = w.render_pipeline
        ids = pipe.segmentation_labels('cam', 'visual')
        seg = host(pipe.render(['cam'])['cam']['seg_visual'])
        assert ids[seg[0, 16, 16]] == 'support.solid/base/surface'
        assert ids[seg[1, 16, 16]] == 'support.ghost/base/surface'
        masked = host(pipe.render(['cam'], mask)['cam']['seg_visual'])
        np.testing.assert_array_equal(masked, seg[1:])
        w.write_state({'drop': {'root_pose': [[0., 0., .4, 1., 0., 0., 0.]] * 2}})
        for _ in range(round(.5 / w.world_timestep)):
            w.step()
        z = host(w.state()['drop']['root_pose'])[:, 2]
        assert z[0] == pytest.approx(.12, abs=.018) and z[1] < -.4, z
    finally:
        w.close()


def test_force_torque_includes_transmitted_contact_load_on_duplicate_mounts(genesis_device, world_factory):
    from unienv_sim import make_env
    from unienv_sim.nodes import ForceTorqueNode

    mass = .4
    gravity = 9.81
    base = _link('base', visible=False, collision=False)
    plate = replace(_link('plate'), inertial=Inertial(1., inertia=(.01, .01, .01, 0., 0., 0.)),
                    collisions=(CollisionGeom('plate', Box((.44, .44, .12))),))
    tree = Asset(AssetIR('sensor_plate', 'base', (base, plate), (Joint('fix', 'fixed', 'base', 'plate'),)))
    ball = Asset(AssetIR('load', 'load', (replace(_link('load'), inertial=Inertial(mass, inertia=(.01, .01, .01, 0., 0., 0.))),)))
    scene = SceneSpec(.02, objects=[ObjectSpec('stand', tree, fixed=True), ObjectSpec('load', ball, pose=Pose((.1, 0., .3)))])
    n_envs = 3  # deliberately different from the number of links in stand
    w = world_factory(scene, physics='genesis', device=genesis_device, num_envs=n_envs)
    sensors = [ForceTorqueNode(w, name, mount=('stand', 'plate'), impl='generic') for name in ('one', 'two')]
    env = make_env(w, sensors)
    try:
        env.reset()
        env.step(None)
        np.testing.assert_allclose(host(sensors[0].get_observation()['wrench'])[:, 2], gravity, atol=.06)
        for _ in range(32):
            env.step(None)
        expected = [0., 0., (1. + mass) * gravity, 0., -mass * gravity * .1, 0.]
        for sensor in sensors:
            np.testing.assert_allclose(host(sensor.get_observation()['wrench']), [expected] * n_envs, atol=.16)
        assert any(r['feature'] == 'sensor.ForceTorque' and r['category'] == 'approximated'
                   for r in w.build_report()['fallbacks'])
    finally:
        env.close()


def test_combined_drives_hold_clipped_transmission_force_across_substeps(genesis_device):
    from unienv_sim import PhysicsSpec
    from unienv_sim.assets import Actuator

    slider = Joint('slide', 'prismatic', 'root', 'slider', axis=(1., 0., 0.), limits=JointLimits(-1., 1., effort=6.))
    drives = (Actuator('pd', 'slide', 'position', kp=100., effort_limit=4., gear=-2., ctrl_range=(-.8, -.2)),
              Actuator('push', 'slide', 'effort', effort_limit=3., gear=2., ctrl_range=(-1., 1.)))
    ir = AssetIR('drives', 'root', (_link('root', collision=False), _link('slider', collision=False)),
                 (slider,), actuators=drives)
    scene = SceneSpec(.02, objects=[ObjectSpec('rig', Asset(ir), fixed=True)],
                      physics=PhysicsSpec(backends={'genesis': {'adapter': {'substeps': 2}}}))
    w = make_world(scene, physics='genesis', num_envs=2, device=genesis_device)
    try:
        initialize(w)
        w.set_actuator_targets('rig', 'position', [[.4], [.4]])
        w.set_actuator_targets('rig', 'effort', [[10.], [-10.]])
        w.step()
        # PD saturates at 4 N on both rows; the second actuator's signed
        # transmission clips it to +/-2 N before joint-level force limiting.
        velocity = host(w.state()['rig']['joint_vel'])[:, 0]
        assert velocity[1] > 0.
        assert velocity[0] / velocity[1] == pytest.approx(3., rel=.04)
        feedback = w.build_report()['fallbacks']
        assert any(r['feature'] == 'actuator.feedback' and r['category'] == 'approximated' for r in feedback)
    finally:
        w.close()


@pytest.mark.parametrize('variant', ['raster', pytest.param('batch', marks=[pytest.mark.gpu, pytest.mark.madrona])])
def test_pinhole_refreshes_pose_before_next_step(variant, world_factory):
    from unienv_sim.conformance.scenes import asset

    outputs = {'seg_entity': f'genesis.{variant}'}
    if variant == 'raster':
        outputs['rgb_debug'] = 'genesis.raster'
    camera = CameraSpec('view', (64, 48), Intrinsics(50., 50., 32., 24.), outputs=outputs)
    marker = ObjectSpec('marker', asset('box.urdf'), fixed=True, pose=Pose((0., 0., 1.)))
    world = initialize(world_factory(SceneSpec(.02, objects=[marker], cameras=[camera])))
    render = world.render_pipeline.render
    before = render(['view'])['view']
    labels = host(before['seg_entity'])[0]
    assert labels[24, 32] and not labels[24, 48]
    if variant == 'raster':
        debug = host(before['rgb_debug']).copy()
    # At unit depth a 0.32 m translation shifts the centre 16 pixels right.
    world.write_state({'marker': {'root_pose': [[.32, 0., 1., 1., 0., 0., 0.]]}})
    after = render(['view'])['view']
    labels = host(after['seg_entity'])[0]
    assert not labels[24, 32] and labels[24, 48]
    if variant == 'raster':
        np.testing.assert_array_equal(host(after['rgb_debug'])[0, 24, 32], debug[0, 24, 48])
        assert not np.array_equal(host(after['rgb_debug'])[0, 24, 48], debug[0, 24, 48])


@pytest.mark.gpu
@pytest.mark.nyx
def test_nyx_multiple_materials_follow_one_link(world_factory):
    from unienv_sim import DistantLight, Lighting
    from unienv_sim.assets.ir import PBRMaterial
    from unienv_sim.conformance.helpers import lighting_camera

    plate = Box((.22, .22, .05))
    link = replace(_link('body'), visuals=(
        VisualGeom('left', plate, Pose((-.22, 0., 0.)), PBRMaterial('red', (.95, .01, .01, 1.))),
        VisualGeom('right', plate, Pose((.22, 0., 0.)), PBRMaterial('blue', (.01, .01, .95, 1.))),
    ))
    box = ObjectSpec('box', Asset(AssetIR('pair', 'body', (link,))))
    sun = DistantLight('key', illuminance=1000., angle=0., cast_shadows=False)
    scene = SceneSpec(.02, objects=[box], cameras=[lighting_camera('genesis.nyx')],
                      lighting=Lighting(lights=[sun], dome=None, exposure_ev100=9.))
    options = {'genesis': {'nyx_spp': 4, 'nyx_denoise': False}}
    world = initialize(world_factory(scene, num_envs=2, render_options=options))
    world.write_state({'box': {'root_pose': [[0., y, 0., 1., 0., 0., 0.] for y in (-.2, .2)]}})
    frames = host(world.render_pipeline.render(['camera'])['camera']['rgb'])
    for frame, row in zip(frames, (38, 25), strict=True):
        left, right = frame[row, [25, 39]].astype(float)
        assert left[0] > left[2] + 60 and right[2] > right[0] + 60


@pytest.mark.gpu
@pytest.mark.nyx
def test_nyx_refreshes_same_tick_camera_light_and_dome(world_factory, tmp_path):
    from unienv_sim import DistantLight, DomeLight, Lighting
    from unienv_sim.conformance.helpers import lighting_camera
    from unienv_sim.conformance.scenes import grey_card

    camera = replace(lighting_camera('genesis.nyx'), runtime_control=True)
    sun = DistantLight('key', illuminance=1000., angle=0., cast_shadows=False)
    dome = DomeLight(color=(.1, .1, 1.), intensity=100., runtime_control=True)
    scene = SceneSpec(.02, objects=[grey_card(tmp_path / 'card.urdf')], cameras=[camera],
                      lighting=Lighting(lights=[sun], dome=dome))
    options = {'genesis': {'nyx_spp': 8, 'nyx_denoise': False}}
    pipe = initialize(world_factory(scene, render_options=options)).render_pipeline

    def patches():
        frame = host(pipe.render(['camera'])['camera']['rgb'])[0]
        # Compare the interiors of the grey card and sky, away from antialiased edges.
        return np.stack([frame[28:36, 28:36], frame[:8, :8]]).mean(axis=(1, 2))

    fresh = patches()
    pipe.set_camera_pose('camera', Pose((.5, 0., 2.), camera.pose.quat))
    np.testing.assert_allclose(patches()[0], fresh[1], atol=2.)
    pipe.set_camera_pose('camera', camera.pose)
    np.testing.assert_allclose(patches(), fresh, atol=2.)
    pipe.set_light('key', illuminance=50.)
    assert patches()[0, 0] < fresh[0, 0] - 30
    pipe.set_light('key', illuminance=sun.illuminance)
    np.testing.assert_allclose(patches(), fresh, atol=2.)
    pipe.set_dome(color=(1., .1, .1))
    assert patches()[1, 0] > fresh[1, 0] + 30
    pipe.set_dome(color=dome.color)
    np.testing.assert_allclose(patches(), fresh, atol=2.)


@pytest.mark.gpu
@pytest.mark.nyx
def test_nyx_dense_rigid_draw_matches_indexed_draw(world_factory):
    from unienv_sim.conformance.scenes import contact_scene

    camera = CameraSpec('top', (128, 128), Intrinsics(120., 120., 64., 64.),
                        pose=Pose((0., 0., .9), (0., 1., 0., 0.)), outputs={'rgb': 'genesis.nyx'})
    scene = replace(contact_scene(), cameras=[camera])
    options = {'genesis': {'nyx_spp': 4, 'nyx_denoise': False}}
    world = initialize(world_factory(scene, num_envs=2, seed=4, render_options=options))
    world.write_state({'box': {'root_pose': [[x, 0., .22, 1., 0., 0., 0.] for x in (-.14, .14)]}})

    def means(mask):
        frames = [host(world.render_pipeline.render(['top'], mask=mask)['top']['rgb']) for _ in range(8)]
        return np.mean(frames, axis=0).reshape(2, 8, 16, 8, 16, 3).mean(axis=(2, 4))

    # Nyx has no camera seed. Allow one RGB8 level per 16x16 tile
    # over eight frames, retaining sensitivity to geometry and row swaps.
    dense = means(None)
    assert np.max(np.abs(dense[0] - dense[1])) > 20
    np.testing.assert_allclose(dense, means(np.ones(2, bool)), rtol=0, atol=1.)


@pytest.mark.parametrize('variant', ['raster',
                                     pytest.param('batch', marks=[pytest.mark.gpu, pytest.mark.madrona]),
                                     pytest.param('nyx', marks=[pytest.mark.gpu, pytest.mark.nyx])])
@pytest.mark.parametrize('pairing', ['fused', 'split'])
def test_render_same_tick_object_write_and_masked_reset(variant, pairing, genesis_device):
    from unienv_sim import DistantLight, Lighting
    from unienv_sim.conformance.scenes import asset

    scene = SceneSpec(.02, objects=[ObjectSpec('marker', asset('box.urdf'), fixed=True, pose=Pose((0., 0., 1.)))],
                      lighting=Lighting(lights=[DistantLight('key', illuminance=1200., pose=Pose((0., 0., 0.), (0., 1., 0., 0.)),
                                                           runtime_control=variant == 'batch')]),
                      cameras=[CameraSpec('camera', (64, 48), Intrinsics(50., 50., 32., 24.),
                                          outputs={'rgb': f'genesis.{variant}'})])
    options = {'genesis': {'nyx_spp': 1, 'nyx_denoise': False}} if variant == 'nyx' else None
    world = make_world(scene, physics='genesis' if pairing == 'fused' else 'reference', render='genesis',
                       num_envs=2, render_options=options,
                       device=genesis_device if pairing == 'fused' or genesis_device == 'cpu' else None)
    mask = np.array([False, True])
    try:
        initialize(world)
        pipe = world.render_pipeline
        frame = lambda selection=None: host(pipe.render(['camera'], selection)['camera']['rgb']).copy()
        initial = frame()
        world.write_state({'marker': {'root_pose': [[.32, 0., 1., 1., 0., 0., 0.]]}}, mask=mask)
        moved = frame(mask)
        assert np.mean(initial[1] != moved[0]) > .005
        # Nyx can dither by one 8-bit unit between valid frames.
        np.testing.assert_allclose(frame()[0], initial[0], atol=1, rtol=0)
        world.reset(mask=mask)
        np.testing.assert_allclose(frame(mask), initial[1:], atol=1, rtol=0)
        # Runtime edits must still be visible after the camera and geometry
        # uploads are cached. For batch this also exercises the CUDA rebuild.
        pipe.set_light('key', illuminance=50.)
        assert np.mean(frame(mask) != initial[1:]) > .001
    finally:
        world.close()


@pytest.mark.gpu
@pytest.mark.madrona
def test_raster_survives_refused_madrona_rebuild(genesis_device):
    from unienv_sim import DistantLight, Lighting
    from unienv_sim.conformance.scenes import asset
    from unienv_sim.world.graphics import GraphicsUnavailable

    scene = SceneSpec(.02, objects=[ObjectSpec('marker', asset('box.urdf'), fixed=True, pose=Pose((0., 0., 1.)))],
                      lighting=Lighting(lights=[DistantLight('key', illuminance=1200., pose=Pose(quat=(0., 1., 0., 0.)))]),
                      cameras=[CameraSpec(variant, (64, 48), Intrinsics(50., 50., 32., 24.),
                                          outputs={'rgb': f'genesis.{variant}'}) for variant in ('raster', 'batch')])
    from unienv_sim import UnsupportedError

    world = make_world(scene, physics='genesis', num_envs=2, device=genesis_device)
    try:
        initialize(world)
        pipe = world.render_pipeline
        if pipe.output_metadata('raster', 'rgb')['render_api'] != 'opengl-egl':
            pytest.skip('probe the shared EGL display')
        original = host(pipe.render(['batch'])['batch']['rgb']).copy()
        original_rig = world._cameras.rig('batch')
        before = host(pipe.render(['raster'])['raster']['rgb']).copy()
        with pytest.raises(UnsupportedError, match='runtime_control=True'):
            pipe.set_light('key', illuminance=400.)
        assert world._cameras.rig('batch') == original_rig and world._cameras.rebuild_count == 0
        np.testing.assert_array_equal(host(pipe.render(['raster'])['raster']['rgb']), before)
        np.testing.assert_array_equal(host(pipe.render(['batch'])['batch']['rgb']), original)

        scene.lighting.lights[0].runtime_control = True
        mutable = make_world(scene, physics='genesis', num_envs=2, device=genesis_device)
        try:
            with pytest.raises(GraphicsUnavailable, match='EGL_BAD_CONTEXT'):
                initialize(mutable)
        finally:
            mutable.close()
    finally:
        world.close()


@pytest.mark.gpu
@pytest.mark.madrona
def test_fresh_raster_draws_after_successful_madrona_rebuild(genesis_device):
    from unienv_sim import DistantLight, Lighting
    from unienv_sim.conformance.scenes import asset
    from unienv_sim.world.graphics import GraphicsUnavailable

    def build(variant):
        return make_world(SceneSpec(.02, objects=[ObjectSpec('marker', asset('box.urdf'), fixed=True, pose=Pose((0., 0., 1.)))],
                                    lighting=Lighting(lights=[DistantLight('key', illuminance=1200.,
                                                                           pose=Pose(quat=(0., 1., 0., 0.)),
                                                                           runtime_control=variant == 'batch')]),
                                    cameras=[CameraSpec('cam', (64, 48), Intrinsics(50., 50., 32., 24.),
                                                        outputs={'rgb': f'genesis.{variant}'})]),
                          physics='genesis', num_envs=2, device=genesis_device)

    def rgb(world):
        return host(world.render_pipeline.render(['cam'])['cam']['rgb']).copy()

    batch = build('batch')
    try:
        initialize(batch)
        baseline = rgb(batch)
        blocked = build('raster')
        try:
            blocked.freeze_scene()
            if blocked.graphics_paths['raster'][0] == 'opengl-egl':
                with pytest.raises(GraphicsUnavailable, match='EGL_BAD_CONTEXT'):
                    initialize(blocked)
        finally:
            blocked.close()
        batch.render_pipeline.set_light('key', illuminance=50.)
        assert np.any(rgb(batch) != baseline)
        assert batch._cameras.rebuild_count == 1
    finally:
        batch.close()
    # An already-live raster context is unsafe; a fresh context works.
    raster = build('raster')
    try:
        initialize(raster)
        assert rgb(raster).shape == (2, 48, 64, 3)
    finally:
        raster.close()


def test_park_envelope_escape_is_refused_at_build(world_factory):
    box = Asset(AssetIR('box', 'cube', (_link('cube'),)))
    slot = ObjectSlot('slot', [ObjectSpec('a', box, pose=Pose((1.e8, 0., 0.))), ObjectSpec('b', box)],
                      mode='park', p=(1., 0.))
    world = world_factory(SceneSpec(.02, slots=[slot]), num_envs=2)
    with pytest.raises(ValueError, match='park safety envelope exceeded'):
        initialize(world)


def test_park_visibility_envelope_is_checked_at_build(world_factory):
    box = Asset(AssetIR('box', 'cube', (_link('cube'),)))
    slot = ObjectSlot('slot', [ObjectSpec('a', box), ObjectSpec('b', box)], mode='park', p=(1., 0.))
    camera = CameraSpec('cam', (16, 16), Intrinsics(14, 14, 8, 8),
                        outputs={'rgb': 'genesis.raster'}, far=2.e4)
    world = world_factory(SceneSpec(.02, slots=[slot], cameras=[camera]), num_envs=2)
    with pytest.raises(ValueError, match='park visibility safety envelope'):
        initialize(world)


def test_park_rejects_inverted_analytic_floor(world_factory):
    floor = ObjectSpec('floor', _floor(), fixed=True, pose=Pose(quat=(0., 1., 0., 0.)))
    box = Asset(AssetIR('box', 'cube', (_link('cube'),)))
    slot = ObjectSlot('slot', [ObjectSpec('a', box), ObjectSpec('b', box)], mode='park', p=(1., 0.))
    world = world_factory(SceneSpec(.02, objects=[floor], slots=[slot]))
    with pytest.raises(ValueError, match='upward-facing infinite planes'):
        initialize(world)


def test_transport_restores_known_contact_and_refuses_unknown_native_settings(genesis_device):
    from unienv_sim import SelectionError
    from unienv_sim.assets.ir import ContactParams

    handle = _floor(contact=ContactParams(friction=.4)).handle("genesis", "physics")
    handle.file("urdf+glb")
    assert any(item.rule_id == "asset.contact_parameters.restored" and item.category == "exact"
               for item in handle.provenance.selection.fallbacks)
    bad = _floor(contact=ContactParams(backends={"genesis": {"unknown": 1.}}))
    world = make_world(SceneSpec(.02, objects=[ObjectSpec("floor", bad, fixed=True)]), physics="genesis", device=genesis_device)
    try:
        with pytest.raises(SelectionError) as exc:
            world.reload()
        assert [(item.rule_id, item.category) for item in exc.value.items] == [
            ("physics.genesis.contact.unsupported", "refused")]
        assert world.build_report()["status"] == "failed"
    finally:
        world.close()


def test_batch_checkpoint_is_bit_exact_but_not_masked(world_factory, tmp_path, monkeypatch):
    from dataclasses import replace

    import genesis as gs
    from unienv_sim.conformance.scenes import arm_scene, contact_scene, initialize
    from unienv_sim.conformance.test_checkpoint import _assert_tree
    from unienv_sim_genesis.spec import PHYSICS

    assert PHYSICS.native_batch_checkpoint and not PHYSICS.native_checkpoint
    from unienv_sim_genesis import _upstream

    def unexpected_export(*args, **kwargs):
        pytest.fail("unexpected second checkpoint layout preparation or mask read")

    world = initialize(world_factory(replace(contact_scene(), robots=arm_scene().robots), num_envs=2))
    assert world._batch_codec is not None
    monkeypatch.setattr(_upstream, "batch_checkpoint", unexpected_export)
    world.set_actuator_targets("arm", "position", [[.8], [-.6]], actuator_ids=[1])
    for _ in range(40):
        world.step()
    saved = world.state(include_native=True)
    assert "batch" in saved["_native"]["genesis"]
    mask = np.array([True, False])
    from unienv_sim.errors import UnsupportedError

    with pytest.raises(UnsupportedError, match="requires all rows"):
        world.state(mask, include_native=True)
    before = world.state()
    with pytest.raises(UnsupportedError, match="requires all rows"):
        world.write_state(saved, mask)
    # Even an all-true device mask must not launch a reduction to detect that.
    import torch

    device_mask = torch.ones(2, dtype=torch.bool, device=world.device)
    with monkeypatch.context() as patch:
        from unienv_sim_genesis.world import GenesisWorld

        patch.setattr(GenesisWorld, "_rows", unexpected_export)
        with pytest.raises(UnsupportedError, match="omit mask"):
            world.write_native_state(saved, device_mask)
    _assert_tree(world.state(), before)
    path = tmp_path / "native.gstraj"
    world.save_native_checkpoint(path)
    assert path.stat().st_size > 0
    file_scene = gs.Scene.load_checkpoint(path)
    try:
        for _ in range(40):
            world.step()
            file_scene.step()
        for live, reloaded in zip(world.native.entities, file_scene.entities, strict=True):
            np.testing.assert_array_equal(host(live.get_qpos()), host(reloaded.get_qpos()))
    finally:
        file_scene.destroy()
    expected = world.state()
    world.set_actuator_targets("arm", "position", [[-.8], [.6]], actuator_ids=[1])
    world.step()
    world.write_state({"_native": saved["_native"]})
    for _ in range(40):
        world.step()
    _assert_tree(world.state(), expected)


def test_batch_checkpoint_preserves_consumed_input_after_state_write(world_factory):
    from unienv_sim.conformance.scenes import contact_scene
    from unienv_sim.conformance.test_checkpoint import _assert_tree
    from unienv_sim.errors import NativeStateMismatch

    live = initialize(world_factory(contact_scene()))
    restored = initialize(world_factory(contact_scene()))
    # One-step wrenches remain in the input buffers until the next step clears
    # them. A state write marks the state modified independently of that flag.
    live._rigids["box"].native.links[0].apply_external_wrench(force=(10., 0., 0.))
    live.step()
    live.write_state({"box": {"root_twist": np.zeros((1, 6))}})
    packet = live.native_state()
    scene = packet["_native"]["genesis"]["batch"]["scene"]
    flags = scene.pop("input_stale")
    assert flags.device.type == "cpu" and flags.all()
    with pytest.raises(NativeStateMismatch, match="incompatible checkpoint keys"):
        restored.write_native_state(packet)
    scene["input_stale"] = flags
    restored.write_native_state(packet)
    for _ in range(3):
        live.step()
        restored.step()
        _assert_tree(restored.state(), live.state())

    flags.zero_()
    restored.write_native_state(packet)
    restored.step()
    assert host(restored.state()["box"]["root_twist"])[0, 0] > 0.
    assert host(live.state()["box"]["root_twist"])[0, 0] == 0.


def test_batch_checkpoint_immediately_after_reset_restores_unsolved_observations(world_factory):
    from unienv_sim import make_env
    from unienv_sim.conformance.scenes import arm_scene, contact_scene
    from unienv_sim.nodes import ForceTorqueNode
    from unienv_sim_genesis.components import Contact

    world = world_factory(replace(contact_scene(), robots=arm_scene().robots), num_envs=2)
    points = Contact(world, "touch", "box", points=4)
    native_force = Contact(world, "loads", "box", native_force=True)
    wrench = ForceTorqueNode(world, "cut", mount=("arm", "lower"), impl="generic")
    env = make_env(world, [points, native_force, wrench])

    def observe():
        return {"touch": points.get_observation(), "loads": native_force.get_observation(),
                "cut": wrench.get_observation()}

    try:
        env.reset()
        packet = world.native_state()
        owners = world.native.sim.checkpoint_systems
        assert len(owners) > len(world.native.sim.active_solvers) + 1  # coupler + native force
        assert packet["_native"]["genesis"]["batch"]["scene"]["solvers"].keys() == owners.keys()
        initial = observe()
        assert all(np.isnan(host(a)).all() for node in initial.values() for a in node.values())
        for _ in range(80):
            world.step()
        assert np.isfinite(host(points.get_observation()["points"])).any()
        assert np.isfinite(host(wrench.get_observation()["wrench"])).all()
        world.write_native_state(packet)
        for node, values in observe().items():
            for name, value in values.items():
                np.testing.assert_array_equal(host(value), host(initial[node][name]))
        world.step()
        assert np.isfinite(host(points.get_observation()["net_force"])).all()
        assert np.isfinite(host(wrench.get_observation()["wrench"])).all()
    finally:
        env.close()


def test_checkpoint_layout_error_is_cached_as_a_native_only_refusal(world_factory, monkeypatch):
    from unienv_sim.conformance.scenes import contact_scene
    from unienv_sim.errors import UnsupportedError
    from unienv_sim_genesis import _checkpoint

    calls = []

    def fail_layout(*args, **kwargs):
        calls.append(True)
        raise RuntimeError("incompatible checkpoint layout")

    monkeypatch.setattr(_checkpoint, "checkpoint_capture", fail_layout)
    world = initialize(world_factory(contact_scene()))
    world.step()
    assert "box" in world.state() and len(calls) == 1
    for request in (lambda: world.native_state_space, world.native_state, lambda: world.write_native_state({})):
        with pytest.raises(UnsupportedError, match="incompatible checkpoint layout") as exc:
            request()
        assert exc.value.items[0].rule_id == "world.native.batch_checkpoint"
    assert len(calls) == 1
    world.step()
    assert "box" in world.state()


def test_masked_scene_reset_drops_last_contact_solve(world_factory):
    """Rigid STATE and mass are not the last solved observation record."""
    from unienv_sim import make_env
    from unienv_sim.conformance.scenes import contact_scene
    from unienv_sim_genesis.components import BodyProperties, Contact

    world = world_factory(contact_scene(), num_envs=2, options={"runtime_body_properties": True})
    contact = Contact(world, "touch", "box", points=4)
    env = make_env(world, [contact])
    try:
        env.reset()
        props = BodyProperties(world)
        scene = world.native
        body = world._rigids["box"].native
        other = world._rows([False, True])
        initial = host(body.get_qpos(envs_idx=other)).copy()
        props.set("box", "mass", [[1.75], [2.5]])
        for _ in range(80):
            world.step()
        state = scene.get_state()
        mask = [True, False]
        rows = world._rows(mask)
        position = host(body.get_qpos(envs_idx=rows)).copy()
        other_saved = host(body.get_qpos(envs_idx=other)).copy()
        assert not np.array_equal(other_saved, initial)
        last_force = host(contact.get_observation(mask)["net_force"]).copy()
        assert last_force[0, 0, 2] > 5.
        props.set("box", "mass", [[4.]], mask)
        world.step()
        props.set("box", "mass", [[1.75]], mask)
        world.step()
        assert (host(body.get_links_net_contact_force())[:, 0, 2] > 5.).all()
        scene.reset(state, envs_idx=rows)
        np.testing.assert_array_equal(host(body.get_qpos(envs_idx=rows)), position)
        np.testing.assert_array_equal(host(props.get("box", "mass", mask)), [[1.75]])
        assert body.get_links_net_contact_force() is None  # invalidated for both rows
        world._state_changed(rows)
        world._valid_contacts[rows] = True
        assert not np.array_equal(host(contact.get_observation(mask)["net_force"]), last_force)
        assert host(scene.sim.steps).tolist() == [0, 82]
        scene.step()
        assert body.get_links_net_contact_force() is not None
        scene.reset(envs_idx=other)
        np.testing.assert_array_equal(host(body.get_qpos(envs_idx=other)), other_saved)
    finally:
        env.close()


@pytest.mark.parametrize("mode,convex", [("mesh", False), ("convex_hull", True), ("convex_decomposition", True)])
def test_entity_wide_mesh_collision_mode(world_factory, mode, convex):
    import trimesh
    from unienv_sim import Asset, ObjectSpec, Pose, SceneSpec
    from unienv_sim.assets import AssetIR, CollisionGeom, Inertial, Link, TriangleMesh
    from unienv_sim.conformance.scenes import initialize

    a, b = (trimesh.creation.box(extents=(.08, .08, .08)) for _ in range(2))
    b.apply_translation((.18, 0, 0))
    joined = trimesh.util.concatenate([a, b])
    mesh = TriangleMesh(tuple(map(tuple, joined.vertices)), tuple(map(tuple, joined.faces)))
    link = Link("body", Inertial(1., inertia=(.01, .01, .01, 0, 0, 0)),
                collisions=(CollisionGeom("pair", mesh, mesh_approximation=mode),))
    obj = ObjectSpec("solid", Asset(AssetIR("solid", "body", (link,))), pose=Pose((0, 0, .2)))
    world = initialize(world_factory(SceneSpec(.002, objects=[obj]), options={"mesh_collision": {
        "coacd_options": {"seed": 23, "max_convex_hull": 8}}}))
    geoms = world.native.entities[0].geoms
    assert all(g.is_convex == convex for g in geoms)
    assert len(geoms) == (2 if mode == "convex_decomposition" else 1)
    assert any(i["feature"] == "asset.mesh_collision" and i["category"] == "mapped"
               for i in world.build_report()["fallbacks"])


@pytest.mark.parametrize("substeps", [1, 4])
def test_native_contact_reports_touch_and_mapped_force(world_factory, substeps):
    from unienv_sim import NativeElement, make_env
    from unienv_sim.conformance.scenes import contact_scene, host
    from unienv_sim_genesis.components import Contact

    world = world_factory(contact_scene(), num_envs=2, options={"substeps": substeps})
    # Use canonical names; native Contact is a predicate, not a source of
    # padded points or a substitute for the ContactForce vector.
    world.scene.add(NativeElement("touching", "genesis:physics", "sensor", {"type": "contact", "mount": ["box", "box"]}))
    world.scene.add(NativeElement("raw_load", "genesis:physics", "sensor", {"type": "contact_force", "mount": ["box", "box"]}))
    legacy = Contact(world, "legacy", "box")
    assert legacy._force_element is None
    forces = Contact(world, "loads", "box", native_force=True)
    env = make_env(world, [forces, legacy])
    try:
        env.reset()
        assert not host(world.native_element("touching").read()).any()
        for _ in range(210):
            world.step()
        assert host(world.native_element("touching").read()).all()
        mass = host(world.native.entities[-1].get_links_mass()).flat[0]
        measured = host(forces.get_observation()["net_force"])
        np.testing.assert_allclose(measured[:, 0, 2], mass * 9.81, atol=.1)
        np.testing.assert_allclose(measured, host(legacy.get_observation()["net_force"]), atol=2e-5, rtol=0)
        np.testing.assert_allclose(np.linalg.norm(host(world.native_element("raw_load").read_ground_truth()), axis=-1),
                                   np.linalg.norm(measured[:, 0], axis=-1), atol=2e-5, rtol=0)
        assert any(i["feature"] == "sensor.ContactForce" and i["category"] == "mapped"
                   for i in world.build_report()["fallbacks"])
    finally:
        env.close()


def test_mixed_mesh_collision_modes_remain_approximated():
    from unienv_sim import Asset
    from unienv_sim.assets import AssetIR, CollisionGeom, Link, TriangleMesh
    from unienv_sim_genesis._asset_parity import mesh_collision_options

    tetra = TriangleMesh(((0., 0., 0.), (1., 0., 0.), (0., 1., 0.), (0., 0., 1.)),
                         ((0, 2, 1), (0, 1, 3), (0, 3, 2), (1, 2, 3)))
    ir = AssetIR("mixed", "body", (Link("body", collisions=(
        CollisionGeom("a", tetra, mesh_approximation="mesh"),
        CollisionGeom("b", tetra, mesh_approximation="convex_hull"))),))
    assert mesh_collision_options(ir, {}) == {}
    handle = Asset(ir).handle("genesis", "physics")
    handle.file("urdf+glb")
    report = handle.provenance.to_metadata()
    rows = [i for i in report["fallback_items"] if i["feature"] == "asset.mesh_collision"]
    assert [i["category"] for i in rows] == ["approximated", "approximated"]


@pytest.mark.parametrize("variant", ["raster", "batch", "nyx"])
def test_debug_route_uses_rgb_variant(variant):
    from unienv_sim.errors import UnsupportedError
    from unienv_sim.world._routes import plan_routes
    from unienv_sim_genesis.spec import BACKEND

    outputs = {"rgb_debug": None, "rgb": f"genesis.{variant}"}
    if variant == "batch":
        outputs["depth"] = "genesis.batch"
    scene = SceneSpec(.002, cameras=[CameraSpec("camera", (32, 32), Intrinsics(24, 24, 16, 16), outputs=outputs)])
    if variant == "nyx":
        with pytest.raises(UnsupportedError, match="requires both rgb and depth"):
            plan_routes(scene, {"genesis": BACKEND.render.capabilities}, "genesis", 2)
    else:
        routes = plan_routes(scene, {"genesis": BACKEND.render.capabilities}, "genesis", 2)
        assert routes["camera"]["rgb"] == ("genesis", variant)
        assert routes["camera"]["rgb_debug"] == (("genesis", variant) if variant == "raster" else None)


def test_native_joint_torque_dynamic_residual(world_factory, record_property):
    from unienv_sim import NativeElement, make_env
    from unienv_sim.conformance.helpers import sensor_case
    from unienv_sim.conformance.scenes import host
    from unienv_sim.nodes import JointTorqueNode

    scene, kwargs = sensor_case("JointTorque", "genesis")
    robot = scene.robots[0]
    ir = robot.asset.ir
    joint = replace(ir.joints[0], armature=.5, damping=2., friction=.5)
    drive = replace(ir.actuators[0], kp=50., kd=4.)
    scene = replace(scene, robots=[replace(robot, asset=Asset(replace(ir, joints=(joint,), actuators=(drive,))))])
    world = world_factory(scene)
    command = JointTorqueNode(world, "command", **kwargs)
    assert command.computed == "derived"
    with pytest.raises(ValueError, match="No enabled provider.*genesis:JointTorque"):
        JointTorqueNode(world, "shaft", impl="unienv-sim-genesis", **kwargs)
    world.scene.add(NativeElement("shaft", "genesis:physics", "sensor", {
        "type": "joint_torque", "entity": "rig", "joints": [joint.name]}))
    env = make_env(world, [command])
    try:
        env.reset()
        assert command.observation_space["effort"].metadata["quantity"] == "actuator_effort"
        shaft = world.native_element("shaft")
        traces = []
        for i in range(120):
            world.set_actuator_targets("rig", "position", [[.6 * np.sin(2.5 * i * world.world_timestep)]])
            world.step()
            traces.append((float(host(command.get_observation()["effort"])[0, 0]),
                           float(host(shaft.read_ground_truth())[0, 0])))
        a, b = np.asarray(traces).T
        peak = float(np.max(abs(b - a)))
        rms = float(np.sqrt(np.mean((b - a)**2)))
        relative = peak / float(np.max(abs(a)))
        print(f"dynamic torque: peak command {np.max(abs(a)):.6f} Nm; peak difference {peak:.6f} Nm; RMS {rms:.6f} Nm; {relative:.2%} of peak command")
        record_property("joint_torque_dynamic", dict(peak_nm=peak, rms_nm=rms, relative_peak=relative))
        assert peak > 1. and rms > .5 and relative > .10
        assert any(row["feature"] == "sensor.joint_shaft_effort" and row["category"] == "native"
                   for row in world.build_report()["decisions"])
    finally:
        env.close()


def test_kinematic_taxel_is_not_a_native_pressure_provider(world_factory):
    from unienv_sim.conformance.helpers import sensor_case
    from unienv_sim.nodes import TactileNode

    scene, kwargs = sensor_case("Tactile", "genesis")
    world = world_factory(scene)
    with pytest.raises(ValueError, match="No enabled provider.*genesis:Tactile"):
        TactileNode(world, "probe", impl="unienv-sim-genesis", **kwargs)
    assert TactileNode(world, "pressure", **kwargs).computed == "derived"


def test_mesh_collision_options_reject_non_mapping():
    from unienv_sim_genesis._asset_parity import mesh_collision_options
    from unienv_sim_genesis._native_options import validate_world_keys

    with pytest.raises(ValueError, match="mesh_collision.*mapping"):
        validate_world_keys({"mesh_collision": False})
    with pytest.raises(ValueError, match="mesh_collision.*mapping"):
        mesh_collision_options(None, False)


def test_l2_episode_records_one_genesis_env_and_refuses_to_split_batch(world_factory, tmp_path):
    pytest.importorskip("h5py")
    pytest.importorskip("unienv_data")
    from unienv_sim import make_env
    from unienv_sim.conformance.scenes import contact_scene, initialize
    from unienv_sim.conformance.test_checkpoint import _assert_tree
    from unienv_sim.errors import UnsupportedError
    from unienv_sim.nodes import RecordingNode
    from unienv_sim.recording import Episode, NativeReplay

    scene = contact_scene()
    world = world_factory(scene, num_envs=2)
    recorder = RecordingNode(world, directory=tmp_path / "batch", level="L2", canonical=False)
    env = make_env(world, [recorder])
    try:
        with pytest.raises(UnsupportedError, match="cannot split a whole-batch checkpoint") as exc:
            env.reset()
        assert exc.value.items[0].rule_id == "world.native.batch_checkpoint"
    finally:
        env.close()
    world = world_factory(scene, num_envs=1)
    recorder = RecordingNode(world, directory=tmp_path / "one", level="L2", canonical=False)
    env = make_env(world, [recorder])
    try:
        env.reset()
        env.step(None)
        expected = world.state()
    finally:
        env.close()
    target = initialize(world_factory(scene, num_envs=1))
    with Episode(recorder.episodes[0]) as episode:
        assert episode.metadata["native_state"]["whole_batch"]
        replay = NativeReplay(target, episode, restore_render=False)
        replay.seek(0)
        _assert_tree(replay.state(), expected)


def test_native_checkpoint_refuses_unrecordable_physics_callback(world_factory):
    from unienv_sim import NativeElement
    from unienv_sim.conformance.scenes import contact_scene, initialize
    from unienv_sim.errors import UnsupportedError

    world = world_factory(contact_scene())
    world.scene.add(NativeElement("custom", "genesis:physics", "callback", callback=lambda ctx, el: None))
    initialize(world)
    with pytest.raises(UnsupportedError, match="cannot capture effects of unrecordable physics callbacks") as exc:
        world.native_state()
    assert exc.value.items[0].rule_id == "world.native.batch_checkpoint"


def test_native_checkpoint_refuses_slots(world_factory):
    from unienv_sim.errors import UnsupportedError

    body = Asset(AssetIR("box", "box", (_link("box"),)))
    slot = ObjectSlot("slot", [ObjectSpec("box", body)], mode="park")
    world = initialize(world_factory(SceneSpec(.02, slots=[slot]), num_envs=2))
    with pytest.raises(UnsupportedError, match="requires a rigid scene without slots") as exc:
        world.native_state()
    assert exc.value.items[0].rule_id == "world.native.batch_checkpoint"


def test_fused_checkpoint_retains_full_solver_arrays(genesis_device):
    from unienv_sim.conformance.scenes import contact_scene
    from unienv_sim_genesis import components
    from unienv_sim_genesis._upstream import batch_checkpoint, checkpoint_arrays

    world = make_world(contact_scene(), physics="genesis", device=genesis_device, num_envs=2,
                       options={"runtime_body_properties": True})
    try:
        initialize(world)
        codec = world._checkpoint_codec()
        for _ in range(50):
            world.step()
        components.BodyProperties(world).set("box", "mass", [[1.75], [2.5]])
        world.step()
        full = checkpoint_arrays(batch_checkpoint(world.native))
        boundary = world.native.rigid_solver.save_checkpoint(boundary_only=True).arrays
        assert "rigid_info.qpos" in boundary
        assert {"dyn_info.links.inertial_mass", "dyn_info.links.inertial_i"} <= full["solvers"]["RigidSolver"].keys() - boundary.keys()
        fast = codec._capture_scene()
        from unienv_sim.conformance._native_state_process import _flatten

        for (name, expected), (actual_name, value) in zip(_flatten(full), _flatten(fast), strict=True):
            assert name == actual_name
            assert expected.shape == value.shape and expected.dtype == value.dtype, name
            assert expected.tobytes() == value.tobytes(), name
    finally:
        world.close()


@pytest.mark.parametrize('route', ['genesis.raster', 'mujoco.filament'])
def test_optical_depth_unprojects_to_tilted_plate(route, world_factory):
    """Both native draw modes must use the same integer-centred OpenCV rays."""
    backend = route.split('.')[0]
    if backend == 'mujoco':
        pytest.importorskip('unienv_sim_mujoco')
        pytest.importorskip('mujoco', minversion='4.1.0')
    plate = Asset(AssetIR('plate', 'base', (box_link('base', (3., 3., .05)),)))
    obj = ObjectSpec('plate', plate, pose=Pose((0., 0., -.025)), fixed=True)
    cameras, rays_z = [], []
    y, x = np.mgrid[100:260, 230:410]
    for angle in (-.45, .45):
        c, s = np.cos(angle / 2), np.sin(angle / 2)
        # Tilt the camera about either axis: both components of the sample
        # position must be observable. Its origin is one metre above z=0.
        for k in (Intrinsics(266.86, 266.86, 320., 180.), Intrinsics(290., 271., 309.3, 195.6)):
            for quat, ray in (((s, c, 0., 0.), (y - k.cy) / k.fy), ((0., c, 0., s), (x - k.cx) / k.fx)):
                cameras.append(CameraSpec(f'cam{len(cameras)}', (640, 360), k, Pose((0., 0., 1.), quat),
                                          near=.01, far=20., outputs=dict.fromkeys(('depth', 'rgb', 'seg_link'), route)))
                rays_z.append(ray * np.sin(angle) - np.cos(angle))
    world = initialize(world_factory(SceneSpec(.02, objects=[obj], cameras=cameras), physics=backend))
    pipe = world.render_pipeline
    for camera, ray_z in zip(cameras, rays_z):
        labels = None
        for keys in (('depth',), ('depth', 'seg_link'), ('rgb', 'depth', 'seg_link')):
            frames, _ = pipe.render_with_rows({camera.name: keys})
            data = frames[camera.name]
            depth = host(data['depth'])[0, y, x]
            np.testing.assert_allclose(1. + depth * ray_z, 0., atol=.0001, rtol=0)
            if 'seg_link' in keys:
                ids = host(data['seg_link'])[0]
                assert (ids[y, x] > 0).all()
                if labels is not None:
                    np.testing.assert_array_equal(ids, labels)
                labels = ids.copy()
