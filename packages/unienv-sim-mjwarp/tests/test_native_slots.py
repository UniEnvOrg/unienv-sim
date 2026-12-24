"""Compiled MJWarp variants vs a free body built from that asset alone."""
import importlib.util

import numpy as np
import pytest
import torch

from unienv_sim import Asset, ObjectSlot, ObjectSpec, Pose, SceneSpec, Uniform, make_world
from unienv_sim.conformance.scenes import asset, initialize
from unienv_sim.errors import UnsupportedError

pytestmark = pytest.mark.skipif(not torch.cuda.is_available() or importlib.util.find_spec('mujoco_warp') is None,
                                reason='requires MJWarp on CUDA')


def choices(tmp_path):
    result = []
    for i, (kind, size) in enumerate([('box', '.04 .05 .04'), ('sphere', '.04'), ('capsule', '.02 .02'),
                                      ('cylinder', '.03 .04'), ('mesh', ''), ('mesh', ''), ('box', '.036 .048 .04')]):
        path = tmp_path / f'item{i}.xml'
        mesh = ''
        attrs = f'size="{size}"'
        if kind == 'mesh':
            hull = path.with_suffix('.obj')
            hull.write_text(f'v -.03 -.03 -.04\nv .03 -.03 -.04\nv 0 .03 -.04\nv 0 0 .0{i}\n'
                            'f 1 3 2\nf 1 2 4\nf 2 3 4\nf 3 1 4\n')
            mesh = f'<asset><mesh name="hull" file="{hull.name}"/></asset>'
            attrs = 'mesh="hull"'
        path.write_text(f'''<mujoco>{mesh}<worldbody><body name="body{i}">
            <geom name="obj" type="{kind}" {attrs} mass="{1 + i * .2}" friction=".{i+1} .005 .0001"/>
            </body></worldbody></mujoco>''')
        result.append(ObjectSpec(f'item{i}', Asset.load(path), pose=Pose((0., 0., .0399))))
    return result


def world_for(options, n):
    objects = [ObjectSpec('floor', asset('drift-floor.xml'), fixed=True)]
    slots = []
    if isinstance(options, list):
        slots = [ObjectSlot('item', options, mode='native', allow_empty=True, p=[1.] + [0.]*(len(options)-1))]
    else:
        objects.append(options)
    return make_world(SceneSpec(.002, objects=objects, slots=slots), physics='mjwarp', num_envs=n, render=False, seed=5,
                      options={"adapter": {"deterministic": True}})


def trajectory(world):
    model, data = world.native
    world.step()
    contacts = data.nacon.numpy()[0]
    rows = data.contact.worldid.numpy()[:contacts]
    dist = data.contact.dist.numpy()[:contacts]
    result = {k: getattr(model, k).numpy() for k in ('body_mass', 'body_inertia', 'body_ipos', 'body_iquat')}
    result['M'] = data.M.numpy().copy()
    trace = []
    for _ in range(199):
        world.step()
        trace.append(world.tensor('qpos').clone())
    result['positions'] = torch.stack(trace, dim=1).cpu().numpy()
    return result, [np.sort(dist[rows == i]) for i in range(data.nworld)]


def test_mixed_native_variants_match_standalone(tmp_path):
    items = choices(tmp_path)
    world = world_for(items, len(items))
    try:
        initialize(world)
        model, _ = world.native
        assert model.nv == 6
        world.write_state({'item': {'choice': list(range(len(items)))}})
        mixed, contacts = trajectory(world)
    finally:
        world.close()
    single = world_for(items, 1)
    try:
        initialize(single)
        for i, item in enumerate(items):
            standalone = world_for(item, 1)
            try:
                initialize(standalone)
                # Compare identical public constant updates. The host compiler
                # computes invweight0 in float64, mjw.set_const in float32.
                import mujoco_warp as mjw
                mjw.set_const(*standalone.native)
                expected, points = trajectory(standalone)
            finally:
                standalone.close()
            single.write_state({'item': {'choice': [i], 'root_pose': [[0, 0, .0399, 1, 0, 0, 0]],
                                          'root_twist': [[0.] * 6]}})
            actual, hits = trajectory(single)
            assert len(points[0])
            for values, distances, row in [(mixed, contacts, i), (actual, hits, 0)]:
                np.testing.assert_array_equal(distances[row], points[0])
                for field, reference in expected.items():
                    np.testing.assert_array_equal(values[field][row], reference[0], err_msg=f'{i}: {field}')
    finally:
        single.close()


@pytest.mark.parametrize('fixed', [True, False])
def test_native_slot_requires_free_rigid_choice(fixed):
    item = ObjectSpec('ineligible', asset('box.urdf' if fixed else 'arm.xml'), fixed=fixed)
    world = world_for([item], 2)
    try:
        with pytest.raises(UnsupportedError, match="ineligible.*mode='park'"):
            initialize(world)
    finally:
        world.close()


