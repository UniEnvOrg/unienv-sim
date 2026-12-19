"""Cross-entity explicit friction on the MuJoCo family."""
import os
from contextlib import closing
from dataclasses import replace

import numpy as np
import pytest
from unienv_sim import NativeElement, ObjectSlot, ObjectSpec, Pose, SceneSpec, make_world
from unienv_sim.conformance.scenes import contact_scene, host, initialize
from unienv_sim.plugins import resolve_component
from unienv_sim_mujoco.model import mj


def _grip(mu, *, a='pad', b='hand', links=None, name='grip'):
    return NativeElement(name, 'mujoco', 'contact_pair', {'a': [a, None], 'b': [b, links], 'friction': [mu]})


def _object(path, name, geoms, z=0., *, fixed=False, defaults=''):
    src = path / f'{name}.xml'
    src.write_text(f'<mujoco>{defaults}<worldbody><body name="base">{geoms}</body></worldbody></mujoco>')
    return ObjectSpec(name, str(src), pose=Pose((0., 0., z)), fixed=fixed)


def _press(path, mu=None, *, priority=2):
    table = _object(path, 'table', '<geom name="top" type="box" size=".5 .5 .01"/>', -.01, fixed=True)
    pad = _object(path, 'pad', '<geom name="foam" type="box" size=".08 .05 .01" mass=".05"/>', .01,
                  defaults=f'<default><geom priority="{priority}" friction=".6 .007 .0003" '
                           'solref=".008 1" solimp=".82 .9 .002"/></default>')
    hand = _object(path, 'hand', '<geom name="tip" type="box" size=".025 .025 .01" mass=".5" '
                   'friction=".9 .003 .0006" solref=".006 1"/>', .03)
    return SceneSpec(.001, objects=[table, pad, hand], native_elements=[] if mu is None else [_grip(mu)])


def _drag(scene, *, option=None, direct=False):
    with closing(initialize(make_world(scene, physics='mujoco', render=False, options={'option': option or {}}))) as w:
        m, d = w.native_snapshot(0)
    result = []
    if direct:
        d.qpos[9] += 1.
        d.qvel[0] = .4
    for i in range(200):
        if not direct:
            d.qvel[6] = min(.12, .002 * i)
            d.qvel[9:] = 0.
        mj.mj_step(m, d)
        result.append(np.r_[d.qpos, d.qvel, d.ncon])
    return np.asarray(result)


@pytest.mark.parametrize('priority,option,mu', [
    (2, {}, .6), (0, {}, .9),
    (2, {'solmix': 'series', 'fricmix': 'min'}, .6),
    (0, {'solmix': 'series', 'fricmix': 'min'}, .6),
])
def test_dynamic_equivalence(tmp_path, priority, option, mu):
    baseline = _drag(_press(tmp_path, priority=priority), option=option)
    explicit = _drag(_press(tmp_path, mu, priority=priority), option=option)
    assert baseline[-1, 7] > .01 and baseline[-1, -1] == 8
    np.testing.assert_allclose(explicit, baseline, rtol=0., atol=1e-10)


def test_direct_table_drag_unchanged(tmp_path):
    baseline = _drag(_press(tmp_path), direct=True)
    explicit = _drag(_press(tmp_path, 1.1), direct=True)
    assert baseline[-1, 0] > .005 and baseline[-1, -1] == 4
    np.testing.assert_allclose(explicit, baseline, rtol=0., atol=1e-10)


