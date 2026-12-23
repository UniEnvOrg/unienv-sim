"""The Isaac Lab 3.1 Newton solver needs both MuJoCo 4.1 APIs."""
import pytest

from unienv_sim import SceneSpec
from unienv_sim.errors import UnienvSimError
from unienv_sim.plugins.upstream import satisfies, version_report, version_warnings
from unienv_sim_isaaclab import _runtime
from unienv_sim_isaaclab.spec import NEWTON


def test_newton_solver_versions():
    versions = NEWTON.verified_with
    for name, pin in (("isaaclab", "3.1.0"), ("newton", "1.9.0"), ("warp-lang", "1.20.1")):
        assert versions[name] == f"=={pin}"
    assert versions["warp-optix"] == "==0.3.3"
    assert not version_warnings(version_report(NEWTON, ["warp-optix=absent"]))
    assert version_warnings(version_report(NEWTON, ["warp-optix==0.3.2"]))
    for name in ("mujoco", "mujoco-warp"):
        assert satisfies("4.1.0", versions[name])
        assert satisfies("4.1.1", versions[name])
        assert not satisfies("4.0.0", versions[name])
        assert not satisfies("4.2.0", versions[name])


@pytest.mark.parametrize("name, version", [("mujoco", "4.0.0"), ("mujoco-warp", "4.2.0"), ("mujoco-core", "4.2.0")])
def test_newton_rejects_incompatible_solver_at_construction(monkeypatch, name, version):
    pytest.importorskip("torch")
    from unienv_sim_isaaclab.world import NewtonWorld

    installed = {"newton": "1.9.0", "mujoco": "4.1.0", "mujoco-warp": "4.1.0", name: version}
    monkeypatch.setattr(_runtime, "installed_version", installed.get)
    with pytest.raises(UnienvSimError, match=r"isaaclab-newton: Newton 1\.9\.0 requires") as error:
        NewtonWorld(SceneSpec(.01), num_envs=1)
    assert "mujoco~=4.1.0 and mujoco-warp~=4.1.0" in str(error.value)
    assert f"{name} {version}" in str(error.value)


def test_unrelated_worlds_do_not_require_newton_solver(monkeypatch):
    pytest.importorskip("torch")
    from unienv_sim_isaaclab.world import NewtonWorld, OvPhysxWorld

    installed = {"newton": "1.9.0", "mujoco": "4.2.0", "mujoco-warp": "4.2.0"}
    monkeypatch.setattr(_runtime, "installed_version", installed.get)
    OvPhysxWorld(SceneSpec(.01), num_envs=1).close()
    NewtonWorld(num_envs=1).close()  # renderer only


@pytest.mark.parametrize("mujoco", ["4.1.0", "4.1.1"])
def test_newton_solver_compatible_patch(monkeypatch, mujoco):
    installed = {"newton": "1.9.0", "mujoco": mujoco, "mujoco-warp": mujoco}
    monkeypatch.setattr(_runtime, "installed_version", installed.get)
    _runtime.require_newton_mujoco()
