"""Genesis-specific tests not covered by the portable L0 probes."""

import numpy as np
import pytest

from unienv_sim import CameraSpec, ClothGrid, DeformableMaterial, DeformableSpec, Intrinsics, ParticleBlock
from unienv_sim import PhysicsSpec, Pose, SceneSpec, VolumeGrid, make_world
from unienv_sim.conformance.scenes import host, initialize
from unienv_sim.state import fields as f



def _particle(solver, *, radius=.025):
    return DeformableSpec("soft", "particles", ParticleBlock((.14, .14, .14)),
                          material=DeformableMaterial(radius=radius, overrides={"genesis": {"solver": solver}}),
                          max_particles=27, initial_particles=20, pose=Pose((-.1, 0, 1.)))


@pytest.mark.parametrize("model", ["pbd", "mpm"])
def test_alternative_liquid_solvers_keep_holes_and_reset_rows(model, genesis_device):
    torch = pytest.importorskip("torch")
    d = _particle(model)
    world = make_world(SceneSpec(.002, deformables=[d]), physics="genesis", device=genesis_device, num_envs=2)
    mask = np.array([True, False])
    try:
        initialize(world)
        start = world.state()["soft"]
        active = start[f.PARTICLE_ACTIVE][:1].clone()
        active[:, 3] = False
        active[:, 20] = True
        pos = start[f.PARTICLE_POS][:1].clone()
        pos[:, 20] = pos[:, 3] + .02
        world.write_state({"soft": {f.PARTICLE_ACTIVE: active, f.PARTICLE_POS: pos}}, mask=mask)
        for _ in range(4):
            world.step()
        changed = world.state(mask)["soft"]
        torch.testing.assert_close(changed[f.PARTICLE_ACTIVE], active)
        assert torch.isfinite(changed[f.PARTICLE_POS]).all()
        assert not torch.equal(changed[f.PARTICLE_POS], pos)
        world.reset(mask=~mask)
        for key, value in changed.items():
            torch.testing.assert_close(world.state(mask)["soft"][key], value, rtol=0, atol=0)
    finally:
        world.close()


@pytest.mark.parametrize("model", ["cloth", "volume"])
def test_canonical_descriptions_preserve_mesh_and_rest_lengths(world_factory, model):
    from unienv_sim.assets.deformables import prepare_deformable_asset, rest_geometry

    grid = ClothGrid((.28, .28), (4, 4)) if model == "cloth" else VolumeGrid((.1, .1, .1), (2, 2, 2))
    specs = [DeformableSpec(f"part{i}", model, grid, pose=Pose((.4 * i, 0., .5)),
                            self_collision=model == "cloth" and i == 0) for i in range(2)]
    rest = rest_geometry(prepare_deformable_asset(specs[0]).ir, model)
    sim = initialize(world_factory(SceneSpec(.002, deformables=specs))).native.sim
    assert sim.n_entities == 2
    if model == "cloth":
        from genesis.utils.misc import qd_to_torch

        solver = sim.pbd_solver
        particles = solver.pbd_info.particles
        tags = host(qd_to_torch(particles.pos0 if hasattr(particles, "pos0") else particles.pos_rest, copy=True))
        # Rest tags translate the first connected panel, collapse the second (no self contact).
        stride = .28 + 2 * solver.particle_size
        expected = rest.vertices + (.4 + .28 + stride, 0., .5)
        np.testing.assert_allclose(tags[:16], expected, atol=1e-7)
        np.testing.assert_allclose(tags[16:], np.tile((.4 + .14 + 2 * stride, 0., 0.), (16, 1)), atol=1e-7)
        assert (solver.n_particles, solver.n_edges, solver.n_inner_edges) == (32, 66, 42)
    else:
        solver = sim.fem_solver
        assert (solver.n_vertices, solver.n_elements, solver.n_surfaces) == (16, 12, 24)
    for spec, entity in zip(specs, solver.entities, strict=True):
        desc = entity.desc
        if model == "cloth":
            np.testing.assert_array_equal(desc.mesh.faces, rest.faces)
            verts = desc.init_particles
            rest_lengths = ((desc.edges_len0, desc.inner_edges_len0) if hasattr(desc, "edges_len0") else
                            (desc.edges_len_rest, desc.inner_edges_len_rest))
            for edges, lengths in zip((desc.edges, desc.inner_edges[:, 2:]), rest_lengths, strict=True):
                np.testing.assert_array_equal(lengths, np.linalg.norm(verts[edges[:, 0]] - verts[edges[:, 1]], axis=1))
        else:
            np.testing.assert_array_equal(desc.elems, rest.elements)
            np.testing.assert_array_equal(desc.vgeoms[0].sim_verts_idx, np.arange(len(rest.vertices)))
            verts = desc.init_positions
        np.testing.assert_allclose(verts, rest.vertices + spec.pose.position, atol=1e-7)


