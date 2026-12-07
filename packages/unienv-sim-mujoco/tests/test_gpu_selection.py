"""The EGL ordinal is not the host's nvidia-smi index when CUDA is remapped."""
import pytest
from unienv_sim_mujoco import gpu


def test_egl_ordinal_follows_cuda_visibility(monkeypatch, tmp_path):
    icd = tmp_path / "10_nvidia.json"
    icd.touch()
    monkeypatch.setattr(gpu, "_EGL", icd)
    monkeypatch.setattr(gpu, "_nvidia", lambda: {0: ("GPU zero", "10de:0000"), 1: ("GPU one", "10de:0001")})
    monkeypatch.delenv("MUJOCO_EGL_DEVICE_ID", raising=False)
    monkeypatch.delenv("__EGL_VENDOR_LIBRARY_FILENAMES", raising=False)
    monkeypatch.setenv("MUJOCO_GL", "egl")
    monkeypatch.setenv("CUDA_VISIBLE_DEVICES", "1,0")
    settings, selected = gpu._selection("auto", "gl")
    assert settings["MUJOCO_EGL_DEVICE_ID"] == "0"
    assert selected[0] == 1
    settings, selected = gpu._selection(0, "gl")
    assert settings["MUJOCO_EGL_DEVICE_ID"] == "1"
    assert selected[0] == 0
    monkeypatch.setenv("CUDA_VISIBLE_DEVICES", "1")
    with pytest.raises(ValueError, match="not in CUDA_VISIBLE_DEVICES"):
        gpu._selection(0, "gl")
