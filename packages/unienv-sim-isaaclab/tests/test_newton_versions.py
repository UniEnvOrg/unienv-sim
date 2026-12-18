"""Newton solver pins and the Lab 3.0 MuJoCo guard."""
import pytest

from unienv_sim import SceneSpec
from unienv_sim.errors import UnienvSimError
from unienv_sim.plugins.upstream import satisfies
from unienv_sim_isaaclab import _runtime
from unienv_sim_isaaclab.spec import NEWTON
from unienv_sim_isaaclab import _lab_api as lab


def test_newton_solver_versions():
    versions = NEWTON.verified_with
    for name in ("isaaclab", "newton", "warp-lang"):
        pin = lab.RUNTIME[name]
        assert versions[name] == f"=={pin}"
    for name in ("mujoco", "mujoco-warp"):
        if lab.LAB31:
            assert versions[name] == "==4.1.0"
            continue
        assert satisfies("3.12.0", versions[name])
        assert satisfies("3.12.1", versions[name])
        assert not satisfies("3.11.0", versions[name])
        assert not satisfies("3.13.0", versions[name])


@pytest.mark.parametrize("name, version", [("mujoco", "4.1.0"), ("mujoco-warp", "4.2.0"), ("mujoco-core", "4.2.0")])
def test_newton_rejects_incompatible_solver_at_construction(monkeypatch, name, version):
    pytest.importorskip("torch")
    from unienv_sim_isaaclab.world import NewtonWorld

    installed = {"newton": "1.6.1", "mujoco": "3.12.0", "mujoco-warp": "3.12.0", name: version}
    monkeypatch.setattr(_runtime, "installed_version", installed.get)
    with pytest.raises(UnienvSimError, match=r"isaaclab-newton: Newton 1\.6\.1 requires") as error:
        NewtonWorld(SceneSpec(.01), num_envs=1)
    assert "mujoco~=3.12.0 and mujoco-warp~=3.12.0" in str(error.value)
    assert f"{name} {version}" in str(error.value)


def test_unrelated_worlds_do_not_require_newton_solver(monkeypatch):
    pytest.importorskip("torch")
    from unienv_sim_isaaclab.world import KitWorld, NewtonWorld, OvPhysxWorld

    installed = {"newton": "1.6.1", "mujoco": "4.2.0", "mujoco-warp": "4.2.0"}
    monkeypatch.setattr(_runtime, "installed_version", installed.get)
    KitWorld(SceneSpec(.01), num_envs=1).close()
    OvPhysxWorld(SceneSpec(.01), num_envs=1).close()
    NewtonWorld(num_envs=1).close()  # renderer only


@pytest.mark.parametrize("newton, mujoco", [("1.6.1", "3.12.0"), ("1.6.1", "3.12.1"), ("1.9.0", "4.1.0")])
def test_newton_solver_check_is_release_specific(monkeypatch, newton, mujoco):
    installed = {"newton": newton, "mujoco": mujoco, "mujoco-warp": mujoco}
    monkeypatch.setattr(_runtime, "installed_version", installed.get)
    _runtime.require_newton_mujoco()
