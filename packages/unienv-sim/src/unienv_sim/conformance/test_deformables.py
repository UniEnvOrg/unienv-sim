"""Portable L0 state, reset isolation, and rigid link attachments."""
import numpy as np
import pytest

from unienv_sim import (Attachment, ClothGrid, DeformableMaterial, DeformableSpec, ObjectSpec,
                        ParticleBlock, PhysicsSpec, Pose, Rod, SceneSpec, VolumeGrid)
from unienv_sim.assets import initial_deformable_state
from unienv_sim.state import fields as f

from .render_probes import check_cloth_pixel, offset_cloth
from .pytest_plugin import probed_variants
from .scenes import asset, assert_close, assert_equal, host, initialize


MESHES = {"rod": Rod(.22, 5), "cloth": ClothGrid((.22, .19), (4, 3)),
          "volume": VolumeGrid((.22, .19, .17), (2, 2, 2))}


@pytest.mark.parametrize("kind", tuple(MESHES) + ("liquid", "granular", "snow", "elastoplastic"))
def test_deformable_l0_round_trip(create_world, sim_backend, physics, kind):
    caps = physics.capabilities
    mesh = kind in MESHES
    if kind not in (caps.deformables if mesh else caps.particles):
        pytest.skip(f"{kind} not declared")
    shape = MESHES[kind] if mesh else ParticleBlock((.20, .18, .16))
    d = DeformableSpec("soft", kind if mesh else "particles", shape, pose=Pose((.3, -.4, 1.)),
                       material=DeformableMaterial(radius=.007, thickness=.004, youngs_modulus=1e4),
                       **({} if mesh else dict(particle_kind=kind, max_particles=12, initial_particles=8)))
    world = create_world(SceneSpec(.01, physics=PhysicsSpec(gravity=(0, 0, 0)), deformables=[d]), num_envs=2)
    initialize(world)
    expected = initial_deformable_state(d, world.rest_geometry("soft"), host(world.sampled_scene().values["soft"]["pose"]))
    key = f.VERTEX_POS if mesh else f.PARTICLE_POS
    vel = f.VERTEX_VEL if mesh else f.PARTICLE_VEL
    orig = world.state()["soft"]
    assert orig.keys() == expected.keys() == world.state_space["soft"].keys()
    for field, value in orig.items():
        assert host(value).shape == world.state_space["soft"][field].shape
        assert_close(value, expected[field], rtol=0, atol=2e-5)
    mask = np.array([False, True])
    moved = {key: expected[key][1:].copy(), vel: expected[vel][1:].copy()}
    active = slice(None) if mesh else np.flatnonzero(expected[f.PARTICLE_ACTIVE][1])
    moved[key][:, active] += [.1, -.05, .09]
    moved[vel][:, active] = [.03, .02, -.01]
    if not mesh:
        moved[f.PARTICLE_ACTIVE] = expected[f.PARTICLE_ACTIVE][1:].copy()
        moved[f.PARTICLE_ACTIVE][0, 1] = False
        moved[f.PARTICLE_ACTIVE][0, -1] = True
        moved[key][0, -1] = [.4, -.5, 1.1]
        moved[vel][0, -1] = [.03, .02, -.01]
    from unienv_sim.plugins import resolve_component

    component_kind = "Deformables" if mesh else "Particles"
    assert component_kind in physics.components, f"{kind} needs the {component_kind} component"
    component = resolve_component(sim_backend, component_kind)(world, "soft_state")
    if mesh:
        assert component.rest_geometry("soft").signature == world.rest_geometry("soft").signature
    component.set("soft", moved, mask=mask)
    selected = component.get("soft", mask=mask)
    assert selected.keys() == moved.keys()
    for field in moved:
        if mesh or field == f.PARTICLE_ACTIVE:
            assert_close(selected[field], moved[field], atol=2e-5, rtol=0)
    got = world.state()["soft"]
    for field, value in moved.items():
        assert_close(host(got[field])[:1], expected[field][:1], atol=2e-5, rtol=0)
        if mesh or field == f.PARTICLE_ACTIVE:
            assert_close(host(got[field])[1:], value, atol=2e-5, rtol=0)
        else:
            assert_close(host(got[field])[1:][moved[f.PARTICLE_ACTIVE]], value[moved[f.PARTICLE_ACTIVE]], atol=2e-5, rtol=0)
    world.reset(mask=~mask)
    for field in moved:
        assert_equal(host(world.state()["soft"][field])[1:], host(got[field])[1:])
    world.reset(mask=mask)
    for field, value in expected.items():
        assert_close(world.state()["soft"][field], value, atol=2e-5, rtol=0)


