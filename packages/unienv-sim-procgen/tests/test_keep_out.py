"""Data contracts and cheap (no numerical optimisation) park regressions."""

from dataclasses import asdict, replace
import json
import os

import pytest
from unienv_sim import Pose
from unienv_sim_collection import embodiments as stations
from unienv_sim_procgen.workstation import (
    Box,
    Capsule,
    Cylinder,
    PartKeepOut,
    WorkstationSpec,
    check_dual_eefs,
    ucma_zed_rail,
)


@pytest.mark.parametrize('factory', [
    lambda: Box((0, 0), (1, 1, 1)),
    lambda: Box((0, 0, 0), (1, 1, 0)),
    lambda: Cylinder((0, 0, 0), -1, 1),
    lambda: Cylinder((0, 0, 0), True, 1),
    lambda: Capsule((0, 0, 0), 1, float('inf')),
    lambda: Capsule((0, 0, 0), 1, 1, (0, 0, 0, 0)),
    lambda: PartKeepOut('not a package', Pose()),
    lambda: PartKeepOut('robots/parts/cameras/zed_2i', Pose((0, 0, float('nan')))),
    lambda: stations.gen3_workstation(keep_out=(object(),)),
    lambda: stations.xarm7_workstation(keep_out=[]),
])
def test_invalid_keep_out(factory):
    with pytest.raises(ValueError):
        factory()


def test_single_keep_out_round_trip():
    rod = Cylinder((0., 0., .4), .02, .4)
    capsule = Capsule(rod.center, rod.radius, rod.half_length)
    for factory in (stations.marvin_ccs_696_workstation, stations.ur5e_workstation,
                    stations.xarm7_workstation, stations.gen3_workstation, stations.iiwa14_workstation):
        original = factory()
        spec = factory(keep_out=(rod,))
        other = factory(keep_out=(capsule,))
        assert len({s._digest() for s in (original, spec, other)}) == 3
        assert spec.swept == original.swept and not spec.mounts
        assert WorkstationSpec.from_dict(json.loads(json.dumps(asdict(other)))) == other


def test_dual_home_conflict_is_pair_specific():
    leap = 'leap_v2_adv_right'
    with pytest.raises(ValueError, match=r'xarm7.*leap_v2_adv_right.*packaged home.*-4.31 mm'):
        check_dual_eefs('xarm7', leap, leap)
    check_dual_eefs('ur5e', leap, leap)
    check_dual_eefs('xarm7', 'franka_hand', leap)
    check_dual_eefs('xarm7', leap, 'franka_hand')


@pytest.mark.parametrize('family,x,digest', [
    ('ur5e', .19628, 'f316e51fa2b10e93b8f74105c025593a894ab155fd919424873edb9101fcc96f'),
    ('xarm7', .02128, '760cb968658f6c768dfc65e3b9262da4796377f048eaf145ca39d3ef8d5afb43'),
    ('gen3', .09628, '6bf05dae202a97fab6ed2675f4460d31e9f246c7611980e30785ace46293a248'),
    ('iiwa14', .02128, 'a1fb834b8cf71081a2384a387501be3d46640da3628897833d17c9e31d66ec8f'),
])
def test_dual_keep_out_digest(family, x, digest):
    factory = getattr(stations, family + '_workstation')
    spec = factory(dual=True, keep_out=())
    assert spec._digest() == digest
    data = asdict(spec)
    del data['keep_out']
    assert WorkstationSpec.from_dict(data) == spec
    fixture = ucma_zed_rail(family)
    camera, rod, rail = fixture
    assert camera.pose == Pose((x, 0, .64351), (.939693, 0, .342020, 0))
    assert rod.center[0] == pytest.approx(x - .012)
    assert rail.center[0] == pytest.approx(x - .04551)
    assert rail.half == (.04, .9, .02)
    changed = replace(spec, keep_out=fixture)
    assert changed._digest() != digest
    assert WorkstationSpec.from_dict(json.loads(json.dumps(asdict(changed)))) == changed


@pytest.mark.skipif(not os.getenv('UNIENV_TEST_KEEP_OUT'), reason='requires cached arm and ZED packages')
@pytest.mark.parametrize('family,side,expected_mm', [
    ('ur5e', 1, 20.001), ('xarm7', 0, -50.802), ('gen3', 1, -5.28), ('iiwa14', 0, 226.745),
])
def test_shipped_park_fixture_gap(family, side, expected_mm):
    """Measure the actual old path in 21 steps; do not run a full park search in tests."""
    import numpy as np
    from unienv_sim_procgen._station_clearance import Track
    from unienv_sim_procgen._station_model import ARMS, EEF_VERSIONS, Model, load, package

    assert set(EEF_VERSIONS) == set(stations.EEF_SEATS)

    factory = getattr(stations, family + '_workstation')
    spec = replace(factory(dual=True), keep_out=ucma_zed_rail(family))
    model = Model(family, spec, load(package('robots/parts/arms/' + ARMS[family]).ref))
    path = np.linspace(model.home, spec.mounts[side].park_q, 21)
    gap = Track(model, side, path).closest(model.arms[side], model.solids)
    assert gap.value*1000 == pytest.approx(expected_mm, abs=.5)
    blocked = Box((0., 0., .3), (1., 1., 1.))
    with pytest.raises(ValueError, match='best candidate .*clearance'):
        factory(dual=True, keep_out=(blocked,))
