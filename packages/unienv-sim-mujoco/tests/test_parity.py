"""Negative controls for the loaded actuator oracle and public native readback."""
import numpy as np
import pytest


def _coupled_model(path):
    path.write_text('''<mujoco><option gravity="0 0 0"/><worldbody><body name="mount">
      <body name="a"><joint name="slide_a" type="slide" axis="1 0 0" range="-.1 .1"/>
        <geom condim="1" friction="0 0 0" name="ga" type="sphere" size=".04" mass=".1" contype="0" conaffinity="0"/></body>
      <body name="b" pos="0 0 .07"><joint name="slide_b" type="slide" axis="1 0 0" range="-.1 .1"/>
        <geom condim="1" friction="0 0 0" name="gb" type="sphere" size=".04" mass=".1" contype="0" conaffinity="0"/></body>
      </body></worldbody><equality><joint joint1="slide_b" joint2="slide_a" solimp=".05 .05 .001"/>
      </equality><actuator><position name="drive" joint="slide_a" kp="2000"/></actuator></mujoco>''')
    return path


def test_native_constraint_rows_are_conditioned_by_the_authored_pose(tmp_path):
    import mujoco as mj
    from unienv_sim import Asset
    from unienv_sim_mujoco._parity import authored_model, authored_rows, constraint_rows

    ir = Asset.load(_coupled_model(tmp_path / 'arm.xml')).ir
    root = np.array([0., 0., 0., 1., 0., 0., 0.])
    rows = authored_rows(ir, [0., 0.], root, fixed=True)
    assert rows['resistance'] == pytest.approx([380.])  # Two 0.1 kg coordinates, imp=.05.
    np.testing.assert_array_equal(rows['jacobian'], [[-1., 1.]])
    assert rows['friction_bounds'] == [None]
    assert authored_rows(ir, [.01, 0.], root, fixed=True) is None  # Nonzero preload.
    model = authored_model(ir)
    data = mj.MjData(model)
    mj.mj_fwdPosition(model, data)
    sparse = int(mj.mjtJacobian.mjJAC_SPARSE)
    model.opt.jacobian = sparse
    data = mj.MjData(model)
    mj.mj_fwdPosition(model, data)
    assert constraint_rows(mj, model, data, [0, 1]) == rows


@pytest.mark.parametrize(('gate', 'expect'), [
    ('none', 'approximated'), ('baseline', 'failed'), ('perturbed', 'failed'),
    ('real_perturbed', 'failed'), ('unknown_baseline', 'failed'), ('unknown_perturbed', 'failed'),
    ('gain', 'failed'), ('authored', 'failed'),
])
def test_loaded_response_does_not_waive_contact_or_parameter_changes(tmp_path, monkeypatch, gate, expect):
    from unienv_sim import Asset
    from unienv_sim.assets import loaded_parity as lp
    from unienv_sim_mujoco import _parity
    from unienv_sim_mujoco.world import MujocoWorld

    read = lp.stepped_contact_evidence
    if gate in ('baseline', 'perturbed', 'unknown_baseline', 'unknown_perturbed'):
        arms = iter([gate.endswith('baseline'), gate.endswith('perturbed')])

        def inject(world, entity):
            data = read(world, entity)
            assert data['active_contacts'] == 0
            return (None if gate.startswith('unknown_') else dict(data, active_contacts=1)) if next(arms) else data

        monkeypatch.setattr(lp, 'stepped_contact_evidence', inject)
    real_contact_reads = []
    if gate == 'real_perturbed':
        step = MujocoWorld.step
        steps = iter([False, True])

        def activate_on_perturbation(self):
            if next(steps):
                model = self.native_model(0)
                ids = [model.geom(f'__entity0:{name}').id for name in ('ga', 'gb')]
                model.geom_contype[ids] = 1
                model.geom_conaffinity[ids] = 1
                # Also make the body-level aggregate collision masks
                # visible to the native broadphase for this test fixture.
                model.body_contype[model.geom_bodyid[ids]] = 1
                model.body_conaffinity[model.geom_bodyid[ids]] = 1
            return step(self)

        def trace(world, entity):
            result = read(world, entity)
            real_contact_reads.append(result['active_contacts'])
            return result

        monkeypatch.setattr(MujocoWorld, 'step', activate_on_perturbation)
        monkeypatch.setattr(lp, 'stepped_contact_evidence', trace)
    if gate == 'gain':
        base = MujocoWorld.compile

        def modify_drive(self):
            base(self)
            self.native_model(0).actuator_gainprm[0, 0] *= 1.3

        monkeypatch.setattr(MujocoWorld, 'compile', modify_drive)
    if gate == 'authored':
        authored_rows = _parity.authored_rows

        def disagree(*args, **kwargs):
            rows = authored_rows(*args, **kwargs)
            return dict(rows, resistance=[val * 1.3 for val in rows['resistance']])

        monkeypatch.setattr(_parity, 'authored_rows', disagree)
    result = lp.run_loaded(Asset.load(_coupled_model(tmp_path / 'arm.xml')), 'mujoco', device='cpu', samples=1)
    rows = [r for r in result['items'] if r['check'] == 'actuator_response']
    assert len(rows) == 1, result
    assert rows[0]['status'] == expect, result
    if gate == 'none':
        assert result['status'] == 'passed_with_approximation'
        assert rows[0]['explanation']['perturbed_contacts']['active_contacts'] == 0
    else:
        assert result['status'] == 'failed'
    if gate == 'real_perturbed':
        assert len(real_contact_reads) == 2 and real_contact_reads[0] == 0 < real_contact_reads[1]