@pytest.mark.parametrize("kind", tuple(MESHES))
def test_deformable_attachment_follows_link(create_world, physics, kind):
    if kind not in physics.capabilities.deformable_attachments:
        pytest.skip(f"{kind} attachments not declared")
    if kind not in physics.capabilities.deformable_fixed_attachment_motion:
        pytest.skip(f"{kind} cannot follow a fixed mount after a pose write")
    mount = ObjectSpec("mount", asset("box.urdf"), fixed=True, pose=Pose((-.3, 0, 1.)))
    d = DeformableSpec("soft", kind, MESHES[kind], pose=Pose((0, 0, 1.)),
                       attachments=[Attachment([0], "mount", "box")],
                       material=DeformableMaterial(radius=.006, thickness=.004, youngs_modulus=1e4))
    world = create_world(SceneSpec(.01, objects=[mount], deformables=[d]), num_envs=2)
    initialize(world)
    before = host(world.state()["soft"][f.VERTEX_POS]).copy()
    mask = np.array([False, True])
    world.write_state({"mount": {f.ROOT_POSE: [[-.3, .03, 1., 1., 0., 0., 0.]]}}, mask=mask)
    for _ in range(round(.12 / world.world_timestep)):
        world.step()
    after = host(world.state()["soft"][f.VERTEX_POS])
    assert np.isfinite(after).all()
    assert_close(after[:, 0] - before[:, 0], [[0., 0., 0.], [0., .03, 0.]], rtol=0, atol=.006)


@pytest.mark.parametrize("pairing", ("fused", "split"))
def test_deformable_surface_follows_state_and_labels(sim_backend, physics, pairing, request):
    from unienv_sim import CameraSpec, Intrinsics, make_world
    from unienv_sim.plugins import get_backend

    spec = get_backend(sim_backend)
    if pairing == "split" and not (sim_backend == "isaaclab" or
                                  ("mujoco" in spec.families and spec.render
                                   and "raytrace" in spec.render.capabilities.renderers)):
        pytest.skip("split mesh probe uses CPU MuJoCo physics and a supported external renderer")
    role = get_backend(sim_backend).render
    if role is None or not role.capabilities.deformable_surfaces and not any(
            v.deformable_surfaces for v in role.capabilities.variants.values()):
        pytest.skip("deformable surface rendering not declared")
    if "cloth" not in physics.capabilities.deformables:
        pytest.skip("requires cloth physics to probe rendering")
    d = DeformableSpec("soft", "cloth", ClothGrid((.5, .5), (4, 4)), pose=Pose((0., 0., 1.)), semantic="cloth")
    caps = role.capabilities
    cams = []
    for variant in probed_variants(caps):
        cfg = caps.for_variant(variant)
        outputs = [key for key in ("rgb", "depth", "seg_visual", "seg_entity", "seg_class")
                   if cfg.draws_deformable("cloth", key, split=pairing == "split")]
        if {"rgb", "depth"} <= set(outputs):
            cams.append(CameraSpec(variant, (64, 60), Intrinsics(60, 60, 32, 30),
                                   outputs=dict.fromkeys(outputs, f"{sim_backend}.{variant}")))
    if not cams:
        pytest.skip("needs deformable RGB and metric depth")
    placement = {}
    if pairing == "split" and sim_backend == "isaaclab":
        import importlib.util

        from unienv_sim import HostConfig

        anchor = request.config.getoption("--anchor-python")
        if anchor is not None:
            placement["physics_host"] = HostConfig(interpreter=anchor)
        elif importlib.util.find_spec("mujoco") is None or importlib.util.find_spec("mujoco.batch") is None:
            pytest.skip("split RTX test needs compatible MuJoCo; supply --anchor-python for a separate interpreter")
    world = make_world(SceneSpec(.01, deformables=[d], cameras=cams), render=sim_backend,
                       physics=sim_backend if pairing == "fused" else "mujoco", num_envs=2, **placement)
    try:
        initialize(world)
        mask = np.array([False, True])
        offset_cloth(world, "soft", mask, .40)
        frames = world.render_pipeline.render([c.name for c in cams])
        for name, im in frames.items():
            for level, label in (("visual", "soft/surface/surface"), ("entity", "soft"), ("class", "cloth")):
                if f"seg_{level}" not in im:
                    continue
                seg = host(im[f"seg_{level}"])
                labels = world.render_pipeline.segmentation_labels(name, level)
                assert labels[seg[0, 30, 32]] == labels[seg[1, 30, 55]] == label
                assert seg[1, 30, 32] == 0
            if "seg_visual" in im:
                check_cloth_pixel(world.render_pipeline, name, im, "soft", row=1, pixel=(55, 30),
                                  depth=1., atol=.03, background=(32, 30))
            np.testing.assert_allclose(host(im["depth"])[[0, 1], 30, [32, 55]], 1., rtol=0., atol=.03)
            rgb = host(im["rgb"])
            assert np.max(np.abs(rgb[1, 30, 55].astype(int) - rgb[1, 30, 32])) > 8
            camera = next(c for c in cams if c.name == name)
            assert host(im["depth"])[1, 30, 32] >= camera.far
        masked = world.render_pipeline.render([c.name for c in cams], mask=mask)
        for name, im in masked.items():
            for k in im:
                if k != "rgb":
                    assert_equal(im[k], frames[name][k][1:])
    finally:
        world.close()


