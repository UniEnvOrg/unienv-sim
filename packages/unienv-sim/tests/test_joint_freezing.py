"""A frozen DOF is a build-time weld, not a solver limit or a live state column."""
from dataclasses import replace
from hashlib import sha256
import json
from types import SimpleNamespace

import numpy as np
import pytest

from unienv_sim import Asset, Pose, Uniform
from unienv_sim.assets import (Actuator, ActuatorOverride, AssetIR, AssetOverrides, Frame, Joint, JointCoupling,
                               JointLimits, JointOverride, Link, LoopClosure, Tendon, apply_overrides, validate_ir)
from unienv_sim.assets.composition import Composition, PartInterface
from unienv_sim.state.kinematics import link_pose_map


def _cabinet(**changes):
    links = tuple(Link(name) for name in ('base', 'door', 'drawer'))
    hinge = Joint('hinge', 'revolute', 'base', 'door', Pose((.1, .2, .3)), default_position=.3,
                  pivot=(.02, .03, .01), limits=JointLimits(-1., 1.), damping=.2, friction=.3, armature=.4)
    slide = Joint('slide', 'prismatic', 'door', 'drawer', axis=(0., 1., 0.), default_position=-.1)
    return AssetIR('fixture', 'base', links, (hinge, slide), **changes)


def _patch(*names):
    return AssetOverrides(joints={name: JointOverride(fixed=True) for name in names})


@pytest.mark.parametrize('key', [None, 'open'])
def test_bake_reference_pivot_keyframe_and_override(key):
    ir = _cabinet(keyframes={'home': {'hinge': -.2}, 'open': {'hinge': .8, 'slide': .1}}, default_keyframe=key)
    patch = AssetOverrides(joints={'re:.*': JointOverride(fixed=True), 'slide': JointOverride(default_position=.25)})
    assert AssetOverrides.from_dict(patch.to_dict()) == patch
    asset = Asset(ir, overrides=patch)
    expected = {'hinge': .8 if key else -.2, 'slide': .25}
    assert asset.ir.frozen_joints == expected
    assert not asset.ir.movable_joints
    assert all(not positions for positions in asset.ir.keyframes.values())
    assert [d.message for d in asset.diagnostics] == [f'joint {name} frozen at {q}' for name, q in expected.items()]
    assert asset.ir.joints[0] == Joint('hinge', 'fixed', 'base', 'door', asset.ir.joints[0].origin)
    assert AssetIR.from_dict(asset.ir.to_dict()) == asset.ir
    plain = replace(asset.ir, frozen_joints={})
    assert plain != asset.ir and plain.content_hash() != asset.ir.content_hash()
    assert not [d for d in validate_ir(asset.ir) if d.severity == 'error']
    baked = link_pose_map(asset.ir)
    for name, pose in link_pose_map(ir, expected).items():
        np.testing.assert_allclose(baked[name].position, pose.position, atol=1e-14, rtol=0)
        np.testing.assert_allclose(baked[name].quat, pose.quat, atol=1e-14, rtol=0)


def test_existing_composition_bytes_and_reference_fallback():
    # Pinned on 18cbc2ea0. Neither the content hash nor the recorded IR should drift.
    ir = AssetIR('door', 'base', (Link('base'), Link('panel')), (Joint('hinge', 'revolute', 'base', 'panel'),))
    part = SimpleNamespace(ir=ir, interface=PartInterface('arm', {'flange': Frame('flange', 'panel')}))
    patch = AssetOverrides(joints={'hinge': JointOverride(damping=.1)})
    asset = Asset.compose(Composition('door', {'door': part}, ()), name='fixture', overrides=patch)
    assert asset.ir.content_hash() == '2e29067761edf06a4b5ae02b3fe9800b259f5ea7128bab0b8b373541296399c1'
    digest = sha256(json.dumps(asset.ir.to_dict(), sort_keys=True).encode()).hexdigest()
    assert digest == '7295aba9318007fa6304e99b3e0e9ede1d5d8bb57e0a4e8f7088d78a3fec442a'
    assert 'fixed' not in patch.to_dict()['joints']['hinge']
    assert not apply_overrides(ir, AssetOverrides(joints={
        're:.*': JointOverride(fixed=True), 'hinge': JointOverride(fixed=False)}))[0].frozen_joints
    assert apply_overrides(_cabinet(), _patch('slide'))[0].frozen_joints == {'slide': -.1}


def test_coupling_must_be_frozen_together():
    ir = _cabinet(couplings=(JointCoupling('hinge', 'slide'),))
    for name in ('hinge', 'slide'):
        with pytest.raises(ValueError, match='coupling'):
            apply_overrides(ir, _patch(name))
    assert not apply_overrides(ir, _patch('hinge', 'slide'))[0].couplings


@pytest.mark.parametrize('kind', ['spherical', 'floating', 'planar'])
def test_non_scalar_refused(kind):
    ir = _cabinet()
    other = replace(ir, joints=(replace(ir.joints[0], type=kind), ir.joints[1]))
    with pytest.raises(ValueError, match='scalar'):
        apply_overrides(other, _patch('hinge'))


def test_freeze_refuses_unsupported_constraints_and_distributions():
    patch = _patch('hinge')
    with pytest.raises(ValueError, match='actuated'):
        apply_overrides(_cabinet(actuators=(Actuator('motor', 'hinge', 'effort'),)), patch)
    with pytest.raises(ValueError, match='actuated'):
        apply_overrides(_cabinet(), replace(patch, actuators={'hinge': ActuatorOverride(kind='effort')}))
    with pytest.raises(ValueError, match='tendon'):
        apply_overrides(_cabinet(tendons=(Tendon('cord', (('hinge', 1.),)),)), patch)
    with pytest.raises(ValueError, match='equality'):
        apply_overrides(_cabinet(couplings=(JointCoupling('hinge', None),)), patch)
    with pytest.raises(ValueError, match='loop closure'):
        apply_overrides(_cabinet(loop_closures=(LoopClosure('loop', 'base', 'drawer'),)), patch)
    with pytest.raises(ValueError, match='static'):
        apply_overrides(_cabinet(), AssetOverrides(joints={'hinge': JointOverride(fixed=True, default_position=Uniform(0., 1.))}))
