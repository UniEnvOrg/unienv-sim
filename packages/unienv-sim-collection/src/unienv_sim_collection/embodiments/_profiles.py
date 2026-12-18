"""Control profiles by asset part ID; physical parameters belong to the assets."""
from dataclasses import dataclass, field
from math import isfinite
from typing import Any, Mapping

from packaging.version import Version

from unienv_sim.assets.overrides import ActuatorOverride
from unienv_sim.scene.spec import Pose, Vec3


@dataclass(frozen=True)
class GripperProfile:
    """Map a scalar action to physical position targets: q = scale * u + offset.

    Approach and opening are unit vectors in the controlled TCP frame.
    """

    joints: tuple[str, ...]
    scale: tuple[float, ...]
    offset: tuple[float, ...]
    width: float
    depth: float
    finger_width: float
    finger_thickness: float
    approach_axis: Vec3
    open_axis: Vec3
    pads: tuple[str, ...]
    open: float = -1.
    close: float = 1.

    def __post_init__(self):
        if not self.joints or len(set(self.joints)) != len(self.joints) or not (
                len(self.joints) == len(self.scale) == len(self.offset)):
            raise ValueError("Gripper joints must be distinct and each needs a scale and offset")
        if not all(map(isfinite, (*self.scale, *self.offset, self.open, self.close))) or self.open >= self.close:
            raise ValueError("Gripper command map must be finite with open < close")


@dataclass(frozen=True)
class HandProfile:
    joints: tuple[str, ...]
    pads: Mapping[str, str]
    synergies: Mapping[str, Any] = field(default_factory=dict)
    # Digit name -> link moved by its last joint (not a welded tip or sensor).
    digits: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class ArmControl:
    joints: tuple[str, ...]
    reference_speed: float | None = None
    flange: str | None = None
    flange_excludes: tuple[str, ...] = ()
    a50_adapter: str | None = None
    flange_frame: str | None = None
    flange_excludes_below: str | None = None

    def excludes_for(self, version: str | None) -> tuple[str, ...]:
        """Flange neighbours to exclude for a loaded arm; keep legacy filters if unversioned."""
        if version and self.flange_excludes_below and Version(version) >= Version(self.flange_excludes_below):
            return ()
        return self.flange_excludes


@dataclass(frozen=True)
class EefControl:
    gripper: GripperProfile | None = None
    hand: HandProfile | None = None


_FR3_CONTROL = ArmControl(tuple(f"fr3_joint{i}" for i in range(1, 8)), reference_speed=.4, flange="iso9409_a50")
R1D_ID = "unitree_r1_a7_d"
_R1D_ARMS = tuple(
    ArmControl(tuple(f"{side}_{j}_joint" for j in ("shoulder_pitch", "shoulder_roll", "shoulder_yaw", "elbow",
                                                 "wrist_roll", "wrist_pitch", "wrist_yaw")),
               reference_speed=.4, flange="a50_assumed", flange_frame=f"flange_{side}")
    for side in ("left", "right")
)


@dataclass(frozen=True)
class BodyGroup:
    """A non-IK joint group. A coupled group shares one absolute position target."""
    joints: tuple[str, ...]
    coupled: bool = False


BODY_GROUPS: Mapping[str, Mapping[str, BodyGroup]] = {
    R1D_ID: {
        "torso": BodyGroup(("waist_yaw_joint",)),
        "head": BodyGroup(("head_pitch_joint", "head_yaw_joint")),
        "lift": BodyGroup(("lift_stage1_joint", "lift_stage2_joint"), coupled=True),
    },
}
# R1-A-D SDK motor slots, not indices into the asset's joint array. Slot 12
# denotes total lift; each stage receives half that extension.
R1D_SLOTS = {
    0: "Left_Wheel_joint", 1: "Right_Wheel_joint", 12: "LIFTING_COLUMN", 13: "waist_yaw_joint",
    **dict(enumerate(_R1D_ARMS[0].joints, 15)), **dict(enumerate(_R1D_ARMS[1].joints, 22)),
    29: "head_pitch_joint", 30: "head_yaw_joint",
}

