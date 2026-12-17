"""Tianji wrist adapters, in the Link7 (not wrist diagnostic site) frame."""
from math import sqrt

from unienv_sim import Pose

# Both sides of a handed family are explicit: a missing left package must not
# silently mount a right hand. Ranges are per part's compatible 0.x minor.
PARTS = {
    "franka_hand": ("franka_hand@^0.2.1", "franka_hand@^0.2.1"),
    "sharpa_wave": ("sharpa_wave_left@^0.1.2", "sharpa_wave_right@^0.1.1"),
    "dex3": ("dex3_left@^0.1.2", "dex3_right@^0.1.1"),
    "wuji2": ("wuji2_left@^0.2.1", "wuji2_right@^0.2.1"),
    "shadow_hand": ("shadow_hand_left@^0.1.2", "shadow_hand_right@^0.1.2"),
}

# 0.2.0 dexterous hands are clocked palm-down at zero arm angles. Rotate
# the full mount about the flange, including Sharpa's off-axis origin.
# Preserve the Franka gripper's existing bolt-aligned clocking.
_MOUNTS = {
    "franka_hand": (
        ((0., -.1035, 0.), (.271751, .271751, .652803, -.652803)),
        ((0., -.1035, 0.), (.269445, .269445, -.653758, .653758)),
    ),
    "sharpa_wave": (
        (
            (0.0034650000045093796, -0.0998669, -0.000925001735809182),
            (1.3835968187825287e-07, 1.3835968187825287e-07, -0.707106781186534, 0.707106781186534),
        ),
        (
            (-0.0034650000045093796, -0.0998669, -0.000925001735809182),
            (0.707106781186534, 0.707106781186534, -1.3835968187825287e-07, 1.3835968187825287e-07),
        ),
    ),
    "dex3": (
        ((0.0, -0.095, 0.0), (0.707106781186534, -1.3835968187825287e-07, 1.3835968187825287e-07, -0.707106781186534)),
        ((0.0, -0.095, 0.0), (0.707106781186534, 1.3835968187825287e-07, -1.3835968187825287e-07, -0.707106781186534)),
    ),
    # Direct flange, palms down with all arm joints at zero. Relative to
    # 0.1.1, rotate about Link7 +Y by −90° left / +90° right.
    "wuji2": (
        ((0., -.095, 0.), (0.4999999021649212, -0.4999999021649212, -0.5000000978350597, -0.5000000978350597)),
        ((0., -.095, 0.), (0.5000000978350597, -0.5000000978350597, -0.4999999021649212, -0.4999999021649212)),
    ),
    "shadow_hand": (
        ((0.0, -0.114523, 0.0), (0.5000000978350598, 0.5000000978350598, 0.4999999021649212, -0.4999999021649212)),
        ((0.0, -0.114523, 0.0), (0.5000000978350598, 0.5000000978350598, -0.4999999021649212, 0.4999999021649212)),
    ),
}


def _pose(p, q):
    norm = sqrt(sum(x*x for x in q))
    return Pose(p, tuple(x/norm for x in q))


def wrist_pose(family, side):
    return _pose(*_MOUNTS[family][side == "right"]) if family in _MOUNTS else Pose()


def control_frame(hand, family, side):
    """Palm conventions used by the Cartesian controllers."""
    tcp = hand.interface.frames["tcp"]
    if family == "franka_hand":
        return tcp.link, _pose((0., 0., .1123), (.00176501, 0., 0., .999998))
    if family == "sharpa_wave":
        return hand.interface.frames["mount"].link, Pose((.003465, -.000925 if side == "left" else .000925, .09365))
    return tcp.link, tcp.origin


def drive_overrides(hand, family, side):
    """UCMA sweep gains; force and position limits remain from the source part."""
    if family == "franka_hand":
        return {a.joint: dict(kind="position", kp=3000., kd=35.) for a in hand.ir.actuators}
    if family == "sharpa_wave":
        # Legacy gains per actuator type; the sweep uses 3× stiffness and
        # sqrt(3)× damping. Do not scale the upstream actuator force limits.
        gains = {"CMC_FE": 6.95, "CMC_AA": 13.2, "MCP_FE": 4.76, "MCP_AA": 6.62,
                 "IP": .9, "PIP": .9, "DIP": .9, "CMC": 1.38}
        result = {}
        for actuator in hand.ir.actuators:
            joint = actuator.joint
            kp = gains[joint.removeprefix(side + "_").split("_", 1)[1]]
            result[joint] = dict(kind="position", kp=3 * kp, kd=sqrt(3) * (.05 if kp < 2 else .2))
        return result
    if family == "dex3":
        gains = {"thumb_0": (4., .1), "thumb_1": (4., .08), "thumb_2": (3., .05),
                 "index_0": (5., .08), "index_1": (3., .05), "middle_0": (5., .08), "middle_1": (3., .05)}
        return {joint: dict(kind="position", kp=kp, kd=kd) for joint, (kp, kd) in gains.items()}
    return {}