def test_deformable_cloth_collides_with_rigid_support(create_world, physics):
    if "cloth" not in physics.capabilities.deformables:
        pytest.skip("cloth not declared")
    mount = ObjectSpec("support", asset("box.urdf"), fixed=True, pose=Pose((0., 0., .4)), scale=5.)
    sheet = DeformableSpec("sheet", "cloth", ClothGrid((.20, .20), (3, 3)), pose=Pose((0., 0., .95)),
                           material=DeformableMaterial(radius=.006, thickness=.004, youngs_modulus=1e4))
    world = create_world(SceneSpec(.004, objects=[mount], deformables=[sheet]), num_envs=2)
    initialize(world)
    world.write_state({"support": {f.ROOT_POSE: [[.7, 0., .4, 1., 0., 0., 0.]]}}, mask=np.array([True, False]))
    for _ in range(round(.40 / world.world_timestep)):
        world.step()
    height = host(world.state()["sheet"][f.VERTEX_POS])[..., 2]
    assert np.isfinite(height).all()
    print(f"cloth without/with support: maximum unsupported height {height[0].max():.6f} m, "
          f"minimum supported height {height[1].min():.6f} m")
    assert height[0].max() < .35
    assert height[1].min() > .54


def test_deformable_rod_cantilever_bends_without_stretching(create_world, physics, sim_backend, record_property):
    if "rod" not in physics.capabilities.deformable_attachments:
        pytest.skip("rod attachments not declared")
    from .deformable_cases import calibration_scene, material_for

    scene, _ = calibration_scene("rod_cantilever", material_for("rod_cantilever"))
    world = create_world(scene)
    initialize(world)
    rest = host(world.state()["sample"][f.VERTEX_POS]).copy()
    for _ in range(round(.2/world.world_timestep)):
        world.step()
    bent = host(world.state()["sample"][f.VERTEX_POS])
    assert np.isfinite(bent).all()
    np.testing.assert_array_less(bent[:, -1, 2], rest[:, -1, 2] - .005)
    rest_length = np.linalg.norm(np.diff(rest, axis=1), axis=-1)
    length = np.linalg.norm(np.diff(bent, axis=1), axis=-1)
    # The cantilever has axial constraints in flex and should not grow into
    # a falling chain even on a solver with compliant pin constraints.
    assert_close(length.sum(1), rest_length.sum(1), rtol=.12, atol=.003)
    if sim_backend == "genesis":
        from .parity_evidence import claim

        assert any(item["feature"] == "deformable.rod" and item["category"] == "approximated"
                   for item in world.build_report()["fallbacks"])
        record_property("parity", [claim("genesis:physics", "deformable.rod", "approximated")])


