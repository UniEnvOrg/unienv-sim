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