ARMS: Mapping[str, ArmControl | tuple[ArmControl, ...]] = {
    R1D_ID: _R1D_ARMS,
    "fr3": _FR3_CONTROL,
    # Panda's published arm controller uses this reference speed. The packaged
    # asset supplies joint limits, force limits and the home keyframe.
    "panda": ArmControl(tuple(f"joint{i}" for i in range(1, 8)), reference_speed=.4, flange="iso9409_a50"),
    # Like FR3 and Panda, .4 rad/s is a control reference speed, not a vendor rating.
    "universal_robots_ur5e": ArmControl(("shoulder_pan_joint", "shoulder_lift_joint", "elbow_joint",
                                        "wrist_1_joint", "wrist_2_joint", "wrist_3_joint"),
                                       reference_speed=.4, flange="iso9409_a50",
                                       # Capsule reaches the seat; visual ends 46.85 mm short.
                                       flange_excludes=("wrist_2_link",), flange_excludes_below="0.3.0"),
    "ufactory_xarm7": ArmControl(tuple(f"joint{i}" for i in range(1, 8)), reference_speed=.4, flange="iso9409_a50"),
    "kinova_gen3_7dof": ArmControl(tuple(f"joint_{i}" for i in range(1, 8)), reference_speed=.4,
                                    flange="kinova_gen3",
                                    a50_adapter="robots/parts/mounts/kinova_gen3_a50_adapter@^0.1"),
    "kuka_iiwa_14": ArmControl(tuple(f"joint{i}" for i in range(1, 8)), reference_speed=.4, flange="iso9409_a50"),
    # The short IDs are still used by immutable published recipes created before the rename.
    **{f"{prefix}_{side}": ArmControl(tuple(f"Joint{i}_{side[0].upper()}" for i in range(1, 8)), reference_speed=.2)
       for prefix in ("marvin_ccs_696", "marvin") for side in ("left", "right")},
}


def arm_profiles(identity: str) -> tuple[ArmControl, ...]:
    profiles = ARMS.get(identity, ())
    return (profiles,) if isinstance(profiles, ArmControl) else profiles


@dataclass(frozen=True)
class EefSeat:
    """An EEF mount in A50 flange coordinates, with unprefixed EEF links to exclude."""

    pose: Pose
    exclude: tuple[str, ...] = ()
    # Recipe actuator overrides keyed by unprefixed EEF joint.
    overrides: Mapping[str, ActuatorOverride] = field(default_factory=dict)