@pytest.mark.parametrize(("kind", "speed"), [("cloth", .25), ("volume", .25), ("volume", .50)])
def test_deformable_self_collision_separates_nearby_layers(create_world, sim_backend, physics, tmp_path, kind, speed):
    if kind not in physics.capabilities.deformable_self_collision:
        pytest.skip(f"{kind} self-collision not declared")
    from unienv_sim.assets.deformables import prepare_deformable_asset, rest_geometry

    sap = sim_backend == "genesis" and kind == "volume"
    if kind == "cloth":
        first = np.array([[-.05, -.05, 0], [.05, -.05, 0], [.05, .05, 0], [-.05, .05, 0]])
        elements = np.array([[0, 1, 2], [0, 2, 3]])
        # Close enough in XY for vertex-particle as well as surface contact.
        offset, radius, travel = (.001, .001, .010), .004, .044
    else:
        cube = DeformableSpec("cube", "volume", VolumeGrid((.04, .04, .04), (2, 2, 2)))
        rest = rest_geometry(prepare_deformable_asset(cube).ir, "volume")
        first, elements = rest.vertices, rest.elements
        # A 16 mm surface gap (8 radii) starts outside PhysX's volume
        # exclusion zone. Stop the test while the two cubes still overlap in XY.
        offset, radius, travel = (.005, .005, .056), .002, .032
        if sap:
            # SAP needs an interior vertex in each tetrahedron for nonzero pressure.
            first = np.vstack([rest.vertices, np.zeros((1, 3))])
            elements = np.column_stack([rest.faces, np.full(len(rest.faces), len(first) - 1)])
    second = first + offset
    path = tmp_path / "two_layers.npz"
    count = len(first)
    np.savez(path, vertices=np.concatenate((first, second)),
             elements=np.concatenate((elements, elements + count)))
    gaps = []
    for enabled in (False, True):
        sheet = DeformableSpec("sheet", kind, path, self_collision=enabled,
                               material=DeformableMaterial(radius=radius, thickness=.002))
        options = {"adapter": {"sap_self_contact": True}} if sap and enabled else {}
        world = create_world(SceneSpec(.004, physics=PhysicsSpec(gravity=(0, 0, 0)), deformables=[sheet]), options=options)
        try:
            initialize(world)
            velocity = np.zeros((world.batch_size, 2 * count, 3), dtype=np.float32)
            velocity[:, count:, 2] = -speed
            world.write_state({"sheet": {f.VERTEX_VEL: velocity}})
            samples = []
            for _ in range(round(travel / (speed * world.world_timestep))):
                world.step()
                z = host(world.state()["sheet"][f.VERTEX_POS])[0, :, 2]
                # Unlike mean height, this detects overlap between the layers.
                samples.append(z[count:].min() - z[:count].max())
            gaps.append(samples)
        finally:
            world.close()
    print(f"{kind} at {speed:g} m/s: strict gap off final={gaps[0][-1]:.6f} m; "
          f"on min={min(gaps[1]):.6f} m, final={gaps[1][-1]:.6f} m")
    assert gaps[0][-1] < -.005, gaps
    if sap:
        # Compliant pressure contact is not a hard separation constraint.
        assert min(gaps[1]) > .5 * min(gaps[0]), gaps
    else:
        assert min(gaps[1]) > -radius and gaps[1][-1] > 0., gaps


def test_deformable_volume_relaxes_after_compression(create_world, physics):
    if "volume" not in physics.capabilities.deformables:
        pytest.skip("volume not declared")
    block = DeformableSpec("block", "volume", VolumeGrid((.12, .12, .12), (2, 2, 2)),
                           material=DeformableMaterial(youngs_modulus=1e4, damping=.003))
    scene = SceneSpec(.004, physics=PhysicsSpec(gravity=(0, 0, 0)), deformables=[block])
    world = create_world(scene)
    initialize(world)
    compressed = host(world.state()["block"][f.VERTEX_POS]).copy()
    compressed[..., 2] *= .85
    world.write_state({"block": {f.VERTEX_POS: compressed}})
    for _ in range(round(.02/world.world_timestep)):
        world.step()
    points = host(world.state()["block"][f.VERTEX_POS])
    assert np.isfinite(points).all()
    assert np.all(np.ptp(points[..., 2], axis=1) > np.ptp(compressed[..., 2], axis=1) + .004)
