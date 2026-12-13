"""Geometry-only preview camera: same framing on every renderer."""
import numpy as np
import pytest

from unienv_sim.assets._kinematics import rotation
from unienv_sim_assets.layout import layout_review_camera


@pytest.mark.parametrize('floors,centre', [
    ([((0, 0), (4, 4))], (2, 2)),  # square, four-way tie
    ([((0, 0), (1.5, 9))], (.75, 4.5)),  # galley
    ([((0, 0), (2, 5)), ((0, 0), (5, 2))], (2.5, 2.5)),  # L, NE corner outside
])
def test_layout_camera_geometry(floors, centre):
    camera = layout_review_camera(floors)
    assert camera == layout_review_camera(floors[::-1])
    assert camera.resolution == (640, 480)
    assert camera.intrinsics.fx == camera.intrinsics.fy == pytest.approx(320 / np.tan(np.deg2rad(37.5)))
    assert camera.pose.position == pytest.approx((.35, .35, 1.60))
    towards = np.array([*centre, .90]) - camera.pose.position
    np.testing.assert_allclose(rotation(camera.pose.quat)[:, 2], towards / np.linalg.norm(towards))


def test_camera_rejects_occupied_corners_and_avoids_a_foreground_screen():
    floor = [((0, 0), (4, 4))]
    # A screen in front of the SW eye, not touching it.
    screen = ((.65, .65, 0), (1.25, 1.25, 2))
    camera = layout_review_camera(floor, [screen])
    assert camera.pose.position != (.35, .35, 1.60)
    cabinet = ((3, 3, 0), (4, 4, 2))
    other = layout_review_camera(floor, [screen, cabinet])
    assert other == layout_review_camera(floor, [cabinet, screen])
    assert other.pose.position == pytest.approx((2., .35, 1.60))
    with pytest.raises(ValueError, match='unobstructed'):
        layout_review_camera(floor, [((0, 0, 0), (4, 4, 2))])


@pytest.mark.parametrize('floors', [[], [((1, 0), (0, 1))], [((0, 0), (.6, 3))]])
def test_camera_refuses_invalid_footprints(floors):
    with pytest.raises(ValueError):
        layout_review_camera(floors)


def test_camera_prefers_furniture_centres_to_the_emptiest_view():
    floor = [((0, 0), (5, 5))]
    counters = [((.6, .6, 0), (.9, .9, 1)), ((.2, 1, 0), (.4, 2, 1))]
    # The floor-only rule looks out from the counters and misses them.
    assert layout_review_camera(floor, decor=counters).pose.position == pytest.approx((.35, .35, 1.6))
    camera = layout_review_camera(floor, counters)
    assert camera.pose.position == pytest.approx((4.65, 4.65, 1.6))
    assert camera == layout_review_camera(floor, counters[::-1])
    target = np.array([(.75 + .3) / 2, (.75 + 1.5) / 2, .9])
    direction = target - camera.pose.position
    np.testing.assert_allclose(rotation(camera.pose.quat)[:, 2], direction / np.linalg.norm(direction))


def test_door_is_a_foreground_occluder_but_flat_decor_is_not():
    floor = [((0, 0), (5, 5))]
    # Above eye level: it does not hide any floor, though it intrudes
    # into the top of the SW frustum well within 80 cm of the eye.
    panel = ((.55, .55, 1.62), (.58, .88, 1.90))
    assert layout_review_camera(floor, decor=[panel]) == layout_review_camera(floor)
    assert layout_review_camera(floor, doors=[panel]).pose.position == pytest.approx((4.65, .35, 1.6))
    behind = ((.05, .05, 1.2), (.25, .25, 1.8))
    assert layout_review_camera(floor, doors=[behind]) == layout_review_camera(floor)


def test_full_sofa_from_wall_midpoint_beats_cropped_sofa_and_small_props():
    from itertools import product

    floor = [((0, 0), (5, 5))]
    sofa = ((1, 3.5, 0), (4, 4.8, .9))
    mugs = [((.3, .3, .75), (.4, .4, .95)), ((4.6, .3, .75), (4.7, .4, .95))]
    camera = layout_review_camera(floor, [sofa, *mugs])
    # A corner crops the sofa; a view from across the room can frame
    # both mugs instead, but their combined footprint is much smaller.
    assert camera.pose.position == pytest.approx((2.5, .35, 1.6))
    vertices = np.array(list(product(*zip(*sofa))))
    x, y, z = ((vertices - camera.pose.position) @ rotation(camera.pose.quat)).T
    assert np.all(np.abs(x) * camera.intrinsics.fx <= z * 320)
    assert np.all(np.abs(y) * camera.intrinsics.fy <= z * 240)


def test_signed_footprint_includes_a_crop_with_no_visible_vertices():
    from unienv_sim_assets.layout import _framing_score

    # At positive depth z the frustum spans [-z, z] in both x and y.
    sides = np.array([(1, 0, -1), (-1, 0, -1), (0, 1, -1), (0, -1, -1)])
    eye = np.zeros(3)
    assert _framing_score(np.array([-1, -1, 2]), np.array([1, 1, 3]), eye, sides) == 4
    assert _framing_score(np.array([-4, -1, 2]), np.array([4, 1, 3]), eye, sides) == -16
    assert _framing_score(np.array([4, -1, 2]), np.array([5, 1, 3]), eye, sides) == 0


def test_whole_item_weight_does_not_depend_on_eye_position():
    from unienv_sim_assets.layout import _framing_score

    sides = np.array([(1, 0, -1), (-1, 0, -1), (0, 1, -1), (0, -1, -1)])
    low, high = np.array([.1, .3, 6]), np.array([.6, .7, 7])
    area = _framing_score(low, high, np.zeros(3), sides)
    # Subtracting an eye before calculating area can perturb the score
    # by a few ulps and prevent the visible-floor tie break from running.
    assert area == _framing_score(low, high, np.array([3.14, -2.1, 0]), sides)