@pytest.mark.parametrize("model", ["cloth", "volume", "sph"])
def test_native_masked_soft_reset_preserves_other_rows(world_factory, model):
    spec = (_particle("sph") if model == "sph" else
            DeformableSpec("soft", model,
                           ClothGrid((.15, .15), (3, 3)) if model == "cloth" else VolumeGrid((.1, .1, .1), (2, 2, 2)),
                           pose=Pose((0., 0., .5))))
    world = initialize(world_factory(SceneSpec(.004, deformables=[spec]), num_envs=2))
    snapshot = lambda: {k: host(v).copy() for k, v in world.state()["soft"].items()}
    start = snapshot()
    for _ in range(4):
        world.step()
    moved = snapshot()
    position = f.PARTICLE_POS if model == "sph" else f.VERTEX_POS
    assert not np.array_equal(moved[position][1], start[position][1])
    world.reset(mask=np.array([True, False]))
    for key, value in snapshot().items():
        np.testing.assert_array_equal(value[0], start[key][0], err_msg=f"{model} {key}: reset row")
        np.testing.assert_array_equal(value[1], moved[key][1], err_msg=f"{model} {key}: untouched row")


def test_mpm_l2_roundtrip_is_packed_and_leaves_other_rows_untouched(genesis_device):
    torch = pytest.importorskip("torch")
    d = _particle("mpm")
    world = make_world(SceneSpec(.002, deformables=[d]), physics="genesis", device=genesis_device, num_envs=2)
    mask = np.array([False, True])
    try:
        initialize(world)
        whole = world.state(include_native=True)[f.NATIVE]["genesis"]
        assert set(whole) == {"mpm"}  # the adapter only offers full snapshots for rigid scenes
        initial = whole["mpm"]
        saved = world.state(mask, include_native=True)
        saved[f.NATIVE]["genesis"]["mpm"]["C"][..., 0, 1] = .125
        saved[f.NATIVE]["genesis"]["mpm"]["F"][..., 0, 0] = .96
        saved[f.NATIVE]["genesis"]["mpm"]["Jp"].fill_(.97)
        world.write_state(saved, mask)
        actual = world.state(include_native=True)[f.NATIVE]["genesis"]["mpm"]
        for key in actual:
            torch.testing.assert_close(actual[key][:1], initial[key][:1], rtol=0, atol=0)
            torch.testing.assert_close(actual[key][1:], saved[f.NATIVE]["genesis"]["mpm"][key], rtol=0, atol=0)
        world.reset(mask=~mask)
        for key, value in world.state(mask, include_native=True)[f.NATIVE]["genesis"]["mpm"].items():
            torch.testing.assert_close(value, saved[f.NATIVE]["genesis"]["mpm"][key], rtol=0, atol=0)
        assert f.NATIVE not in world.record_state()["physics"]
    finally:
        world.close()