# fr3__dex3_right adds position drives to the hand.
_DEX3_DRIVES = {
    joint: ActuatorOverride(kind="position", kp=kp, kd=kd)
    for joint, kp, kd in (("thumb_0", 4., .1), ("thumb_1", 4., .08), ("thumb_2", 3., .05),
                          ("index_0", 5., .08), ("index_1", 3., .05), ("middle_0", 5., .08), ("middle_1", 3., .05))
}
# Cancel the R1's conventional flange rotation: housing axes match wrist
# axes at the OEM Dex1 attachment point. Not a vendor-specified Dex3 seat.
ARM_EEF_SEATS = {
    (R1D_ID, f"dex3_{side}"): EefSeat(Pose(quat=(0., 2**-.5, 0., 2**-.5)), ("housing",), _DEX3_DRIVES)
    for side in ("left", "right")
}
# fr3__sharpa_wave_right pins standalone damping: recomputing it from
# mounted inertia makes MuJoCo's realization disagree with the graft.
_SHARPA_DRIVES = {
    f"right_{joint}": ActuatorOverride(kd=kd) for joint, kd in {
        "thumb_CMC_FE": .332037, "thumb_CMC_AA": .467244, "thumb_MCP_FE": .143264,
        "thumb_MCP_AA": .168986, "thumb_IP": .034860,
        **{f"{finger}_{joint}": kd for finger in ("index", "middle", "ring")
           for joint, kd in (("MCP_FE", .148877), ("MCP_AA", .175751), ("PIP", .035325), ("DIP", .008577))},
        "pinky_CMC": .028932, "pinky_MCP_FE": .148829, "pinky_MCP_AA": .175551,
        "pinky_PIP": .035324, "pinky_DIP": .008577,
    }.items()
}
_SHADOW_SEAT = EefSeat(Pose((0, 0, .019523), (.707106781187, 0, 0, .707106781187)))
_SHARPA_POSE = Pose((0, 0, .00487))
_AERO_SEAT = EefSeat(Pose((-.031202974439, 0, -.000528989103), (.999964080881, 0, -.008475667939, 0)))
_WUJI_SEAT = EefSeat(Pose(quat=(0, .9238795325112867, .3826834323650898, 0)), ("mount",))
EEF_SEATS: Mapping[str, EefSeat] = {
    # fr3__robotiq_2f85
    "robotiq_2f85": EefSeat(Pose((0, 0, .007), (.38268343236508984, 0, 0, .9238795325112867)),
                            ("base_mount", "base")),
    "franka_hand": EefSeat(Pose(), ("hand",)),  # fr3__franka_hand
    "dex3_right": EefSeat(Pose(quat=(.5, -.5, -.5, -.5)), ("housing",), _DEX3_DRIVES),  # fr3__dex3_right
    # fr3__leap_v2_adv_right
    "leap_v2_adv_right": EefSeat(Pose((0, 0, -.00197),
                                     (-.672272266273, .219203102168, .219203102168, -.672272266273))),
    "shadow_dexee_pd": EefSeat(Pose()),  # fr3__shadow_dexee
    "shadow_hand_left": _SHADOW_SEAT,  # fr3__shadow_hand_left
    "shadow_hand_right": _SHADOW_SEAT,  # fr3__shadow_hand_right
    "sharpa_wave_left": EefSeat(_SHARPA_POSE),  # fr3__sharpa_wave_left
    "sharpa_wave_right": EefSeat(_SHARPA_POSE, overrides=_SHARPA_DRIVES),  # fr3__sharpa_wave_right
    "tetheria_aero_hand_open_left": _AERO_SEAT,  # fr3__tetheria_aero_hand_open_left
    "tetheria_aero_hand_open_right": _AERO_SEAT,  # fr3__tetheria_aero_hand_open_right
    "wuji2_cover_left": _WUJI_SEAT,  # fr3__wuji2_cover_left
    "wuji2_cover_right": _WUJI_SEAT,  # fr3__wuji2_cover_right
    "wuji2_glove_left": _WUJI_SEAT,  # fr3__wuji2_glove_left
    "wuji2_glove_right": _WUJI_SEAT,  # fr3__wuji2_glove_right
    "wuji2_left": _WUJI_SEAT,  # fr3__wuji2_left
    "wuji2_right": _WUJI_SEAT,  # fr3__wuji2_right
}

A50_ADAPTERS: Mapping[str, str] = {
    "allegro_right": "allegro_fr3_adapter",
    "aloha_gripper": "aloha_fr3_adapter",
    "leap_v1_right": "leap_v1_fr3_adapter",
    "umi_gripper": "umi_gripper_fr3_adapter",
}

# Worst own-arm visual hull penetration (mm) at home and over the sampled
# R1-A7-D reach sweep. Includes identity fallbacks without an FR3 seat.
_DEXEE_OVERLAP = "3.46 mm wrist yaw / hand base; best clocking still overlaps by 1.57 mm"
R1D_SEAT_OVERLAPS = {
    "franka_hand": "12.44 mm wrist yaw / hand",
    "shadow_dexee": _DEXEE_OVERLAP,
    "shadow_dexee_pd": _DEXEE_OVERLAP,
}
R1D_SUPPORTED_EEFS = tuple(sorted(
    (set(EEF_SEATS) | {eef for arm, eef in ARM_EEF_SEATS if arm == R1D_ID}) - R1D_SEAT_OVERLAPS.keys()
))

_ALLEGRO_FINGERS = ("ff", "mf", "rf", "th")
_ALLEGRO_PADS = tuple(f"{finger}_{segment}" for finger in _ALLEGRO_FINGERS for segment in ("proximal", "medial", "distal"))
_DEX3_JOINTS = ("thumb_0", "thumb_1", "thumb_2", "index_0", "index_1", "middle_0", "middle_1")
_DEX3_PADS = ("thumb_distal", "index_distal", "middle_distal")

