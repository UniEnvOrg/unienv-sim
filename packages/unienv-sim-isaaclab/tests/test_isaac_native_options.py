
import pytest

from unienv_sim import PhysicsSpec, make_world
from unienv_sim.conformance.scenes import arm_scene, initialize


@pytest.mark.gpu
def test_native_solver_values(isaac_backend, isaac_world, caplog):
    backend = isaac_backend
    scene = arm_scene()
    group, values = {
        "isaaclab-newton": ("solver", {"iterations": 21, "cone": "elliptic"}),
        "ovphysx": ("ovphysx", {"enable_enhanced_determinism": True, "enable_external_forces_every_iteration": False}),
    }[backend]
    scene.physics = PhysicsSpec(backends={backend: {group: values}})
    world = isaac_world(scene, physics=backend)
    initialize(world)
    world.step()
    native = world.native.cfg.physics
    if backend == "ovphysx":
        path = world.native.cfg.physics_prim_path
        prim = world.native.stage.GetPrimAtPath(path)
        assert prim.GetAttribute("physxScene:enableEnhancedDeterminism").Get()
        assert not prim.GetAttribute("physxScene:enableExternalForcesEveryIteration").Get()
        expected = values
    else:
        assert native.solver_cfg.iterations == 21 and native.solver_cfg.cone == "elliptic"
        expected = values
    report = world.build_report()["native_options"]["physics"]["effective"]
    assert {key: report[group][key] for key in expected} == expected
    if backend == "isaaclab-newton":
        assert report["newton_contact_pipeline"] == "mujoco"
        assert report["newton_contact_capacity"] == report["newton_contact_floor"] == 128
        assert report["newton_contact_capacity_source"] == "static"
        assert report["newton_contact_s0_peak"] == 0
        assert report["newton_contact_probe_seconds"] > 0
        assert not report["newton_contact_rebuilt"] and report["newton_contact_rebuild_seconds"] == 0
        assert report["newton_contact_first_step_peak"] == 0
        assert report["newton_constraint_first_step_peak"] >= 0
        assert not any("first step used" in m for m in caplog.messages)


@pytest.mark.gpu
@pytest.mark.physx
@pytest.mark.parametrize("solver", ["PGS", "TGS"])
def test_ovphysx_solver_type(isaac_backend, isaac_world, solver):
    scene = arm_scene()
    scene.physics = PhysicsSpec(backends={"ovphysx": {"ovphysx": {"solver_type": solver}}})
    world = initialize(isaac_world(scene, physics=isaac_backend))
    world.step()
    prim = world.native.stage.GetPrimAtPath(world.native.cfg.physics_prim_path)
    attr = prim.GetAttribute("physxScene:solverType")
    assert attr.HasAuthoredValueOpinion() and attr.Get() == solver


def test_ovphysx_invalid_solver_type():
    scene = arm_scene()
    scene.physics = PhysicsSpec(backends={"ovphysx": {"ovphysx": {"solver_type": 2}}})
    world = make_world(scene, physics="ovphysx")
    try:
        with pytest.raises(ValueError, match=r"solver_type.*expected one of"):
            world.freeze_scene()
    finally:
        world.close()


def test_newton_removed_solver_interval():
    scene = arm_scene()
    scene.physics = PhysicsSpec(backends={"isaaclab-newton": {"solver": {"update_data_interval": 1}}})
    world = make_world(scene, physics="isaaclab-newton")
    with pytest.raises(ValueError, match="update_data_interval"):
        world.freeze_scene()


@pytest.mark.gpu
@pytest.mark.newton
def test_mjwarp_options_preserved_with_deformable(isaac_backend, isaac_world):
    from isaaclab_newton.physics.coupling import CouplerProxyCfg
    from isaaclab_newton.physics import MJWarpSolverCfg, VBDSolverCfg
    from unienv_sim import ClothGrid, DeformableSpec, Pose

    scene = arm_scene()
    scene.deformables = [DeformableSpec("sheet", "cloth", ClothGrid((.1, .1), (3, 3)), pose=Pose((0, 2, 1)))]
    scene.physics = PhysicsSpec(backends={isaac_backend: {"solver": {"iterations": 21, "cone": "elliptic"}}})
    world = isaac_world(scene, physics=isaac_backend)
    initialize(world)
    world.step()
    cfg = world.native.cfg.physics.solver_cfg
    assert isinstance(cfg, CouplerProxyCfg)
    assert isinstance(cfg.entries[0].solver_cfg, MJWarpSolverCfg)
    assert isinstance(cfg.entries[1].solver_cfg, VBDSolverCfg)
    assert cfg.entries[0].solver_cfg.iterations == 21
    assert cfg.entries[0].solver_cfg.cone == "elliptic"
    effective = world.build_report()["native_options"]["physics"]["effective"]
    assert effective["solver_family"] == "mjwarp+vbd_proxy"
    assert effective["solver"]["iterations"] == 21