@pytest.mark.parametrize("model", ["cloth", "volume", "sph", "mpm", "pbd"])
@pytest.mark.parametrize("variant", ["raster", pytest.param("nyx", marks=[pytest.mark.gpu, pytest.mark.nyx])])
def test_deformable_render_honors_live_state(model, variant, genesis_device):
    torch = pytest.importorskip("torch")
    device = genesis_device
    if variant == "nyx" and model == "pbd":
        pytest.skip("Nyx does not reconstruct PBD liquid")
    if model == "cloth":
        d = DeformableSpec("soft", model, ClothGrid((.28, .28), (4, 4)), pose=Pose((0., 0., 1.)))
    elif model == "volume":
        d = DeformableSpec("soft", model, VolumeGrid((.2, .2, .2), (2, 2, 2)), pose=Pose((0., 0., 1.)))
    else:
        d = _particle(model, radius=.029)
    outputs = {"rgb": f"genesis.{variant}"}
    if variant == "raster":
        outputs.update(depth="genesis.raster", seg_visual="genesis.raster", seg_entity="genesis.raster")
    cam = CameraSpec("cam", (64, 60), Intrinsics(60, 60, 32, 30), outputs=outputs)
    scene = SceneSpec(.01, deformables=[d], cameras=[cam], physics=PhysicsSpec(gravity=(0., 0., 0.)))
    world = make_world(scene, physics="genesis", device=device, num_envs=2)
    try:
        initialize(world)
        pipe = world.render_pipeline
        original = pipe.render(["cam"])["cam"]
        key = f.VERTEX_POS if d.representation != "particles" else f.PARTICLE_POS
        rows = np.array([False, True])
        p = world.state(rows)["soft"][key].clone()
        p[..., 0] += .33
        # Render again without stepping, so stale sensor and reconstruction data are exposed.
        world.write_state({"soft": {key: p}}, rows)
        moved = pipe.render(["cam"], mask=rows)["cam"]
        if variant == "raster":
            assert original["seg_visual"][1].any() and moved["seg_visual"][0].any()
            assert (moved["seg_visual"][0] != original["seg_visual"][1]).any()
            assert torch.isfinite(moved["depth"]).any()
            torch.testing.assert_close(moved["seg_entity"].bool(), moved["seg_visual"].bool())
        else:
            assert (moved["rgb"][0].float() - original["rgb"][1].float()).abs().mean() > .1
    finally:
        world.close()


def test_split_genesis_raster_uses_canonical_volume_state(genesis_device):
    pytest.importorskip("torch")
    if genesis_device != "cpu":
        pytest.skip("Run the CPU split test in a CPU Genesis process")
    d = DeformableSpec("soft", "volume", VolumeGrid((.20, .20, .20), (2, 2, 2)), pose=Pose((0., 0., 1.)))
    cam = CameraSpec("cam", (64, 60), Intrinsics(60, 60, 32, 30), outputs={"seg_visual": "genesis.raster"})
    scene = SceneSpec(.01, deformables=[d], cameras=[cam], physics=PhysicsSpec(gravity=(0., 0., 0.)))
    pytest.importorskip("mujoco")
    world = make_world(scene, physics="mujoco", render="genesis", device="cpu", num_envs=2)
    try:
        initialize(world)
        before = world.render_pipeline.render(["cam"])["cam"]["seg_visual"].clone()
        assert before[:, 30, 32].all()
        mask = np.array([True, False])
        p = world.state(mask)["soft"][f.VERTEX_POS].copy()
        p[..., 0] += .35
        world.write_state({"soft": {f.VERTEX_POS: p}}, mask=mask)
        after = world.render_pipeline.render(["cam"])["cam"]["seg_visual"]
        assert after[0, 30, 32] == 0 and after[0, 30, 53] == before[0, 30, 32]
        assert (after[1] == before[1]).all()
    finally:
        world.close()