def test_lengths_and_mixed_fields(tmp_path):
    pad = _object(tmp_path, 'pad', '<geom name="a" size=".1" margin=".001" gap=".0001" '
                  'friction=".5 .006 .0001" solref="-3000 -700" condim="4"/>')
    hand = _object(tmp_path, 'hand', '<geom name="b" size=".05" margin=".001" gap=".0001" '
                   'friction=".6 .002 .0001"/>', .2)
    hand.scale = 2.  # Doubles margin, gap, torsion and rolling exactly once.
    scene = SceneSpec(.002, objects=[pad, hand])
    for elements in ([], [_grip(.6)]):
        with closing(initialize(make_world(replace(scene, native_elements=elements), physics='mujoco', render=False))) as w:
            m, d = w.native_snapshot(0)
            mj.mj_forward(m, d)
            c = d.contact[0]
            assert c.includemargin == pytest.approx(.003)
            assert c.dim == 4
            np.testing.assert_allclose(c.friction, [.6, .6, .006, .0002, .0002])
            np.testing.assert_allclose(c.solref, [-3000., -700.])
            if elements:
                assert m.pair_margin[0] == pytest.approx(.003)
                assert m.pair_gap[0] == pytest.approx(.0003)
            for distance, count in [(.00325, 1), (.00331, 0)]:
                d.qpos[9] = .2 + distance
                mj.mj_forward(m, d)
                assert d.ncon == count


@pytest.fixture(params=['mujoco', 'mjwarp'])
def backend(request):
    if request.param == 'mjwarp' and os.environ.get('UNIENV_TEST_MJWARP_GPU') != '1':
        pytest.skip('set UNIENV_TEST_MJWARP_GPU=1 for the Warp CUDA parity probe')
    if request.param == 'mjx':
        pytest.importorskip('unienv_sim_mjx')
        pytest.importorskip('mujoco.mjx')
    return request.param


@pytest.mark.parametrize('backend', ['mujoco', 'mjwarp', 'mjx'], indirect=True)
def test_top_press_and_contact_sensors(tmp_path, backend):
    options = {'option': {'cone': 'elliptic', 'impratio': 10.}}
    for mu in (None, .6, 1.1):
        with closing(make_world(_press(tmp_path, mu), physics=backend, render=False, options=options)) as w:
            contact = resolve_component(backend, 'Contact')
            partner = contact(w, 'grip_force', 'hand', partner=('pad', None))
            total = contact(w, 'all_force', 'hand')
            initialize(w)
            partner.after_reload()
            total.after_reload()
            if mu is not None:
                assert w.build_report()['native_elements']['grip']['status'] == 'built'
            trace = []
            for i in range(200):
                w.write_state({'hand': {'root_twist': [[min(.12, .002 * i), 0., -.008, 0., 0., 0.]]}})
                w.step()
                if (i + 1) % 20 == 0:
                    state = w.state()
                    trace.append([host(state[name]['root_pose'])[0, 0] for name in ('pad', 'hand')])
            x, tip = trace[-1]
            assert tip > .017
            if mu is None:
                assert x < .001
                baseline = trace
            elif mu == .6:
                np.testing.assert_allclose(trace, baseline, rtol=0., atol=1e-5)
            else:
                assert .7 * tip < x <= tip
            force = host(partner.get_observation()['net_force'])
            np.testing.assert_allclose(force, host(total.get_observation()['net_force']), atol=1e-5)
            assert force[0, 0, 2] > 1. and force[0, 0, 0] < -1.


def test_all_compatible_geoms_no_double_count(tmp_path, backend):
    # Four overlapping combinations in group 1, one in group 2. The four
    # cross-group combinations must not become collidable.
    geoms = '<geom size=".1" pos="-.01 0 0"/><geom size=".1" pos=".01 0 0"/>'
    pad = _object(tmp_path, 'pad', geoms + '<geom size=".1" contype="2" conaffinity="2"/>')
    hand = _object(tmp_path, 'hand', geoms + '<geom size=".1" contype="2" conaffinity="2"/>', .18)
    for elements in ([], [_grip(1.1)]):
        scene = SceneSpec(.002, objects=[pad, hand], native_elements=elements)
        with closing(initialize(make_world(scene, physics=backend, render=False))) as w:
            assert w.host_model.npair == 5 * len(elements)
            assert w.host_model.nexclude == len(elements)
            w.step()
            if backend == 'mujoco':
                assert w.native_snapshot(0)[1].ncon == 5
            else:
                assert w.native[1].nacon.numpy()[0] == 5


