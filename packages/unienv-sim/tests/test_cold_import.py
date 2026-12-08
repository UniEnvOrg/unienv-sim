import subprocess
import sys


def test_scene_and_installed_specs_do_not_load_compute_backends():
    subprocess.run([sys.executable, "-c", """
import sys
import unienv_sim
assert 'numpy' not in sys.modules
from unienv_sim import SceneSpec, PhysicsCapabilities, Asset, AssetIR, ParityRule, ParityRules
from unienv_sim.scene import ParityRule as SceneParityRule
from unienv_sim.plugins import backends
assert ParityRule is SceneParityRule and 'ParityRules' in dir(unienv_sim)
assert 'make_world' in dir(unienv_sim)
assert 'reference' in backends()
assert not {'torch', 'jax', 'unienv_interface', 'mujoco', 'isaaclab', 'genesis'} & sys.modules.keys()
"""], check=True)


def test_reference_env_loads_only_the_numpy_backend():
    subprocess.run([sys.executable, "-c", """
import sys
import numpy as np
from unienv_sim import SceneSpec, make_env, make_world
from unienv_sim.state.arrays import to_numpy
world = make_world(SceneSpec(.02), physics='reference')
env = make_env(world, [])
try:
    env.reset()
    env.step(None)
    assert to_numpy(np.array([1])).tolist() == [1]
finally:
    env.close()
assert 'xbarray.backends.numpy' in sys.modules
assert not {'torch', 'jax', 'xbarray.backends.pytorch', 'xbarray.backends.jax'} & sys.modules.keys()
"""], check=True)


def test_root_reexports_the_public_scene_contract():
    import unienv_sim
    from unienv_sim import scene

    assert set(scene.__all__) <= set(unienv_sim.__all__)
    for name in scene.__all__:
        assert getattr(unienv_sim, name) is getattr(scene, name)
