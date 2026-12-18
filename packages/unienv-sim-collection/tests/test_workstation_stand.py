"""Plain stand compatibility and lift geometry, without catalogue downloads."""

from hashlib import sha256
import json
from types import SimpleNamespace

import numpy as np
import pytest
from unienv_sim import Pose, SceneSpec
from unienv_sim.assets.ir import Cylinder, PBRMaterial, TriangleMesh
from unienv_sim.scene.contributions import SceneContributions
from unienv_sim_collection.embodiments import GEN3_STAND, IIWA14_STAND, UR5E_STAND, XARM7_STAND
from unienv_sim_collection.scenes import workstation_stand


def _build(z, **options):
    world = SimpleNamespace(scene=SceneContributions(SceneSpec(.01)))
    ws = SimpleNamespace(base=SimpleNamespace(z=z, pose=Pose((1., 2., z))), floor_z=0., mounts=())
    workstation_stand(world, ws, name='pedestal', **options)
    return world.scene.objects[0]


def test_plain_stand_legacy_hashes():
    for spec in (_build(.765), _build(.765, style='plain')):
        scene = json.dumps(SceneSpec(.01, objects=[spec]).to_dict(), sort_keys=True, separators=(',', ':'))
        assert spec.asset.ir.content_hash() == '0acd83a11709259a8bc7e17675783b29b0248c2e3d94f85641b2ea91737c77f9'
        assert sha256(scene.encode()).hexdigest() == '8be0db114ee72b863c692496001caa3e83f26a8d562bfcd1acba5043aa8fc55a'


@pytest.mark.parametrize('options', [GEN3_STAND, IIWA14_STAND, UR5E_STAND, XARM7_STAND])
@pytest.mark.parametrize('h', [.65, 1.02])
def test_lift_stand_geometry(monkeypatch, options, h):
    def surface(ref, label):
        assert '@0.1.0#sha256:' in ref
        return PBRMaterial(label), .32

    monkeypatch.setattr('unienv_sim_collection.scenes.shell.surface', surface)
    link, = _build(h, **options).asset.ir.links
    r = options['column_radius']
    s = .549 if options == IIWA14_STAND else .570
    expected = {'foot': (.20, 0., .025), 'column': (r, .025, h),
                'sleeve': (r + .010, .025, s), 'collar': (r + .014, s - .020, s)}
    assert [g.name for g in link.collisions] == list(expected)
    for g in link.collisions:
        assert isinstance(g.geometry, Cylinder)
        z, dz = g.origin.position[2], g.geometry.length/2
        assert (g.geometry.radius, z - dz, z + dz) == pytest.approx(expected[g.name])
    spans = {'leveling': (0., .006), 'tube': (s - .020, h - .010), 'collar': (s - .020, s), 'powder': (.006, h)}
    assert {g.name for g in link.visuals} == spans.keys()
    for g in link.visuals:
        assert isinstance(g.geometry, TriangleMesh)
        x, y, z = np.asarray(g.geometry.vertices).T
        assert (min(z), max(z)) == pytest.approx(spans[g.name])
        if g.name == 'powder':
            assert np.hypot(x, y)[z >= h - .010].max() == pytest.approx(r)
        uv = np.asarray(g.geometry.texcoords)
        assert 0 <= uv.min() <= uv.max() <= 1


def test_lift_invalid_dimensions():
    with pytest.raises(ValueError, match='height range'):
        _build(.64, **GEN3_STAND)
    with pytest.raises(ValueError, match='sleeve'):
        _build(.95, **GEN3_STAND, sleeve_top=.8)
    with pytest.raises(ValueError, match='style'):
        _build(.95, style='unsupported')