_DEX3 = EefControl(hand=HandProfile(
    joints=_DEX3_JOINTS, pads={name: name for name in _DEX3_PADS},
    digits={name: f"{name}_distal" for name in ("thumb", "index", "middle")},
))
_SHARPA_FINGERS = ("index", "middle", "ring", "pinky")
_SHARPA_DIGITS = ("MCP_FE", "MCP_AA", "PIP", "DIP")
_SHARPA_JOINTS = (tuple(f"thumb_{j}" for j in ("CMC_FE", "CMC_AA", "MCP_FE", "MCP_AA", "IP"))
                  + tuple(f"{f}_{j}" for f in _SHARPA_FINGERS[:3] for j in _SHARPA_DIGITS)
                  + ("pinky_CMC",) + tuple(f"pinky_{j}" for j in _SHARPA_DIGITS))
_SHARPA_PADS = tuple(f"{f}_{p}" for f in _SHARPA_FINGERS for p in ("PP", "MP", "DP")) + ("thumb_PP", "thumb_DP")
_SHADOW_FINGERS = ("ff", "mf", "rf", "lf")
_SHADOW = EefControl(hand=HandProfile(
    joints=(tuple(f"{f}_{j}" for f in _SHADOW_FINGERS[:3] for j in ("j4", "j3", "j2"))
            + ("lf_j5", "lf_j4", "lf_j3", "lf_j2") + tuple(f"th_j{j}" for j in (5, 4, 3, 2, 1))),
    pads={f"{f}_distal": f"{f}_distal" for f in (*_SHADOW_FINGERS, "th")},
    digits={"thumb": "th_distal", "index": "ff_distal", "middle": "mf_distal", "ring": "rf_distal", "pinky": "lf_distal"},
))

_WUJI2_FINGERS = ("thumb", "index", "middle", "ring", "pinky")
_WUJI2 = EefControl(hand=HandProfile(
    joints=("thumb_cmc_flex", "thumb_cmc_abd", "thumb_mcp", "thumb_ip") + tuple(
        f"{finger}_{axis}" for finger in _WUJI2_FINGERS[1:] for axis in ("mcp_flex", "mcp_abd", "pip", "dip")),
    pads={f"{finger}_{part}": f"{finger}_{part}" for finger in _WUJI2_FINGERS for part in ("distal", "tip_sensor_frame")},
    digits={finger: f"{finger}_distal" for finger in _WUJI2_FINGERS},
))

_INDEX_TO_PINKY = ("index", "middle", "ring", "pinky")
_AERO = EefControl(hand=HandProfile(
    joints=tuple(f"{finger}_{joint}" for finger in _INDEX_TO_PINKY for joint in ("mcp_flex", "pip"))
    + ("thumb_cmc_abd", "thumb_cmc_flex", "thumb_mcp"),
    pads={finger: f"{finger}_distal" for finger in (*_INDEX_TO_PINKY, "thumb")},
    digits={finger: f"{finger}_distal" for finger in ("thumb", *_INDEX_TO_PINKY)},
))
_DEXEE_DIGITS = {name: f"F{f}/finger_distal" for f, name in enumerate(("opposing", "left", "right"))}
_DEXEE = EefControl(hand=HandProfile(
    joints=tuple(f"F{f}/J{j}" for f in range(3) for j in range(4)),
    pads=dict(_DEXEE_DIGITS), digits=_DEXEE_DIGITS,
))

# Despite their names, the tip links are moved by the IP/DIP joints.
_LEAP_V2_DIGITS = {
    "thumb": "thumb_tip_hard", "index": "dip_tip_soft_upward_cut", "middle": "dip_tip_soft_upward_cut_2",
    "ring": "dip_tip_soft_upward_cut_3", "pinky": "dip_tip_soft_upward_cut_4",
}