def test_mpm_rejects_out_of_grid_initial_particles_at_build(genesis_device):
    world = make_world(SceneSpec(.002, deformables=[_particle("mpm")]), physics="genesis", device=genesis_device,
                       options={"mpm": {"lower_bound": (-1., -1., -1.), "upper_bound": (1., 1., .5)}})
    try:
        with pytest.raises(ValueError, match="outside the grid stencil"):
            initialize(world)
    finally:
        world.close()


def test_authored_sph_dam_break_spreads(genesis_device):
    from unienv_sim.conformance.deformable_cases import material_for, trace

    front = trace("genesis", "dam_break", material_for("dam_break"), device=genesis_device)[:, 0]
    assert np.isfinite(front).all()
    assert front[-1] > .35  # metres, not just a few particles falling vertically


@pytest.mark.parametrize("dtype", [np.float32, np.float64])
def test_build_particle_bounds_match_materialized_state(dtype):
    pytest.importorskip("genesis")
    from dataclasses import replace
    from types import SimpleNamespace

    from unienv_sim.assets.deformables import initial_deformable_state
    from unienv_sim_genesis._soft import _particle_bounds

    rng = np.random.default_rng(246)
    vertices = rng.normal(size=(120, 3)).astype(dtype)
    poses = rng.normal(size=(350, 7)).astype(dtype)  # crosses the rotation scratch boundary
    poses[:, 3:] /= np.linalg.norm(poses[:, 3:], axis=-1, keepdims=True)
    spec = _particle("mpm")
    # Include the padding and inactive points that the builder must ignore.
    for n, authored, shared_orientation in [(0, 80, True), (80, 96, False), (80, 96, True)]:
        if shared_orientation:
            poses[:, 3:] = poses[0, 3:]
        sampled = initial_deformable_state(replace(spec, max_particles=256, initial_particles=n),
                                          SimpleNamespace(vertices=vertices[:authored]), poses)
        active = sampled[f.PARTICLE_ACTIVE]
        points = sampled[f.PARTICLE_POS][active] if n else poses[:, :3]
        lo, hi = _particle_bounds(vertices[:n], poses)
        np.testing.assert_array_equal(lo, points.min(0))
        np.testing.assert_array_equal(hi, points.max(0))


def test_default_hash_grid_caps_and_rounds_bucket_count():
    import math

    pytest.importorskip("genesis")
    from unienv_sim_genesis._soft import default_hash_grid

    for model, cell, buckets in (("pbd", .0625, 6), ("sph", .1, 4)):
        widths = default_hash_grid(model, 27, {"particle_size": .05})
        assert tuple(math.ceil(width / cell) for width in widths) == (buckets,) * 3
    cell = .0125
    widths = default_hash_grid("pbd", 1, {})
    assert tuple(math.ceil(width / cell) for width in widths) == (8,) * 3


@pytest.mark.parametrize(('model', 'options', 'cells', 'cell_size'), [
    ('pbd', {}, [6] * 3, .0625),
    ('pbd', {'pbd': {'hash_grid_res': (.27, .39, .57)}}, [5, 7, 10], .0625),
])
def test_hash_grid_is_bounded_and_reported(model, options, cells, cell_size, genesis_device):
    world = make_world(SceneSpec(.002, deformables=[_particle(model)]), physics='genesis', device=genesis_device,
                       num_envs=2, options=options)
    try:
        initialize(world)
        info = world.build_report()['genesis_hash_grids'][model]
        assert info['source'] == ('option' if options else 'auto')
        assert info['hash_grid_cells'] == cells
        assert info['hash_grid_slots'] == np.prod(cells)
        assert info['hash_grid_cell_size_m'] == pytest.approx(cell_size)
    finally:
        world.close()