def test_newton_multiccd_warning_uses_solver_step_once_per_world(caplog):
    from types import SimpleNamespace

    from unienv_sim_isaaclab._native_options import _newton_report

    solver = SimpleNamespace(enable_multiccd=False, use_mujoco_contacts=True, nconmax=None)
    for _ in range(2):
        world = SimpleNamespace(options={}, world_timestep=.005, _warned_multiccd_step=False, _entries={}, _limit_count=0)
        solver.enable_multiccd = False
        _newton_report(world, solver, 1)
        solver.enable_multiccd = True
        _newton_report(world, solver, 2)
        _newton_report(world, solver, 4)
        assert not caplog.records
        _newton_report(world, solver, 1)
        _newton_report(world, solver, 1)
        message, = caplog.messages
        assert "multiCCD" in message and "6 mm in a 200-pose park-slot study at 5 ms" in message
        assert "2.5 ms or less" in message
        caplog.clear()


@pytest.mark.gpu
@pytest.mark.newton
def test_newton_mesh_multiccd_manifold(isaac_backend):
    """Isolate upstream contact generation with two slightly tilted 20 mm mesh cubes."""
    import mujoco as mj
    import mujoco_warp as mjw
    import warp as wp

    model = mj.MjModel.from_xml_string("""<mujoco>
      <option><flag multiccd="enable" nativeccd="enable"/></option>
      <asset><mesh name="cube" scale=".01 .01 .01"
        vertex="-1 -1 -1  1 -1 -1  -1 1 -1  1 1 -1  -1 -1 1  1 -1 1  -1 1 1  1 1 1"/></asset>
      <worldbody>
        <geom type="mesh" mesh="cube"/>
        <body pos="0 .0012 .0199" quat="1 .003 .0015 .1">
          <freejoint/><geom type="mesh" mesh="cube"/>
        </body>
      </worldbody>
    </mujoco>""")
    counts = []
    with wp.ScopedDevice("cuda:0"):
        for gap in (0., 1e-10, .01):
            model.geom_gap[:] = gap
            cpu = mj.MjData(model)
            mj.mj_forward(model, cpu)
            data = mjw.make_data(model, nworld=1, naconmax=64, njmax=512)
            mjw.fwd_position(mjw.put_model(model), data)
            n = int(data.nacon.numpy()[0])
            counts.append((sum(c.efc_address >= 0 for c in cpu.contact),
                           int((data.contact.efc_address.numpy()[:n, 0] >= 0).sum())))
    assert counts == [(4, 4)] * 3


