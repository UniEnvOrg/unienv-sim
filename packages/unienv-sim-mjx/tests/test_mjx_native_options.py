import pytest

from unienv_sim import Asset, ObjectSpec, PhysicsSpec, SceneSpec, make_world
from unienv_sim.conformance.scenes import arm_scene, initialize
from unienv_sim.errors import SelectionError


def test_option_reaches_compiled_jax_model(tmp_path):
    pytest.importorskip('mujoco.mjx')
    scene = arm_scene()
    scene.physics = PhysicsSpec(backends={'mujoco': {'option': {'iterations': 17}},
                                         'mjx': {'option': {'solver': 'cg', 'ls_iterations': 7,
                                                            'fricmix': 'geometric', 'solmix': 'series'},
                                                 'adapter': {'timestep': .001}}})
    world = make_world(scene, physics='mjx', device='cpu')
    try:
        initialize(world)
        world.step()
        option = world.native[0].opt
        assert option.solver.name == 'CG'
        assert option.fricmix.name == 'GEOMETRIC' and option.solmix.name == 'SERIES'
        assert option.iterations == 17 and option.ls_iterations == 7
        assert float(option.timestep) == pytest.approx(.001)
        report = world.build_report()['native_options']['physics']
        assert report['sections'] == {'mujoco': 'applied', 'mjx': 'applied'}
        assert report['effective']['option']['solver'] == 'cg'
    finally:
        world.close()

    # A verbatim file passes asset selection, but JAX never evaluates the
    # nonlinear terms. Refuse before lowering the compiled host model.
    import mujoco

    source = tmp_path / 'spring.xml'
    source.write_text('''<mujoco><compiler angle="radian"/><worldbody>
        <body name="base"><body name="tip"><joint name="j" stiffness="2 3 4"/>
        <geom size=".1" mass="1"/></body></body></worldbody></mujoco>''')
    model = mujoco.MjModel.from_xml_path(str(source))
    data = mujoco.MjData(model)
    data.qpos[0] = .5
    mujoco.mj_forward(model, data)
    assert data.qfrc_passive[0] == pytest.approx(-2.25)
    handle = Asset.load(source).handle('mjx', 'physics')
    assert handle.file('mjcf') == source and handle.native
    spring_scene = SceneSpec(.02, objects=[ObjectSpec('spring', str(source), fixed=True)])
    world = make_world(spring_scene, physics='mjx', device='cpu')
    try:
        with pytest.raises(SelectionError, match='nonlinear joint stiffness') as caught:
            initialize(world)
        item, = caught.value.items
        assert (item.category, item.rule_id) == ('refused', 'physics.mjx.joint_spring.nonlinear')
        assert item.subject_id.startswith('joint/') and item.subject_id.endswith('j')
    finally:
        world.close()


def test_mjx_warp_requires_cuda_and_scopes_capacity_to_impl():
    pytest.importorskip('mujoco.mjx')
    for options, match in (({'impl': 'warp'}, 'does not support device'),
                           ({'impl': 'jax', 'naconmax': 64}, 'only for impl'),
                           ({'impl': 'auto'}, 'impl must be')):
        world = make_world(arm_scene(), physics='mjx', device='cpu', options=options)
        try:
            with pytest.raises(ValueError, match=match):
                world.freeze_scene()
        finally:
            world.close()


def test_host_open_resolves_mjx_implementation_before_adopting_capabilities(monkeypatch):
    from unienv_sim import __version__
    from unienv_sim.remote.documents import scene_document
    from unienv_sim.remote.endpoint import WIRE_VERSION, Endpoint, MainThread
    from unienv_sim_mjx import world as adapter
    from unienv_sim_mjx.spec import BACKEND

    # No GPU needed: substitute only the device discovery, not the constructor,
    # plugin selector, endpoint or plan. The latter must agree on Warp's contract.
    class Cuda:
        platform = 'gpu'

    monkeypatch.setattr(adapter, '_device', lambda _: Cuda())
    endpoint = Endpoint(BACKEND, MainThread())
    scene = SceneSpec(.02)
    try:
        endpoint.dispatch('open', (WIRE_VERSION, __version__, ['physics'], scene_document(scene),
                                  2, None, None, {'adapter': {'impl': 'warp'}}), {})
        assert endpoint.obj.impl == 'warp'
        assert endpoint.obj.capabilities.devices == ('cuda',)
        assert endpoint.obj.capabilities.native_checkpoint is False
    finally:
        endpoint.close()


def test_friction_hold_reaches_compiled_jax_model():
    pytest.importorskip('mujoco.mjx')
    from unienv_sim import RobotSpec
    from unienv_sim.assets import AssetIR, Inertial, Joint, Link

    tip = Link('tip', Inertial(.003, com=(.02, 0., 0.), inertia=(1e-6, 2e-6, 2e-6, 0., 0., 0.)))
    joint = Joint('hand', 'continuous', 'base', 'tip', axis=(0., 1., 0.), friction=.0009, friction_hold=True)
    clock = Asset(AssetIR('clock', 'base', (Link('base'), tip), (joint,)))
    scene = SceneSpec(.005, robots=[RobotSpec('clock', clock)])
    world = make_world(scene, physics='mjx', device='cpu')
    try:
        initialize(world)
        expected = [.9999, .9999, .001, .5, 2.]
        assert world.native[0].dof_solimp[0].tolist() == pytest.approx(expected)
        effective = world.build_report()['native_options']['physics']['effective']
        assert effective['friction_hold'] == {'joints': {'clock': ['hand']}, 'solimpfriction': expected}
    finally:
        world.close()