def test_genesis_ledger_reports_cloth_and_particle_native_rest_geometry(genesis_device):
    cloth = DeformableSpec("cloth", "cloth", ClothGrid((.28, .28), (4, 4)), pose=Pose((0., 0., 1.)))
    world = make_world(SceneSpec(.002, deformables=[cloth, _particle("mpm")]),
                       physics="genesis", device=genesis_device)
    try:
        initialize(world)
        rows = world.build_report()["deformables"]
        for name, solver in (("cloth", "pbd"), ("soft", "mpm")):
            row = rows[name]
            assert row["solver"] == solver and row["topology"] == "exact"
            assert row["coupler"] == "legacy" and row["coupling"] == "two_way"
            assert row["rest_geometry"] == world.rest_geometry(name).signature
            assert ("deformable.material.pbd" in {item["rule_id"] for item in row["fallbacks"]}) == (name == "cloth")
    finally:
        world.close()
def test_rod_beam_build_report(world_factory):
    from dataclasses import replace

    from unienv_sim.conformance.deformable_cases import calibration_scene, material_for

    material = replace(material_for("rod_cantilever"), youngs_modulus=1e5)
    scene, _ = calibration_scene("rod_cantilever", material)
    world = world_factory(scene)
    initialize(world)
    report = world.build_report()
    row = report["deformables"]["sample"]
    assert row["topology"] == "approximated"
    assert len(row["vertex_map"]["native_vertex_ids"]) == 7
    assert sum(row["vertex_map"]["weights"]) == 1
    assert any(i["feature"] == "deformable.rod" and i["category"] == "approximated" for i in report["fallbacks"])

    rest = host(world.state()["sample"][f.VERTEX_POS]).copy()
    for _ in range(round(.2 / world.world_timestep)):
        world.step()
    bent = host(world.state()["sample"][f.VERTEX_POS])
    assert np.all(rest[:, -1, 2] - bent[:, -1, 2] > .005)
    l0 = np.linalg.norm(np.diff(rest, axis=1), axis=-1).sum(axis=1)
    l1 = np.linalg.norm(np.diff(bent, axis=1), axis=-1).sum(axis=1)
    np.testing.assert_allclose(l1 / l0, 1., rtol=0., atol=.02)


@pytest.mark.parametrize("model,rung", [("mpm", "approximated"), ("pbd", "mapped")])
def test_particle_attachment_preserves_link_offset(world_factory, model, rung):
    from dataclasses import replace
    from unienv_sim import Attachment
    from unienv_sim.assets import Box
    from unienv_sim.conformance.deformable_cases import _body

    mount = _body("mount", Box((.02, .02, .02)), (-.20, 0, .4))
    particles = replace(_particle(model), attachments=[Attachment([0], "mount", "body")])
    scene = SceneSpec(.002, objects=[mount], deformables=[particles], physics=PhysicsSpec(gravity=(0., 0., 0.)))
    world = world_factory(scene, num_envs=2)
    initialize(world)
    key = particles.name
    initial = host(world.state()[key]["pos"]).copy()
    pose = host(world.state()["mount"]["root_pose"]).copy()
    pose[0, 2] += .04
    for _ in range(120):
        world.write_state({"mount": {"root_pose": pose}})
        world.step()
    delta = host(world.state()[key]["pos"]) - initial
    assert delta[0, 0, 2] > .03
    assert abs(delta[1, 0, 2]) < .006
    assert any(i["feature"] == "deformable.attachment" and i["category"] == rung
               for i in world.build_report()["fallbacks"])


