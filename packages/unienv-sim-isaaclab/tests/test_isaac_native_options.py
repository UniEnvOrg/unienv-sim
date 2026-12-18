
import pytest

from unienv_sim import PhysicsSpec, make_world
from unienv_sim.conformance.scenes import arm_scene, initialize


@pytest.mark.gpu
def test_native_solver_values(isaac_backend, isaac_world, caplog):
    backend = isaac_backend
    scene = arm_scene()
    group, values = {
        "isaaclab": ("physx", {"solver_type": "PGS", "min_position_iteration_count": 4}),
        "isaaclab-newton": ("solver", {"iterations": 21, "cone": "elliptic"}),
        "ovphysx": ("ovphysx", {"enable_enhanced_determinism": True, "enable_external_forces_every_iteration": False}),
    }[backend]
    scene.physics = PhysicsSpec(backends={backend: {group: values}})
    world = isaac_world(scene, physics=backend)
    initialize(world)
    world.step()
    native = world.native.cfg.physics
    if backend == "isaaclab":
        path = world.native.cfg.physics_prim_path
        prim = world.native.stage.GetPrimAtPath(path)
        assert prim.GetAttribute("physxScene:solverType").Get() == "PGS"
        assert native.min_position_iteration_count == 4
        expected = {**values, "solver_type": 0}
    elif backend == "ovphysx":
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
        assert report["newton_contact_capacity"] > 0
        assert report["newton_contact_capacity_source"] == "upstream"
        assert report["newton_contact_s0_peak"] == 0
        assert report["newton_contact_probe_seconds"] > 0
        assert not report["newton_contact_rebuilt"] and report["newton_contact_rebuild_seconds"] == 0
        assert report["newton_contact_first_step_peak"] == 0
        assert report["newton_constraint_first_step_peak"] >= 0
        assert not any("first step used" in m for m in caplog.messages)


@pytest.mark.parametrize("interval", [0, 2])
def test_newton_requires_per_step_state_sync(interval):
    scene = arm_scene()
    scene.physics = PhysicsSpec(backends={"isaaclab-newton": {"solver": {"update_data_interval": interval}}})
    world = make_world(scene, physics="isaaclab-newton")
    with pytest.raises(ValueError, match=r'update_data_interval.*expected one of \[1\]'):
        world.freeze_scene()


@pytest.mark.parametrize("kind", ["imu", "joint_wrench"])
def test_newton_disabled_sensors_conflict_before_solver_launch(kind, monkeypatch):
    from unienv_sim import NativeElement
    from unienv_sim_isaaclab import world as adapter

    def unexpected_launch(**options):
        pytest.fail("must reject incompatible sensor options before launching Newton")

    monkeypatch.setattr(adapter, "launch", unexpected_launch)
    scene = arm_scene()
    scene.physics = PhysicsSpec(backends={"isaaclab-newton": {"solver": {"disable_sensors": True}}})
    world = make_world(scene, physics="isaaclab-newton")
    try:
        world.scene.add_native_element(NativeElement("sensor", "isaaclab-newton:physics", "sensor",
                                                      {"type": kind, "mount": ["arm", "link1"]}))
        with pytest.raises(ValueError, match=rf'disable_sensors conflicts with native {kind}'):
            world.reload()
    finally:
        world.close()


@pytest.mark.gpu
@pytest.mark.newton
def test_mjwarp_options_preserved_with_deformable(isaac_backend, isaac_world):
    from isaaclab_contrib.coupling import CouplerProxyCfg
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


def test_kit_clone_capacity_scales_with_scene():
    from unienv_sim_isaaclab._kit_capacity import plan

    small, large = (plan(n, rigid_shapes=2, deformables=1) for n in (512, 2048))
    assert (small.fds, large.fds, large.pairs) == (1920, 6528, 2**22)
    # Peak native demands for K=1..4 measured at 1024 clones.
    for k, demand in enumerate((532993, 2163713, 4938070, 8830807), 1):
        capacity = plan(1024, rigid_shapes=2, deformables=k)
        assert demand <= capacity.minimum_pairs < capacity.pairs
        assert capacity.pairs == (2**20, 2**22, 2**23, 2**24)[k - 1]


@pytest.mark.parametrize("clones, deformables, cloth_count, override, reason", [
    (1024, 3, 3072, 2**22, "may silently drop contacts"),
    (1024, 4, 4096, 2**24, "surface limit"),
    (8192, 2, 0, None, "automatic limit"),
])
def test_kit_clone_pair_budget_refuses(clones, deformables, cloth_count, override, reason):
    from unienv_sim.errors import UnsupportedError
    from unienv_sim_isaaclab._kit_capacity import check_capacity, plan

    with pytest.raises(UnsupportedError, match=reason) as caught:
        check_capacity(plan(clones, 2, deformables), override, cloth_count)
    assert "gpu_found_lost_pairs_capacity" in str(caught.value)
    assert caught.value.items[0].rule_id == "deformable.clone_capacity.unsupported"