EEFS: Mapping[str, EefControl] = {
    "tetheria_aero_hand_open_right": _AERO,
    "tetheria_aero_hand_open_left": _AERO,
    "shadow_dexee": _DEXEE,
    "shadow_dexee_pd": _DEXEE,
    "leap_v2_adv_right": EefControl(hand=HandProfile(
        joints=tuple(f"{finger}_{joint}" for finger in _INDEX_TO_PINKY for joint in ("mcpf", "mcps", "pip"))
        + ("thumb_mcpf", "thumb_mcps", "thumb_ip", "palm_thumb", "palm_4_finger"),
        pads={finger: _LEAP_V2_DIGITS[finger] for finger in (*_INDEX_TO_PINKY, "thumb")},
        digits=_LEAP_V2_DIGITS,
    )),
    # Wuji2 family selects by side: same frame names, mirrored palms (right wrist-relative TCP is left rotated 180° about z).
    "wuji2_right": _WUJI2,
    "wuji2_left": _WUJI2,
    "wuji2_cover_left": _WUJI2,
    "wuji2_cover_right": _WUJI2,
    "wuji2_glove_left": _WUJI2,
    "wuji2_glove_right": _WUJI2,
    "aloha_gripper": EefControl(gripper=GripperProfile(
        joints=("left_finger_joint", "right_finger_joint"), scale=(-.0175, -.0175), offset=(.0195, .0195),
        width=.074, depth=.04, finger_width=.0092, finger_thickness=.0012,
        approach_axis=(0., 0., 1.), open_axis=(0., 1., 0.), pads=("left_finger", "right_finger"))),
    "umi_gripper": EefControl(gripper=GripperProfile(
        joints=("left_finger_joint", "right_finger_joint"), scale=(.021, .021), offset=(.021, .021),
        # Legacy opening/depth, with conservative extents from the fingertip meshes.
        width=.083, depth=.05, finger_width=.026, finger_thickness=.04,
        approach_axis=(0., 0., 1.), open_axis=(0., 1., 0.), pads=("left_finger_holder", "right_finger_holder"))),
    "robotiq_2f85": EefControl(gripper=GripperProfile(
        # The single position command drives the equality coordinate. The
        # right joint follows the closed mechanism, not a second servo.
        joints=("left_driver_joint",), scale=(.4,), offset=(.4,),
        width=.085, depth=.035, finger_width=.022, finger_thickness=.004,
        approach_axis=(0., 0., 1.), open_axis=(0., 1., 0.), pads=("left_pad", "right_pad"))),
    "allegro_right": EefControl(hand=HandProfile(
        joints=tuple(f"{finger}j{i}" for finger in _ALLEGRO_FINGERS for i in range(4)),
        pads={name: name for name in _ALLEGRO_PADS},
        digits={"thumb": "th_distal", "index": "ff_distal", "middle": "mf_distal", "ring": "rf_distal"},
    )),
    "leap_v1_right": EefControl(hand=HandProfile(
        joints=tuple(f"{finger}_{joint}" for finger in ("if", "mf", "rf") for joint in ("mcp", "rot", "pip", "dip"))
        + ("th_cmc", "th_axl", "th_mcp", "th_ipl"),
        pads={f"{finger}_ds": f"{finger}_ds" for finger in ("if", "mf", "rf", "th")},
        digits={"thumb": "th_ds", "index": "if_ds", "middle": "mf_ds", "ring": "rf_ds"},
    )),
    "dex3_right": _DEX3,
    "dex3_left": _DEX3,
    "shadow_hand_left": _SHADOW,
    "shadow_hand_right": _SHADOW,
    **{part: EefControl(hand=HandProfile(
        joints=tuple(f"{side}_{j}" for j in _SHARPA_JOINTS),
        pads={name: f"{side}_{name}" for name in _SHARPA_PADS},
        digits={finger: f"{side}_{finger}_DP" for finger in ("thumb", *_SHARPA_FINGERS)},
    )) for part, side in (("sharpa_wave_left", "left"), ("sharpa_wave_right", "right"))},
    "franka_hand": EefControl(gripper=GripperProfile(
        joints=("finger_joint1", "finger_joint2"), scale=(-.02, -.02), offset=(.02, .02),
        width=.08, depth=.02, finger_width=.022, finger_thickness=.01,
        approach_axis=(0., 0., 1.), open_axis=(0., 1., 0.), pads=("left_finger", "right_finger"))),
}