@pytest.mark.parametrize("case", ["second", "tilted", "movable"])
def test_sap_ground_refusals(world_factory, case, tmp_path):
    from dataclasses import replace

    from unienv_sim import Asset, ObjectSpec
    from unienv_sim.assets import AssetIR, CollisionGeom, Inertial, Link, Plane
    from unienv_sim.assets.deformables import prepare_deformable_asset, rest_geometry
    from unienv_sim.errors import UnsupportedError

    grid = DeformableSpec("sample", "volume", VolumeGrid((.1, .1, .1), (2, 2, 2)))
    rest = rest_geometry(prepare_deformable_asset(grid).ir, "volume")
    source = tmp_path / "cube.npz"
    np.savez(source, vertices=np.vstack([rest.vertices, np.zeros((1, 3))]),
             tets=np.column_stack([rest.faces, np.full(len(rest.faces), len(rest.vertices))]))
    volume = replace(grid, asset=str(source), self_collision=True)
    tilt = Pose(quat=(2**-.5, 2**-.5, 0., 0.)) if case == "tilted" else Pose()
    # Give the moving link valid mass properties so only the SAP ground rule can reject it.
    inertia = Inertial(1., inertia=(.01, .01, .01, 0., 0., 0.)) if case == "movable" else None
    link = Link("floor", inertial=inertia, collisions=(CollisionGeom("ground", Plane(), tilt),))
    plane = Asset(AssetIR("plane", "floor", (link,)))
    floor = ObjectSpec("floor", plane, fixed=case != "movable")
    objects = [floor, replace(floor, name="extra")] if case == "second" else [floor]
    detail = {"second": "only one fixed upward", "tilted": "must face up", "movable": "must be fixed"}
    with pytest.raises(UnsupportedError, match=rf"sap_self_contact:.*{detail[case]}") as error:
        initialize(world_factory(SceneSpec(.002, objects=objects, deformables=[volume]), options={"sap_self_contact": True}))
    assert error.value.items[0].category == "refused"


def test_sap_native_terrain_refusal(genesis_device):
    from types import SimpleNamespace

    import genesis as gs
    from unienv_sim.errors import UnsupportedError
    from unienv_sim_genesis._native_options import validate_native_sap_ground

    terrain = SimpleNamespace(type=gs.GEOM_TYPE.TERRAIN, entity=SimpleNamespace(name="native_terrain"))
    scene = SimpleNamespace(options=SimpleNamespace(coupler=gs.options.SAPCouplerOptions()),
                            rigid_solver=SimpleNamespace(entities=[SimpleNamespace(geoms=[terrain])]))
    with pytest.raises(UnsupportedError, match="terrain is not supported"):
        validate_native_sap_ground(scene, gs)


def test_volume_self_contact_is_opt_in_at_default_precision(world_factory, tmp_path):
    from dataclasses import replace

    import genesis as gs
    from unienv_sim.assets.deformables import prepare_deformable_asset, rest_geometry
    from unienv_sim.errors import UnsupportedError

    grid = DeformableSpec("sample", "volume", VolumeGrid((.12, .12, .12), (2, 2, 2)),
                          material=DeformableMaterial(youngs_modulus=20_000))
    rest = rest_geometry(prepare_deformable_asset(grid).ir, "volume")
    # Every tetrahedron spans a surface triangle and the interior node;
    # the hydroelastic pressure field is nonzero in each tetrahedron.
    cube = np.vstack([rest.vertices, np.zeros((1, 3))])
    vertices = np.concatenate([cube + (x, 0., .5) for x in (-.063, .063)])
    n = len(cube)
    tets = np.column_stack([rest.faces, np.full(len(rest.faces), n - 1)])
    source = tmp_path / "two_cubes.npz"
    np.savez(source, vertices=vertices, tets=np.concatenate([tets, tets + n]))
    volume = replace(grid, asset=str(source), self_collision=True)
    scene = SceneSpec(.002, deformables=[volume], physics=PhysicsSpec(gravity=(0., 0., 0.)))
    with pytest.raises(UnsupportedError, match=r"volume self_collision.*sap_self_contact") as error:
        initialize(world_factory(scene))
    assert error.value.items[0].category == "refused"
    hull = replace(volume, asset=VolumeGrid((.1, .1, .1), (2, 2, 2)))
    with pytest.raises(UnsupportedError, match="interior vertex"):
        initialize(world_factory(SceneSpec(.002, deformables=[hull]), options={"sap_self_contact": True}))
    world = initialize(world_factory(scene, options={"sap_self_contact": True}, num_envs=2))
    assert gs.np_float == np.float32
    assert isinstance(world.native.options.coupler, gs.options.SAPCouplerOptions)
    assert world.native.options.coupler.enable_fem_self_collision
    decision, = [i for i in world.build_report()["decisions"] if i["rule_id"] == "deformable.genesis.sap_self_contact"]
    assert decision["category"] == "native" and decision["opted_in"]

    velocities = np.zeros((1, 2 * n, 3), dtype=np.float32)
    velocities[0, :n, 0], velocities[0, n:, 0] = 1., -1.
    world.write_state({"sample": {f.VERTEX_VEL: velocities}}, mask=np.array([True, False]))
    gap = []
    for _ in range(15):
        world.step()
        pos = host(world.state()["sample"][f.VERTEX_POS])
        gap.append(pos[:, n:, 0].min(axis=1) - pos[:, :n, 0].max(axis=1))
    # Unconstrained cubes would interpenetrate by 54 mm. SAP's compliant
    # response limits that penetration; the unforced row keeps its 6 mm gap.
    assert -0.018 < min(x[0] for x in gap) < .005
    np.testing.assert_allclose(np.asarray(gap)[:, 1], .006, atol=.0001, rtol=0)