def test_disjoint_links_and_overlap(tmp_path):
    pad = _object(tmp_path, 'pad', '<geom name="foam" size=".1"/>')
    hand = _object(tmp_path, 'hand', ''.join(
        f'<body name="{name}"><geom name="tip_{name}" size=".02"/></body>' for name in ('A', 'B')), fixed=True)
    a, b = _grip(1., links=['A']), _grip(1.2, links=['B'], name='other')
    scene = SceneSpec(.002, objects=[pad, hand], native_elements=[a, b])
    with closing(initialize(make_world(scene, physics='mujoco', render=False))) as w:
        m = w.host_model
        assert m.npair == 2
        assert {m.geom(int(g)).name.split(':')[-1]: f for g, f in zip(m.pair_geom2, m.pair_friction[:, 0])} == {
            'tip_A': 1., 'tip_B': 1.2}
    overlap = _grip(1.2, links=['A'], name='other')
    with closing(make_world(replace(scene, native_elements=[a, overlap]), physics='mujoco', render=False)) as w:
        with pytest.raises(ValueError, match='existing explicit pair'):
            initialize(w)


@pytest.mark.parametrize('element,error', [
    (_grip(1., b='pad'), 'different entities'), (_grip(1., a='other'), 'unknown rigid entity'),
    (_grip(1., links=['missing']), 'missing'), (_grip(-1.), 'friction'), (_grip(True), 'friction'),
])
def test_rejected_selectors_and_coefficients(tmp_path, element, error):
    with closing(make_world(replace(_press(tmp_path), native_elements=[element]), physics='mujoco', render=False)) as w:
        with pytest.raises(ValueError, match=error):
            initialize(w)


def test_no_property_writes(tmp_path, backend):
    with closing(initialize(make_world(_press(tmp_path, 1.1), physics=backend, render=False,
                                       options={'runtime_body_properties': True}))) as w:
        properties = resolve_component(backend, 'BodyProperties')(w, 'properties')
        for prop in ('friction', 'restitution'):
            with pytest.raises(ValueError, match='explicitly paired'):
                properties.set('pad', prop, [[.2]])


def test_record_and_ignore():
    element = _grip(1.1, a='box', b='floor')
    scene = replace(contact_scene(), native_elements=[element])
    restored = SceneSpec.from_dict(scene.to_dict())
    assert restored.native_elements[0] == element
    for backend, status in [('mujoco', 'built'), ('reference', 'ignored')]:
        with closing(initialize(make_world(restored, physics=backend, render=False))) as w:
            assert w.build_report()['native_elements']['grip']['status'] == status


def test_parking(tmp_path, backend):
    from unienv_sim_mujoco.contacts import PARKED_PAIR_MARGIN

    choices = [_object(tmp_path, name, '<geom size=".05" margin=".002"/>') for name in ('a', 'b')]
    hand = _object(tmp_path, 'hand', '<geom size=".05"/>', .1)
    scene = SceneSpec(.002, objects=[hand], slots=[ObjectSlot('pad', choices, mode='park', p=[1, 0])],
                      native_elements=[_grip(1.1)])
    with closing(initialize(make_world(scene, physics=backend, render=False))) as w:
        for choice in [0, 1, 0]:
            w.write_state({'pad': {'choice': [choice]}})
            margins = (w.native_model(0).pair_margin if backend == 'mujoco' else w.native[0].pair_margin.numpy()[0])
            assert margins[choice] == pytest.approx(.002)
            assert margins[1 - choice] == pytest.approx(PARKED_PAIR_MARGIN)


def test_existing_native_pair_and_exclusion(tmp_path):
    def authored(context, element):
        spec = context.builder
        pad, hand = spec.geoms[1:]
        if element.name == 'paired':
            return spec.add_pair(geomname1=hand.name, geomname2=pad.name)
        return spec.add_exclude(bodyname1=pad.parent.name, bodyname2=hand.parent.name)

    scene = _press(tmp_path)
    for name in ('paired', 'excluded'):
        scene.native_elements = [NativeElement(name, 'mujoco', 'custom', callback=authored), _grip(1.1)]
        with closing(make_world(scene, physics='mujoco', render=False)) as w:
            if name == 'paired':
                with pytest.raises(ValueError, match='existing explicit pair'):
                    initialize(w)
            else:
                initialize(w)
                assert w.host_model.nexclude == 1 and not w.host_model.npair