@pytest.mark.parametrize("limits, expected", [((1024, 65536), (32768, 65536)), ((65536, 65536), None), ((-1, -1), None)])
def test_kit_clone_soft_limit(monkeypatch, limits, expected):
    from unienv_sim_isaaclab._kit_capacity import ensure_fds, resource

    calls = []
    monkeypatch.setattr(resource, "getrlimit", lambda key: limits)
    monkeypatch.setattr(resource, "setrlimit", lambda key, value: calls.append((key, value)))
    report = ensure_fds(32768)
    assert calls == ([(resource.RLIMIT_NOFILE, expected)] if expected else [])
    assert report["soft"] == (expected[0] if expected else None if limits[0] == -1 else limits[0])


def test_kit_clone_hard_limit_refuses(monkeypatch):
    from unienv_sim.errors import UnsupportedError
    from unienv_sim_isaaclab._kit_capacity import ensure_fds, resource

    monkeypatch.setattr(resource, "getrlimit", lambda key: (1024, 4096))
    monkeypatch.setattr(resource, "setrlimit", lambda *args: pytest.fail("hard limit may not be modified"))
    with pytest.raises(UnsupportedError, match=r"RLIMIT_NOFILE >= 32768.*hard limit is too low.*LimitNOFILE") as caught:
        ensure_fds(32768)
    assert caught.value.items[0].rule_id == "deformable.clone_files.unsupported"


@pytest.mark.gpu
@pytest.mark.kit
def test_kit_clone_pair_capacity_preserves_user_override(isaac_backend, isaac_world):
    from unienv_sim import ClothGrid, DeformableSpec, Pose

    scene = arm_scene()
    scene.deformables = [DeformableSpec("sheet", "cloth", ClothGrid((.1, .1), (3, 3)), pose=Pose((0, 2, 1)))]
    capacity = 2**20
    scene.physics = PhysicsSpec(backends={isaac_backend: {"physx": {"gpu_found_lost_pairs_capacity": capacity}}})
    world = initialize(isaac_world(scene, physics=isaac_backend, num_envs=2))
    assert world.native.cfg.physics.gpu_found_lost_pairs_capacity == capacity
    report = world.build_report()["native_options"]["physics"]["effective"]
    assert report["physx"]["gpu_found_lost_pairs_capacity"] == capacity
    assert report["deformable_clone_resources"]["pair_capacity_source"] == "user"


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
    # On 3.12 a positive gap changes CPU multiCCD, but MJWarp already
    # returns one point at zero gap. The matched 4.1 stack gives four on both.
    expected = [(4, 1), (1, 1), (1, 1)] if mj.__version__.startswith("3.12.") else [(4, 4)] * 3
    assert counts == expected


@pytest.mark.gpu
@pytest.mark.newton
def test_newton_mjwarp_geom_contact_parameters(isaac_backend, isaac_world):
    import numpy as np
    from unienv_sim import Asset, ObjectSpec, Pose, SceneSpec
    from unienv_sim.assets import (
        AssetIR,
        CollisionGeom,
        ContactParams,
        Inertial,
        Link,
        Sphere,
    )

    # Include an untouched shape and an explicit reference alongside restitution.
    bead = {"solref": [.004, 1.], "priority": 1}
    tuned = dict(bead, priority=2, solimp=(.8, .9, .002, .5, 2.), condim=6,
                 friction=(.61, .009, .002), gap=0., margin=.0003, solmix=.45)
    contacts = [ContactParams(), ContactParams(backends={"mujoco": bead}), ContactParams(.72, .1, {"mujoco": tuned})]
    objects = []
    for i, contact in enumerate(contacts):
        name = f"ball{i}"
        geom = CollisionGeom(name, Sphere(.01), contact=contact)
        link = Link("root", Inertial(.01, inertia=(4e-7, 4e-7, 4e-7, 0., 0., 0.)), collisions=(geom,))
        objects.append(ObjectSpec(name, Asset(AssetIR(name, "root", (link,))), pose=Pose((i * .1, 0., .5))))
    world = initialize(isaac_world(SceneSpec(.001, objects=objects), physics=isaac_backend, render=False))
    world.step()
    # Read the solver's device arrays, not the USD stage or the Newton shape model.
    model = world.native.physics_manager._solver.mjw_model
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
    assert model.geom_margin.numpy()[0, index] == pytest.approx(.0003)
    assert model.geom_solmix.numpy()[0, index] == pytest.approx(.45)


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

    keys = {"newton_contact_pipeline", "newton_contact_capacity"}
    assert keys.issubset(adapter_keys("isaaclab-newton"))
    for backend in ("ovphysx", "isaaclab"):
        assert keys.isdisjoint(adapter_keys(backend))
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