def test_sph_attachment_is_refused(world_factory):
    from dataclasses import replace
    from unienv_sim import Attachment
    from unienv_sim.assets import Box
    from unienv_sim.conformance.deformable_cases import _body
    from unienv_sim.errors import UnsupportedError

    mount = _body("mount", Box((.02, .02, .02)), (-.20, 0, .4))
    particles = replace(_particle("sph"), attachments=[Attachment([0], "mount", "body")])
    with pytest.raises(UnsupportedError, match="SPH has no particle attachment") as error:
        initialize(world_factory(SceneSpec(.002, objects=[mount], deformables=[particles])))
    assert error.value.items[0].category == "refused"


def test_rod_large_bend_rotates_sections(world_factory):
    from unienv_sim.conformance.deformable_cases import calibration_scene, material_for
    from unienv_sim_genesis._rod import _signed_volume

    scene, _ = calibration_scene("rod_cantilever", material_for("rod_cantilever"))
    world = initialize(world_factory(scene))
    beam = world._soft["sample"].beam
    before = host(world.state()["sample"][f.VERTEX_POS]).copy()
    angles = np.linspace(0, np.deg2rad(160), before.shape[1])
    radius = .24 / angles[-1]
    bent = before[:, :1] + radius * np.stack((np.sin(angles), np.zeros_like(angles), 1. - np.cos(angles)), -1)
    world.write_state({"sample": {f.VERTEX_POS: bent}})
    np.testing.assert_allclose(host(world.state()["sample"][f.VERTEX_POS]), bent, atol=3e-7, rtol=0)
    pos = beam.native.get_verts_pos()
    assert (host(_signed_volume(pos[:, beam.tets]) * beam.rest_sign) > 0).all()


@pytest.mark.parametrize("invalid", ["1000", True, 0., float("inf")])
def test_mpm_attachment_stiffness_validation(invalid):
    from dataclasses import replace

    from unienv_sim_genesis._soft import _material

    spec = _particle("mpm")
    material = replace(spec.material, overrides={"genesis": {"solver": "mpm", "attachment_stiffness": invalid}})
    with pytest.raises(ValueError, match="attachment_stiffness.*finite positive"):
        _material(replace(spec, material=material))