def test_sampled_friction_refused(tmp_path):
    from unienv_sim import Uniform
    from unienv_sim.assets import AssetOverrides, GeomOverride

    scene = _press(tmp_path, 1.1)
    scene.objects[1].overrides = AssetOverrides(geoms={'base/foam': GeomOverride(friction=Uniform(.5, .6))})
    with closing(make_world(scene, physics='mujoco', render=False)) as w:
        with pytest.raises(ValueError, match='cannot override an explicit contact pair'):
            initialize(w)


def test_coefficients_and_global_override(tmp_path):
    option = {'enableflags': ['override'], 'o_margin': .0005, 'o_friction': [.8, .8, .01, .001, .001],
              'o_solref': [.015, 1.], 'o_solimp': [.7, .9, .002, .5, 2.]}
    for coefficients, expected in [([1.1], [1.1, 1.1, .01, .001, .001]),
                                   ([1.1, .02], [1.1, 1.1, .02, .001, .001]),
                                   ([1.1, .02, .003], [1.1, 1.1, .02, .003, .003])]:
        scene = _press(tmp_path, 1.1)
        scene.native_elements[0].data['friction'] = coefficients
        with closing(initialize(make_world(scene, physics='mujoco', render=False, options={'option': option}))) as w:
            m, d = w.native_snapshot(0)
            np.testing.assert_allclose(m.pair_friction[0], expected)
            np.testing.assert_allclose(m.pair_solref[0], option['o_solref'])
            np.testing.assert_allclose(m.pair_solimp[0], option['o_solimp'])
            mj.mj_forward(m, d)
            assert d.contact[4].includemargin == pytest.approx(option['o_margin'])
            np.testing.assert_allclose(d.contact[4].friction, option['o_friction'])


def test_fixed_entities_do_not_acquire_contacts(tmp_path):
    objects = [_object(tmp_path, name, '<geom size=".1"/>', z, fixed=True)
               for name, z in [('pad', 0.), ('hand', .18)]]
    for elements in ([], [_grip(1.1)]):
        scene = SceneSpec(.002, objects=objects, native_elements=elements)
        with closing(initialize(make_world(scene, physics='mujoco', render=False))) as w:
            m, d = w.native_snapshot(0)
            mj.mj_forward(m, d)
            assert m.npair == m.nexclude == d.ncon == 0


@pytest.mark.parametrize('parent_joint,child_joint,disable_filter,expected', [
    (True, True, False, 0), (True, True, True, 1),  # parent filter toggled
    (False, True, False, 1),  # the world weld island is exempt
    (True, False, True, 0), (False, False, True, 0),  # same weld island
])
def test_attached_body_filters(parent_joint, child_joint, disable_filter, expected):
    from types import SimpleNamespace
    from unienv_sim.assets import AssetIR, Link
    from unienv_sim_mujoco.model import Part
    from unienv_sim_mujoco.native_elements import contact_pair

    # SceneSpec normally assembles independent roots. Exercise the native
    # handler directly with an entity attached to a link of another entity.
    parts = {name: Part(name, name, AssetIR(name, name, (Link(name),)), '', name) for name in ('pad', 'hand')}
    for explicit in (False, True):
        spec = mj.MjSpec()
        if disable_filter:
            spec.option.disableflags |= int(mj.mjtDisableBit.mjDSBL_FILTERPARENT)
        parent = spec.worldbody.add_body(name='mount')
        if parent_joint:
            parent.add_joint()
        pad = parent.add_body(name='pad')
        pad.add_geom(name='foam', size=[.1, 0, 0])
        child = pad.add_body(name='wrist', pos=[0, 0, .18])
        if child_joint:
            child.add_joint()
        child.add_body(name='hand').add_geom(name='tip', size=[.1, 0, 0])
        if explicit:
            contact_pair(SimpleNamespace(builder=spec, world=SimpleNamespace(_parts=parts)), _grip(1.1))
        m = spec.compile()
        d = mj.MjData(m)
        mj.mj_forward(m, d)
        assert m.npair == m.nexclude == (expected if explicit else 0)
        assert d.ncon == expected