@pytest.mark.gpu
@pytest.mark.newton
@pytest.mark.parametrize("solmix, neighbour", [(1., "sphere"), (1., "box"), (1., "mesh"), (.45, "sphere")])
def test_newton_mjwarp_geom_contact_parameters(isaac_backend, isaac_world, solmix, neighbour):
    import numpy as np
    from unienv_sim import Asset, ObjectSpec, PhysicsSpec, Pose, SceneSpec
    from unienv_sim.assets import (
        AssetIR,
        Box,
        CollisionGeom,
        ContactParams,
        Inertial,
        Link,
        Sphere,
        TriangleMesh,
    )

    # Include an untouched shape and an explicit reference alongside restitution.
    bead = {"solref": [.004, 1.], "priority": 1, "gap": .0012}
    tuned = dict(bead, priority=2, solimp=(.8, .9, .002, .5, 2.), condim=6,
                 friction=(.61, .009, .002), gap=0., margin=.00034, solmix=solmix)
    contacts = [ContactParams(), ContactParams(backends={"mujoco": bead}), ContactParams(.72, .1, {"mujoco": tuned})]
    # Newton #2106 used to drop all margins if another geom was a box or
    # the scene contained a mesh with multiCCD enabled.
    other = Sphere(.01)
    if neighbour == "box":
        other = Box((.02, .02, .02))
    elif neighbour == "mesh":
        other = TriangleMesh(((0., 0., 0.), (.02, 0., 0.), (0., .02, 0.), (0., 0., .02)),
                             ((0, 2, 1), (0, 1, 3), (0, 3, 2), (1, 2, 3)))
    objects = []
    for i, contact in enumerate(contacts):
        name = f"ball{i}"
        geom = CollisionGeom(name, Sphere(.01) if i else other, contact=contact)
        link = Link("root", Inertial(.01, inertia=(4e-7, 4e-7, 4e-7, 0., 0., 0.)), collisions=(geom,))
        objects.append(ObjectSpec(name, Asset(AssetIR(name, "root", (link,))), pose=Pose((i * .1, 0., .5))))
    physics = PhysicsSpec(backends={isaac_backend: {"solver": {"enable_multiccd": neighbour == "mesh"}}})
    world = isaac_world(SceneSpec(.001, objects=objects, physics=physics), physics=isaac_backend, render=False)
    if solmix != 1.:
        with pytest.raises(ValueError, match="per-geom solmix"):
            initialize(world)
        return
    initialize(world)
    world.step()
    # Read the solver's device arrays, not the USD stage or the Newton shape model.
    model = world.native.backend_manager.backend.solver.mjw_model
    priority = model.geom_priority.numpy()
    order = np.argsort(priority)
    np.testing.assert_array_equal(priority[order], [0, 1, 2])
    np.testing.assert_allclose(model.geom_solref.numpy()[0, order], [[.02, 1.], [.004, 1.], [.004, 1.]])
    index = order[2]
    assert model.geom_condim.numpy()[index] == 6
    np.testing.assert_allclose(model.geom_solimp.numpy()[0, index], tuned["solimp"])
    np.testing.assert_allclose(model.geom_friction.numpy()[0, index], [.72, .009, .002])
    # A compiled MJCF zero is the MuJoCo default, not a request to change Lab's gap.
    assert model.geom_gap.numpy()[0, index] == pytest.approx(.01)
    assert model.geom_gap.numpy()[0, order[1]] == pytest.approx(.0012)
    np.testing.assert_allclose(model.geom_margin.numpy()[0, order], [0., 0., .00034])


def test_newton_large_rigid_contact_defaults_do_not_override_explicit_budgets():
    from types import SimpleNamespace
    from unienv_sim_isaaclab._native_options import rigid_contact_options

    def asset(count):
        link = SimpleNamespace(collisions=range(count))
        return SimpleNamespace(ir=SimpleNamespace(links=[link]))

    options = {"solver": {"iterations": 30}}
    assert rigid_contact_options(options, {"robot": asset(20), "table": asset(1)}) is options
    assets = {"fixture": asset(100), "plate": asset(40), "mug": asset(25)}
    # Slots and deformables keep multiCCD opt-in even above the dense threshold.
    assert rigid_contact_options(options, assets, dense_defaults=False) is options
    explicit = {"solver": {"enable_multiccd": True}}
    assert rigid_contact_options(explicit, assets, dense_defaults=False) is explicit
    settings = rigid_contact_options(options, assets)["solver"]
    assert settings["enable_multiccd"] and settings["njmax"] >= 4 * settings["nconmax"] > 300
    assert settings["iterations"] == 30 and options == {"solver": {"iterations": 30}}
    for key, value in (("nconmax", 40), ("njmax", 300), ("enable_multiccd", False), ("use_mujoco_contacts", False)):
        explicit = {"solver": {key: value}}
        assert rigid_contact_options(explicit, assets) is explicit


@pytest.mark.parametrize(("count", "capacity"), [(1, 256), (128, 256), (129, 512), (290, 768), (1179, 2560)])
def test_newton_contact_pipeline_capacity(count, capacity):
    from types import SimpleNamespace

    from unienv_sim_isaaclab._native_options import (
        newton_contact_options,
        rigid_contact_options,
    )

    def asset(n):
        return SimpleNamespace(ir=SimpleNamespace(links=[SimpleNamespace(collisions=range(n))]))

    options = {"newton_contact_pipeline": "newton", "solver": {"iterations": 21}}
    assets = {"cabinet": asset(count - 1), "prop": asset(1)}
    solver = rigid_contact_options(newton_contact_options(options), assets)["solver"]
    assert solver == {"use_mujoco_contacts": False, "nconmax": capacity, "njmax": capacity * 4 + 300,
                      "iterations": 21}
    assert options["solver"] == {"iterations": 21}
    if count >= 128:
        native = newton_contact_options({"newton_contact_pipeline": "mujoco"})
        assert rigid_contact_options(native, assets)["solver"] == {
            "use_mujoco_contacts": True, "enable_multiccd": True, "nconmax": 256, "njmax": 1024}