def test_raster_deformable_shading_pixels_and_flat_override(world_factory, tmp_path):
    from PIL import Image
    from unienv_sim import DistantLight, DomeLight, Lighting

    light = Lighting(lights=[DistantLight("angled", pose=Pose(quat=(.9238795325, -.2705980501, .2705980501, 0)),
                                         illuminance=1700., cast_shadows=False)], dome=DomeLight(intensity=120.))
    deformable = DeformableSpec("patch", "cloth", ClothGrid((.62, .58), (8, 8)), pose=Pose((0., 0., .7)),
                                color=(.34, .66, .93, 1.))
    outputs = dict.fromkeys(("rgb", "depth", "seg_entity"), "genesis.raster")
    camera = CameraSpec("cam", (240, 216), Intrinsics(248., 248., 120., 108.),
                        pose=Pose((0., 0., 1.64), (0., 1., 0., 0.)), outputs=outputs)
    scene = SceneSpec(.01, deformables=[deformable], cameras=[camera], lighting=light,
                      physics=PhysicsSpec(gravity=(0., 0., 0.)))
    results = {}
    for mode in (None, "smooth", "flat"):
        options = {} if mode is None else {"deformable_shading": mode}
        world = world_factory(scene, render="genesis", render_options={"genesis": options})
        initialize(world)
        try:
            pipe = world.render_pipeline
            # Render once before deforming; require normals to follow the live
            # geometry, not just the initial normals used to create the mesh.
            pipe.render(["cam"])
            vertices = host(world.state()["patch"][f.VERTEX_POS]).copy()
            x, y = vertices[..., 0], vertices[..., 1]
            vertices[..., 2] += .092 * np.sin(12 * x + .46) * np.cos(8 * y - .31) + .035 * np.sin(17 * y)
            world.write_state({"patch": {f.VERTEX_POS: vertices}})
            results[mode] = {key: host(value)[0].copy() for key, value in pipe.render(["cam"])["cam"].items()}
            assert pipe.output_metadata("cam", "rgb")["deformable_shading"] == (mode or "smooth")
            Image.fromarray(results[mode]["rgb"]).save(tmp_path / f"genesis-raster-{mode or 'default'}.png")
        finally:
            world.close()

    default, smooth, flat = (results[k] for k in (None, "smooth", "flat"))
    np.testing.assert_array_equal(default["rgb"], smooth["rgb"])
    np.testing.assert_array_equal(smooth["seg_entity"], flat["seg_entity"])
    np.testing.assert_allclose(smooth["depth"], flat["depth"], atol=1e-5, rtol=0)
    cloth = smooth["seg_entity"] > 0
    assert np.count_nonzero(cloth) > 1_000
    contrast = np.abs(smooth["rgb"].astype(float) - flat["rgb"])[cloth]
    assert np.count_nonzero(contrast.max(axis=-1) >= 3) > 500
    assert contrast.mean() > 2.


@pytest.mark.gpu
@pytest.mark.nyx
def test_nyx_refuses_flat_deformable_shading(world_factory):
    patch = DeformableSpec("patch", "cloth", ClothGrid((.3, .3), (4, 4)), pose=Pose((0., 0., 1.)))
    camera = CameraSpec("cam", (32, 32), Intrinsics(32., 32., 16., 16.), outputs={"rgb": "genesis.nyx"})
    scene = SceneSpec(.01, deformables=[patch], cameras=[camera])
    with pytest.raises(ValueError, match="flat deformable shading is only supported by raster"):
        initialize(world_factory(scene, render="genesis", render_options={"genesis": {"deformable_shading": "flat"}}))


def test_pbd_cloth_contact_thickness(world_factory):
    from unienv_sim.errors import UnsupportedError

    cloth = DeformableSpec('sheet', 'cloth', ClothGrid((.1, .1), (3, 3)),
                           material=DeformableMaterial(thickness=.001, contact_thickness=.008))
    scene = SceneSpec(.002, deformables=[cloth])
    with pytest.raises(UnsupportedError, match='contact_thickness'):
        world_factory(scene, options={'pbd': {'particle_size': .02}}).reload()
    world = initialize(world_factory(scene))
    assert world.native.options.pbd.particle_size == pytest.approx(.008)