def test_slot_draws_and_edits_follow_choice():
    from unienv_sim.plugins import resolve_component

    slot = ObjectSlot('item', [ObjectSpec('a', asset('box.urdf'), mass=Uniform(1., 2.),
                                          friction=Uniform(.3, .7), restitution=Uniform(.05, .4)),
                               ObjectSpec('b', asset('box.urdf'), mass=2.75, scale=1.2)],
                      mode='native', p=[1., 0.], pose=Pose((0, 0, 2)))
    w = make_world(SceneSpec(.002, slots=[slot]), physics='mjwarp', num_envs=3, render=False,
                   options={'runtime_body_properties': True}, seed=5)
    try:
        initialize(w)
        props = resolve_component('mjwarp', 'BodyProperties')(w, 'props')
        def check_draws():
            draws = w.sampled_scene().values['item']['choices']['a']
            for k in ('mass', 'friction', 'restitution'):
                np.testing.assert_allclose(props.get('item', k).cpu().numpy()[:, 0], draws[k], rtol=2e-5)

        mask = [False, True, False]
        check_draws()
        w.step()
        w.reset(mask=mask)
        props.set('item', 'mass', [[3.25]], mask=mask)
        w.write_state({'item': {'choice': [0]}}, mask=mask)
        w.write_state({'item': {'root_twist': [[0.] * 6]}}, mask=mask)
        assert props.get('item', 'mass')[1].item() == 3.25
        model, data = w.native
        arrays = [data.qpos, data.qvel, data.qacc_warmstart, model.body_mass, model.body_inertia,
                  model.body_invweight0, model.geom_friction, model.geom_solref, model.geom_size]
        from unienv_sim.conformance.test_checkpoint import _assert_tree
        before = [a.numpy()[[0, 2]] for a in arrays]
        packet = w.state(mask, include_native=True)
        w.write_state({'item': {'choice': [1]}}, mask=mask)
        assert props.get('item', 'mass')[1].item() == 2.75
        w.write_state({'item': {'choice': [0]}}, mask=mask)
        check_draws()
        w.reset(mask=mask)
        check_draws()
        w.write_state(packet, mask)
        _assert_tree(w.state(mask, include_native=True), packet)
        assert props.get('item', 'mass')[1].item() == 3.25
        for a, old in zip(arrays, before):
            np.testing.assert_array_equal(a.numpy()[[0, 2]], old)
    finally:
        w.close()


@pytest.mark.parametrize('n', [1, 3])
def test_native_pair_owners_and_masked_checkpoint(tmp_path, n):
    from unienv_sim import ContactPairsSpec
    from unienv_sim.conformance.test_checkpoint import _assert_tree
    from unienv_sim.plugins import resolve_component

    slot = ObjectSlot('item', choices(tmp_path), mode='native', allow_empty=True)
    floor = ObjectSpec('floor', asset('drift-floor.xml'), fixed=True)
    scene = SceneSpec(.002, slots=[slot], objects=[floor], contact_pairs=ContactPairsSpec())
    w = make_world(scene, physics='mjwarp', num_envs=n, render=False, seed=5)
    try:
        initialize(w)
        first = np.arange(n) == 0
        props = resolve_component('mjwarp', 'BodyProperties')(w, 'props')
        w.write_state({'item': {'choice': [4, 1, -1][:n]}})
        w.step()
        saved = w.state(first, include_native=True)
        def check_names(ids):
            r = w.contact_pairs(refresh='collision')
            for row, i in enumerate(ids[:n]):
                if i == -1:
                    assert r.count[row] == 0
                    continue
                assert r.count[row] == 1
                names = {w.contact_pair_names[int(idx[row, 0])] for idx in (r.a, r.b)}
                assert ('item', f'body{i}', 'obj') in names
        check_names([4, 1, -1])
        w.write_state({'item': {'choice': [6, 0, 3][:n]}})
        check_names([6, 0, 3])
        np.testing.assert_allclose(props.get('item', 'friction').cpu().numpy()[:, 0], [.7, .1, .4][:n])
        other = w.state(~first, include_native=True)
        w.write_state(saved, first)
        _assert_tree(w.state(~first, include_native=True), other)
        _assert_tree(w.state(first, include_native=True), saved)
        check_names([4, 0, 3])
    finally:
        w.close()


def test_native_slot_refuses_explicit_pair(tmp_path):
    from unienv_sim import NativeElement

    def pair(ctx, _):
        a, b = (g.name for g in ctx.builder.geoms)
        return ctx.builder.add_pair(name='authored', geomname1=a, geomname2=b)

    a, b = choices(tmp_path)[:2]
    scene = SceneSpec(.002, objects=[a], slots=[ObjectSlot('item', [b], mode='native')],
                      native_elements=[NativeElement('pair', 'mjwarp', 'pair', callback=pair)])
    w = make_world(scene, physics='mjwarp', num_envs=1, render=False)
    try:
        with pytest.raises(UnsupportedError, match="item1.*explicit contact pairs.*mode='park'"):
            initialize(w)
    finally:
        w.close()
