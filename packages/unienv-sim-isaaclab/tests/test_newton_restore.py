"""Full native checkpoints include model parameters, even for masked restores."""
from dataclasses import replace

import numpy as np
import pytest

from unienv_sim.conformance.scenes import arm_scene, contact_scene, host, initialize

pytestmark = [pytest.mark.gpu, pytest.mark.newton]


def test_parameter_comparison(isaac_backend):
    import torch
    from newton import ModelFlags
    from unienv_sim_isaaclab._native_checkpoint import _changed_parameters

    mass = ModelFlags.BODY_INERTIAL_PROPERTIES
    shape = ModelFlags.SHAPE_PROPERTIES
    dof = ModelFlags.JOINT_DOF_PROPERTIES
    live = {mass.name: {'body_mass': torch.ones(2, 1, device='cuda')},
            shape.name: {'shape_material_mu': torch.ones(2, 2, device='cuda')}, dof.name: {}}
    rows = torch.tensor([1], device='cuda')
    saved = {k: {f: v[rows] for f, v in g.items()} for k, g in live.items()}
    live[mass.name]['body_mass'][0] = 2.
    assert _changed_parameters(live, saved, rows) == []
    live[shape.name]['shape_material_mu'][1, 0] += torch.finfo(torch.float32).eps
    assert _changed_parameters(live, saved, rows) == [shape]
    live[mass.name]['body_mass'][1] = float('nan')
    saved[mass.name]['body_mass'][0] = float('nan')
    assert _changed_parameters(live, saved, rows) == [mass, shape]


@pytest.mark.parametrize('parameter', ['mass', 'friction', 'gain'])
def test_native_model_restore(isaac_backend, isaac_world, parameter):
    from unienv_sim_isaaclab.components import BodyProperties

    scene = replace(contact_scene(), robots=arm_scene().robots)
    w = initialize(isaac_world(scene, physics=isaac_backend, render=False, num_envs=2))
    w.set_actuator_targets('arm', 'position', [[.8], [.6]], actuator_ids=[1])
    for _ in range(6):
        w.step()
    first, second = [True, False], [False, True]
    before = w.native_state(second)
    same = w.native_state(first)
    model = w.native.backend_manager.backend.solver.mjw_model

    def read():
        w.state()  # publish changes via Lab's public read path, without a step
        field = {'mass': model.body_mass, 'friction': model.geom_friction, 'gain': model.actuator_gainprm}[parameter]
        return field.numpy().copy()

    def tick():
        w.step()
        return {f'{k}/{name}': host(value).tobytes() for k, body in w.state(second).items()
                for name, value in body.items()}

    def edit():
        if parameter == 'gain':  # write outside the adapter
            w.native_assets['arm'].write_joint_stiffness_to_sim_index(stiffness=21., env_ids=[1])
        else:
            BodyProperties(w).set('box', parameter, [[.375]], mask=second)

    original = read()
    edit()
    # Only the unselected row changed. Its pending edit must still reach the solver.
    w.write_native_state(same, first)
    edited = read()
    np.testing.assert_array_equal(edited[0], original[0])
    assert not np.array_equal(edited[1], original[1])
    checkpoint = w.native_state(second)
    expected = tick()
    w.write_native_state(before, second)
    np.testing.assert_array_equal(read(), original)
    w.write_native_state(checkpoint, second)
    np.testing.assert_array_equal(read(), edited)
    assert tick() == expected

    # Undo an edit before any read or step has notified the solver about it.
    w.write_native_state(before, second)
    np.testing.assert_array_equal(read(), original)
    edit()
    w.write_native_state(before, second)
    np.testing.assert_array_equal(read(), original)
