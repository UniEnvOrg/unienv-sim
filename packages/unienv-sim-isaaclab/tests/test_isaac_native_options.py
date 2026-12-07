
import pytest

from unienv_sim import PhysicsSpec, make_world
from unienv_sim.conformance.scenes import arm_scene, initialize


@pytest.mark.gpu
def test_native_solver_values(isaac_backend, isaac_world):
    backend = isaac_backend
    scene = arm_scene()
    group, values = (("physx", {"solver_type": "PGS", "min_position_iteration_count": 4}) if backend == "isaaclab"
                     else ("solver", {"iterations": 21, "cone": "elliptic"}))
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
    else:
        assert native.solver_cfg.iterations == 21 and native.solver_cfg.cone == "elliptic"
        expected = values
    report = world.build_report()["native_options"]["physics"]["effective"][group]
    assert {key: report[key] for key in expected} == expected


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
