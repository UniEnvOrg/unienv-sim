"""Exercise the two USD initialization orders in fresh processes: the registry is global."""
from importlib.util import find_spec
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import Mock
from xml.etree import ElementTree

import pytest


def test_schema_hook(monkeypatch):
    import unienv_sim_isaaclab as plugin

    monkeypatch.setattr("importlib.util.find_spec", lambda name: object())
    register = Mock()
    monkeypatch.setattr(plugin, "prepare_newton_assets", register)
    plugin._prepare_usd_schemas()
    assert register.call_count == 1


def test_raw_usd_first_explains_frozen_registry():
    if find_spec("newton_usd_schemas") is None or find_spec("pxr") is None:
        pytest.skip("requires standalone USD and Newton schemas")
    code = """
from types import SimpleNamespace
from pxr import Usd, UsdPhysics
stage = Usd.Stage.CreateInMemory()
prims = {name: UsdPhysics.RevoluteJoint.Define(stage, '/' + name).GetPrim() for name in ('ff_j1', 'ff_j2')}

from unienv_sim.assets import JointCoupling
from unienv_sim.errors import SelectionError
from unienv_sim_isaaclab import prepare_newton_assets
from unienv_sim_isaaclab._usd import _couplings
prepare_newton_assets()  # too late
ir = SimpleNamespace(couplings=[JointCoupling('ff_j1', 'ff_j2')])
try:
    _couplings(ir, prims, 'isaaclab-newton', newton=True)
except SelectionError as exc:
    assert 'NewtonMimicAPI' in str(exc) and 'schema registry' in str(exc)
    assert 'unienv_sim_isaaclab.prepare_newton_assets()' in str(exc)
else:
    raise AssertionError('expected a frozen schema registry')
"""
    # Lab adds its discovered schema paths to the process environment. A
    # child inheriting those plugins no longer exercises *raw* USD first.
    env = {k: v for k, v in os.environ.items() if k != "PXR_PLUGINPATH_NAME"}
    subprocess.run([sys.executable, "-c", code], env=env, check=True)


@pytest.mark.gpu
@pytest.mark.newton
def test_core_usd_before_shadow_world(tmp_path, isaac_backend):
    box = tmp_path / "box.usda"
    box.write_text('''#usda 1.0
(
    defaultPrim = "Box"
    metersPerUnit = 1
    upAxis = "Z"
)
def Cube "Box" (prepend apiSchemas = ["PhysicsCollisionAPI", "PhysicsRigidBodyAPI"]) {
    double size = 0.1
}
''')
    # The library recipe fetches finger meshes separately. Keep the entire
    # hand's joint, inertia and equality data without requiring a download.
    library = Path(__file__).resolve().parents[3] / "library"
    hand = ElementTree.parse(library / "robots/parts/eefs/shadow_hand_left/shadow_hand_left.xml")
    for parent in hand.iter():
        for node in parent.findall("mesh[@file]") + parent.findall("geom[@mesh]"):
            parent.remove(node)
    shadow = tmp_path / "shadow.xml"
    hand.write(shadow)
    code = """
import sys
from unienv_sim import Asset, RobotSpec, SceneSpec, make_world
from unienv_sim.conformance.scenes import initialize
box, shadow, backend = sys.argv[1:]
Asset.load(box)
hand = Asset.load(shadow)
assert len(hand.ir.couplings) == 4
scene = SceneSpec(.002, robots=[RobotSpec('hand', hand, fixed_base=True)])
world = make_world(scene, physics=backend, device='cuda', render=False)
try:
    initialize(world)
    assert sum('NewtonMimicAPI' in p.GetAppliedSchemas() for p in world.native.stage.Traverse()) == 4
finally:
    world.close()
"""
    subprocess.run([sys.executable, "-c", code, box, shadow, isaac_backend], check=True)
