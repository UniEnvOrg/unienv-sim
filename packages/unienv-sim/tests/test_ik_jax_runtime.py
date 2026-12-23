"""PyRoki's lazy JAX allocator policy and CPU placement warning."""

import os
import warnings

import numpy as np
import pytest

from unienv_sim.conformance.controllers import contract_arm
from unienv_sim.controllers import PortableIK, _jax
from unienv_sim.errors import IKCPUWarning, IKJAXPreallocationWarning


@pytest.mark.parametrize("setting,initialized,late", [
    (None, False, False), (None, True, True), ("true", True, True), ("0", True, False),
])
def test_ik_preallocation_policy_preserves_explicit_settings(monkeypatch, setting, initialized, late):
    key = "XLA_PYTHON_CLIENT_PREALLOCATE"
    if setting is None:
        monkeypatch.delenv(key, raising=False)
    else:
        monkeypatch.setenv(key, setting)
    monkeypatch.setenv("XLA_PYTHON_CLIENT_ALLOCATOR", "default")
    monkeypatch.setattr(_jax, "_initialized_gpu", lambda: initialized)
    _jax._warn_preallocated_gpu.cache_clear()
    try:
        with warnings.catch_warnings(record=True) as seen:
            warnings.simplefilter("always")
            _jax.configure_jax_memory()
            _jax.configure_jax_memory()
        assert [w.category for w in seen] == ([IKJAXPreallocationWarning] if late else [])
        assert os.environ[key] == (setting if setting is not None else "false")
    finally:
        _jax._warn_preallocated_gpu.cache_clear()


def test_pyroki_warns_once_when_solving_on_cpu():
    pytest.importorskip("pyroki")
    import jax

    solver = PortableIK()
    target = np.tile([[[.1, 0., 0., 1., 0., 0., 0.]]], (2, 1, 1)).astype(np.float32)
    seed = np.zeros((2, 1), dtype=np.float32)
    _jax.warn_cpu_jax.cache_clear()
    try:
        with jax.default_device(jax.local_devices(backend="cpu")[0]), warnings.catch_warnings(record=True) as seen:
            warnings.simplefilter("always", IKCPUWarning)
            solver.setup(contract_arm(), ("tcp",), ("q0",), num_envs=2)
            assert not [w for w in seen if w.category is IKCPUWarning]
            for _ in range(2):
                np.testing.assert_allclose(solver.solve(target, seed), .1, atol=1e-5)
        cpu = [w for w in seen if w.category is IKCPUWarning]
        assert len(cpu) == 1 and "jax[cuda12]<0.12.2" in str(cpu[0].message)
        assert solver.name == "pyroki"
    finally:
        _jax.warn_cpu_jax.cache_clear()