def test_s0_preserves_upstream_headroom_above_seed():
    from unienv_sim_isaaclab._newton_capacity import _upstream_bucket

    assert _upstream_bucket(128) == 128
    assert _upstream_bucket(134) == 192  # bimanual template raises the initial request
    assert _upstream_bucket(192) == 192
    assert _upstream_bucket(193) == 256
    assert _upstream_bucket(8193) == 8193


def test_s0_sizing_only_grows_above_one_quarter():
    from unienv_sim_isaaclab._newton_capacity import _target

    assert _target(48, 0) == 48
    assert _target(384, 96) == 384
    assert _target(384, 97) == 512
    assert _target(384, 128) == 512
    assert _target(384, 155) == 1024
    assert _target(768, 482) == 2048


def test_newton_contact_overrides():
    from unienv_sim_isaaclab._native_options import (
        adapter_keys,
        newton_contact_options,
        rigid_contact_options,
    )

    keys = {"newton_contact_pipeline", "newton_contact_capacity", "newton_nativeccd"}
    for value in (0, 1, "true", None):
        with pytest.raises(ValueError, match="newton_nativeccd"):
            newton_contact_options({"newton_nativeccd": value})
    for options in ({"newton_contact_pipeline": "newton"}, {"solver": {"use_mujoco_contacts": False}}):
        with pytest.raises(ValueError, match="newton_nativeccd requires newton_contact_pipeline"):
            newton_contact_options({**options, "newton_nativeccd": False})
    assert keys.issubset(adapter_keys("isaaclab-newton"))
    assert keys.isdisjoint(adapter_keys("ovphysx"))
    assert newton_contact_options({}) == {}
    options = {"newton_contact_pipeline": "newton", "newton_contact_capacity": 513, "solver": {"njmax": 2700}}
    assert rigid_contact_options(newton_contact_options(options), {})["solver"] == {
        "use_mujoco_contacts": False, "nconmax": 513, "njmax": 2700}
    manual = {"newton_contact_pipeline": "newton", "solver": {"nconmax": 900}}
    assert rigid_contact_options(newton_contact_options(manual), {})["solver"]["nconmax"] == 900
    with pytest.raises(ValueError, match="solver.nconmax"):
        newton_contact_options({**manual, "solver": {"nconmax": -1}})
    for value in (0, -1, True, 1.5, "256", None):
        with pytest.raises(ValueError, match="newton_contact_capacity"):
            newton_contact_options({"newton_contact_capacity": value})
    for value in ("mjwarp", False, None):
        with pytest.raises(ValueError, match="newton_contact_pipeline"):
            newton_contact_options({"newton_contact_pipeline": value})
    for key, value in (("nconmax", 100), ("use_mujoco_contacts", True)):
        with pytest.raises(ValueError, match=f"conflicts with solver.{key}"):
            newton_contact_options({**options, "solver": {key: value}})


@pytest.mark.gpu
@pytest.mark.newton
def test_newton_office_paper_rest(isaac_backend, isaac_world, monkeypatch):
    """Opt in with the pinned room and all of its dependencies in the local cache."""
    import os

    if not os.getenv("UNIENV_TEST_NEWTON_ROOM"):
        pytest.skip("Set UNIENV_TEST_NEWTON_ROOM=1 with office_0@0.5.0 and its pins cached")
    import torch
    from unienv_sim import SceneSpec
    from unienv_sim_collection.scenes import build_room

    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    monkeypatch.setenv("UNIENV_SIM_ASSETS_STRICT", "1")
    ref = ("hf://UniEnvOrg/unienv-sim-assets/layouts/office_0@0.5.0"
           "#sha256:61ceb1f8fa4087652cfeb072fe6672aea3c78179f751088d61447e9b21176267")
    world = isaac_world(SceneSpec(.005), physics=isaac_backend, device="cuda", render=False, seed=1,
                        options={"newton_contact_pipeline": "newton"})
    build_room(world, ref)
    initialize(world, seed=1)
    opts = world.build_report()["native_options"]["physics"]["effective"]
    assert opts["newton_contact_pipeline"] == "newton"
    assert not opts["solver"]["use_mujoco_contacts"]
    assert opts["newton_contact_capacity"] == opts["solver"]["nconmax"] == 768  # 290 colliders

    def positions():
        state = world.state()
        return torch.stack([state[name]["root_pose"][0, :3] for name in ("paper_product_0", "paper_product_1")])

    initial = positions()
    distances = []
    for _ in range(500):
        world.step()
        distances.append(torch.linalg.vector_norm(positions() - initial, dim=-1))
    assert torch.stack(distances).max().item() < .001
