"""Compile authored drives without downloading the hand meshes."""
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np
import pytest


_EEFS = Path(__file__).resolve().parents[3] / 'library/robots/parts/eefs'


def _compile(part):
    mj = pytest.importorskip('mujoco')
    file, = (p for p in (_EEFS / part).glob('*.xml') if p.name != 'pbr-materials.xml')
    root = ET.parse(file).getroot()
    # Drop geometry and material references, keeping joint and actuator inheritance.
    for parent in root.iter():
        for child in list(parent):
            if child.tag == "geom" and child.get("mass") and parent.tag == "body":
                # Retain the mass of Wave links whose inertia comes from a mesh.
                ET.SubElement(parent, "geom", type="sphere", size=".005", mass=child.get("mass"))
            if child.tag in {'asset', 'geom'}:
                parent.remove(child)
    model = mj.MjModel.from_xml_string(ET.tostring(root, encoding='unicode'))
    assert np.all(model.actuator_biastype == mj.mjtBias.mjBIAS_AFFINE)
    assert np.all(model.actuator_forcelimited)
    np.testing.assert_array_equal(model.actuator_gainprm[:, 0], -model.actuator_biasprm[:, 1])
    return model


def test_franka_jaw_governor():
    m = _compile('franka_hand')
    np.testing.assert_array_equal(m.actuator_gainprm[:, 0], [20000., 20000.])
    np.testing.assert_array_equal(m.actuator_biasprm[:, 2], [0., 0.])
    assert m.actuator_ctrllimited.all()
    np.testing.assert_array_equal(m.actuator_ctrlrange, [[0., .04]] * 2)
    np.testing.assert_array_equal(m.actuator_forcerange, [[-70., 70.]] * 2)
    np.testing.assert_array_equal(m.dof_armature, [5., 5.])
    np.testing.assert_array_equal(m.dof_damping, [1400., 1400.])
    np.testing.assert_array_equal(m.eq_solimp[0, :3], [.999, .999, .001])


@pytest.mark.parametrize('family', ['dex3', 'sharpa_wave'])
def test_drive_mirrors(family):
    left, right = (_compile(f'{family}_{side}') for side in ('left', 'right'))
    # Match actuator order by joint name. Anatomical joint stops may be
    # mirrored in sign; control units, force clamps and passive terms must agree.
    def joints(model, side):
        return [model.joint(j).name.removeprefix(side) for j in model.actuator_trnid[:, 0]]

    assert joints(left, 'left_') == joints(right, 'right_')
    for key in ('actuator_gaintype', 'actuator_dyntype', 'actuator_dynprm',
                'actuator_gainprm', 'actuator_biasprm', 'actuator_gear', 'actuator_ctrllimited',
                'actuator_forcerange', 'jnt_actfrclimited', 'jnt_actfrcrange',
                'dof_damping', 'dof_armature', 'dof_frictionloss'):
        np.testing.assert_array_equal(getattr(left, key), getattr(right, key), err_msg=key)
    if family == 'dex3':
        # The joint coordinates are mirrored, so the command limits are too.
        for hand in (left, right):
            assert hand.nu == 7 and hand.actuator_ctrllimited.all()
            np.testing.assert_array_equal(hand.actuator_ctrlrange, hand.jnt_range[hand.actuator_trnid[:, 0]])
        np.testing.assert_array_equal(left.actuator_ctrlrange, -right.actuator_ctrlrange[:, ::-1])
        np.testing.assert_array_equal(left.actuator_gainprm[:, 0], [4, 4, 3, 5, 3, 5, 3])
        np.testing.assert_array_equal(-left.actuator_biasprm[:, 2], [.1] + [.035] * 6)
        np.testing.assert_array_equal(left.dof_damping, [.4703] + [.08531] * 6)
        np.testing.assert_array_equal(left.actuator_forcerange, [[-1.498, 1.498]] + [[-.76, .76]] * 6)
        assert left.jnt_actfrclimited.all()
        np.testing.assert_array_equal(left.jnt_actfrcrange, left.actuator_forcerange)
    else:
        assert left.nu == 22 and left.actuator_ctrllimited.all()
        np.testing.assert_array_equal(left.actuator_ctrlrange, right.actuator_ctrlrange)
        thumb = [13.9, 26.4, 9.52, 13.24, 1.8]
        finger = [9.52, 13.24, 1.8, 1.8]
        np.testing.assert_array_equal(left.actuator_gainprm[:, 0], thumb + finger * 3 + [2.76] + finger)
        assert not left.actuator_biasprm[:, 2].any()
        np.testing.assert_allclose(left.dof_damping * 7.5, left.actuator_forcerange[:, 1])


@pytest.mark.parametrize('family,armature', [('wuji2', .00024776948539584), ('wuji2_3', .0002411760962304)])
@pytest.mark.parametrize('variant', ['', 'cover_', 'glove_'])
def test_wuji_armature_and_drives(family, armature, variant):
    # Only 2.2 Bare retains the older tool-hold tuning.
    firm = family == 'wuji2' and not variant
    for side in ('left', 'right'):
        m = _compile(f'{family}_{variant}{side}')
        assert m.nu == 20
        assert m.joint('thumb_cmc_flex').armature[0] == armature
        assert m.actuator('THJ0').gainprm[0] == pytest.approx(2. if firm else .40844710645)
        assert -m.actuator('THJ0').biasprm[2] == pytest.approx(.05 if firm else .02088201026)
        np.testing.assert_array_equal(m.actuator_ctrlrange, m.jnt_range[m.actuator_trnid[:, 0]])
