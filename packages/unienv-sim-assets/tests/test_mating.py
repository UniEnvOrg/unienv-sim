"""Exercise the diagnostic on actual triangulated plates through assembled FK."""
from math import cos, pi, sin

import numpy as np
import pytest

from unienv_sim import Pose
from unienv_sim.assets import AssetIR, Joint, Link
from unienv_sim.assets.ir import TriangleMesh, VisualGeom
from unienv_sim_assets.publish.mating import Face, compare, extract


def _plate(*, slots=False, empty=False):
    trimesh = pytest.importorskip('trimesh')
    if empty:
        mesh = trimesh.creation.box(extents=(.08, .08, .004))
        mesh.apply_translation((0., 0., .002))
    else:
        # Four disjoint seating pads with tessellated through openings; build
        # the two annular faces and their walls without a polygon triangulator.
        if slots:
            theta = np.linspace(-pi/2, pi/2, 49)
            cap = np.c_[.004 + .0032*np.cos(theta), .0032*np.sin(theta)]
            inner = np.concatenate((cap, -cap))
        else:
            theta = np.linspace(0., 2*pi, 96, endpoint=False)
            inner = .0025 * np.c_[np.cos(theta), np.sin(theta)]
        outer = .012 * inner / np.linalg.norm(inner, axis=1)[:, None]
        n = len(inner)
        faces = []
        for i in range(n):
            j = (i + 1) % n
            # Bottom inner/outer then top inner/outer; pairs are consistently outward.
            for a, b, c, d in ((i, j, n+j, n+i), (2*n+i, 3*n+i, 3*n+j, 2*n+j),
                               (i, 2*n+i, 2*n+j, j), (n+i, n+j, 3*n+j, 3*n+i)):
                faces.extend(((a, b, c), (a, c, d)))
        pads = []
        for angle in np.arange(4)*pi/2:
            r = np.array([[cos(angle), -sin(angle)], [sin(angle), cos(angle)]])
            xy = np.concatenate((inner, outer, inner, outer)) + (.028 if slots else .025, 0.)
            vertices = np.c_[xy @ r.T, np.repeat((0., .004), 2*n)]
            pads.append(trimesh.Trimesh(vertices, faces, process=False))
        mesh = trimesh.util.concatenate(pads)
    return TriangleMesh(tuple(map(tuple, mesh.vertices)), tuple(map(tuple, mesh.faces)))


def _measure(position=(0., 0., .004), quat=(1., 0., 0., 0.), *, empty=False):
    # The parent hinge moves the pair in world coordinates. Bolt measurements
    # should still be the same as they are in the flange-local coordinates.
    ir = AssetIR('fixture', 'root', (
        Link('root'), Link('flange', visuals=(VisualGeom('plate', _plate()),)),
        Link('tool', visuals=(VisualGeom('plate', _plate(slots=True, empty=empty)),)),
    ), (
        Joint('hinge', 'continuous', 'root', 'flange', Pose((1., 2., 3.)), (1., 0., 0.)),
        Joint('mounted', 'fixed', 'flange', 'tool', Pose(position, quat)),
    ), keyframes={'home': {'hinge': .76}})
    arm = extract(ir, Face('flange', 'plate', ((0., 0., .004), (0., 0., 1.)), .0005, (.002,.003)))
    hand = extract(ir, Face('tool', 'plate', ((0., 0., 0.), (0., 0., -1.)), .0005, (.002,.004), 'slot'))
    return compare(arm, hand, fastener_radius=.003)


def test_radial_slots_accept_a_different_bolt_circle():
    report = _measure()
    assert report['count'] == 4
    assert report['flange_pitch_m'] == pytest.approx(.050, abs=1e-7)
    assert report['tool_pitch_m'] == pytest.approx(.056, abs=1e-7)
    assert report['clock_correction_deg'] == pytest.approx(0., abs=1e-4)
    assert report['min_fastener_clearance_m'] == pytest.approx(.0002, abs=3e-6)


def test_wrong_clock_has_four_corrections_but_no_fastener_clearance():
    report = _measure(quat=(cos(pi/8), 0., 0., sin(pi/8)))
    assert report['equivalent_clock_corrections_deg'] == pytest.approx([-135., -45., 45., 135.], abs=1e-4)
    assert abs(report['clock_correction_deg']) == pytest.approx(45., abs=1e-4)
    assert report['min_fastener_clearance_m'] < -.010


@pytest.mark.parametrize('axial', [-.00025, .00025])
def test_separate_offset_signed_gap_and_tilt(axial):
    report = _measure((.0006, .0008, .004 + axial), (cos(pi/360), sin(pi/360), 0., 0.))
    assert report['in_plane_offset_m'] == pytest.approx(.001, abs=1e-7)
    assert report['axial_gap_m'] == pytest.approx(axial, abs=1e-7)
    assert report['tilt_deg'] == pytest.approx(1., abs=1e-7)


def test_solid_placeholder_never_passes_as_a_pattern():
    with pytest.raises(ValueError, match='No internal openings'):
        _measure(empty=True)
