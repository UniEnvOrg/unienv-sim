"""Passive dynamics for metre-scale SimReady articulations. All calculations use SI."""

import json
import re
import tomllib
from dataclasses import dataclass
from math import pi, sqrt
from pathlib import Path

import numpy as np
from unienv_sim.assets import Asset
from unienv_sim.assets.importers.primitives import rotation
from unienv_sim.assets.runtime_overrides import inertia_tensor
from unienv_sim.state.kinematics import link_pose_map, normalized_joint_axis

GRAVITY = 9.81
ZETA = 0.7
SLIDE_OMEGA = 2 * pi * 5
MIN_LEVER = 0.005
FRICTION = {"free": 0.2, "held": 1.5, "return": 0.05}
SETTLE_SECONDS = HOLD_SECONDS = STOP_SECONDS = 1.0
DRIVE_SECONDS = DRIFT_SECONDS = 0.5
MIN_TRAVEL_FRACTION = 0.2


@dataclass(frozen=True)
class Parameters:
    damping_floor: float
    friction_floor: float
    sag: float
    hold_tolerance: float
    min_travel: float
    stop_speed: float
    stop_drift: float


ANGULAR = Parameters(1e-5, 1e-4, 0.02, 0.05, 0.1, 0.01, 0.01)
LINEAR = Parameters(1e-3, 1e-3, 0.001, 0.002, 0.005, 0.001, 0.0005)

POLICY = (
    "Original anchors, axes and limits; adjacent collisions filtered. SI subtree at home: "
    "G = 9.81 m times max(COM lever, 0.005) for hinges, 9.81 m for slides. "
    "Passive force damping 1.4 sqrt(I G) or 1.4 m (2 pi 5), floors 1e-5/1e-3. "
    "Equal static/dynamic friction G times 0.2 free, 1.5 held (clock hands, knobs, dials), "
    "0.05 return (controls, scale needle, retained springs), floors 1e-4/1e-3. "
    "Return spring at home: G/0.02 rad or G/0.001 m; original passive springs retained instead where listed."
)


# Cube faces hold their position. In isolation the free rule let all 26
# cubies drift >0.05 rad at 5 ms; no single joint explained the contacts.
CUBE_HELD = {
    ("objects/simready/toys_rubikscube_a01", f"joint_cube_{i:02}_joint_00")
    for i in range(1, 27)
}


# The worm holds by friction. In OvPhysX with contacts, formula damping alone
# destabilized the knurl at both 2 and 5 ms; source damping was stable at both.
HELD_SOURCE_DAMPING = {
    ("objects/simready/handtool_wrench_adjustable_a01", "joint_knurl_01_joint_00"),
}


# Pop-up toaster lifts spring back to the raised position when not latched.
# Don't infer a return spring for unrelated lifts or levers by name.
RETURN_JOINTS = {
    ("fixtures/simready/appliance_toaster_b01", "joint_lift_01_joint_00"),
    ("fixtures/molmospaces/toaster_1", "Toaster_1_joint"),
    ("fixtures/molmospaces/toaster_2", "Toaster_2_joint"),
}


# Reviewed, not excluded (rest overlap; drift before -> after filtering):
# socket_a04 switcher_02/switch_01: 0.081 mm; MuJoCo 2 ms peak drift rose
# from 0.00255 to 0.00519 rad. No existing hold or drive failure.
# utensils_scissors_a01 halves: 1.883 mm; left drift in OvPhysX rose from
# <2e-6 to 0.457 / 1.501 rad at 2 / 5 ms. Open: assess pivot friction or
# held behavior before removing the contact that holds the halves in place.
#
# Only reviewed siblings with overlapping collision hulls at rest. Clock
# hands sit on different planes, so contact would couple independent hands.
CONTACT_EXCLUSIONS = {
    "objects/simready/decor_wallclock_taiwanese_d01": [
        (
            "hoursArrow_01_obj_00",
            "minutesArrow_01_obj_00",
            "Overlapping hand colliders destabilize OvPhysX.",
        ),
    ],
    "objects/simready/decor_wallclock_vintage_a01": [
        (
            "hourhand_01_obj_00",
            "minutehand_01_obj_00",
            "Hand self-contact drives both hands together under gravity.",
        ),
    ],
}


def author_contact_exclusions(layer, ir, package):
    """Author missing reviewed pairs in the override layer, not source USD."""
    from pxr import Sdf

    pairs = CONTACT_EXCLUSIONS.get(package, ())
    if not pairs:
        return False
    paths = {link.name: link.source.element_path for link in ir.links if link.source}
    excluded = {frozenset(pair) for pair in ir.collision_filter.exclude_pairs}
    changed = False
    for first, second, _reason in pairs:
        for name in (first, second):
            if not paths.get(name):
                raise ValueError(f"Unknown contact exclusion link: {name}")
        pair = frozenset((first, second))
        if pair in excluded:
            continue
        prim = layer.GetPrimAtPath(paths[first])
        target = Sdf.Path(paths[second])
        if not prim or not layer.GetPrimAtPath(target):
            raise ValueError(f"Missing link override for {first}, {second}")
        schemas = prim.GetInfo("apiSchemas")
        api = "PhysicsFilteredPairsAPI"
        if api not in schemas.GetAppliedItems():
            if schemas.isExplicit:
                schemas.explicitItems = [*schemas.explicitItems, api]
            else:
                schemas.prependedItems = [*schemas.prependedItems, api]
            prim.SetInfo("apiSchemas", schemas)
            changed = True
        key = "physics:filteredPairs"
        rel = prim.relationships.get(key) or Sdf.RelationshipSpec(prim, key, False)
        if target not in rel.targetPathList.GetAppliedItems():
            rel.targetPathList.Prepend(target)
            changed = True
        excluded.add(pair)
    return changed


def classify(package, joint, retained=False):
    name = f"{joint.name} {joint.child}".lower()
    if retained or (package, joint.name) in RETURN_JOINTS:
        return "return"
    if (
        (package, joint.name) in CUBE_HELD
        or (package, joint.name) in HELD_SOURCE_DAMPING
        or ("clock" in package and ("hand" in name or "arrow" in name))
        or "knob" in name
        or "dial" in name
    ):
        return "held"
    # The gastank source misspells its switches as leftswith and rigthswith.
    if ("scale" in package and "arrow" in name) or any(
        word in name
        for word in (
            "button",
            "switch",
            "swith",
            "push",
            "pump",
            "trigger",
            "nozzle",
            "key",
        )
    ):
        return "return"
    return "free"


@dataclass(frozen=True)
class Dynamics:
    kind: str
    linear: bool
    mass: float
    inertia: float
    lever: float
    gravity_effort: float
    damping: float
    friction: float
    stiffness: float
    springref: float
    retained: bool

    @property
    def parameters(self):
        return LINEAR if self.linear else ANGULAR

    def trial(self, joint):
        """Signed effort toward the longer range, and minimum required travel."""
        effort = (3 if self.kind == "held" else 2) * self.gravity_effort
        travel = self.parameters.min_travel
        if joint.limits is not None:
            lo, hi = joint.limits.lower, joint.limits.upper
            lo = -np.inf if lo is None else lo
            hi = np.inf if hi is None else hi
            if joint.default_position - lo > hi - joint.default_position:
                effort = -effort
            travel = min(travel, MIN_TRAVEL_FRACTION * (hi - lo))
        return effort, travel

    def hold_ok(self, home_delta, drift):
        tol = self.parameters.hold_tolerance
        return drift <= tol and (self.kind != "return" or home_delta <= tol)

    def drive_ok(self, joint, travel, home_delta, speed, drift):
        if self.kind == "return":
            return home_delta <= self.parameters.hold_tolerance
        return (
            travel >= self.trial(joint)[1]
            and speed < self.parameters.stop_speed
            and drift <= self.parameters.stop_drift
        )


def compute(ir, package, retained=()):
    """Project each descendant tensor onto the joint axis at the reference pose."""
    poses = link_pose_map(ir)
    frames = {name: rotation(p.quat) for name, p in poses.items()}
    children = {link.name: [] for link in ir.links}
    for joint in ir.joints:
        children[joint.parent].append(joint.child)

    def subtree(name):
        yield name
        for child in children[name]:
            yield from subtree(child)

    bodies = {link.name: link.inertial for link in ir.links}
    result = {}
    for j in ir.movable_joints:
        if j.type == "floating":
            continue
        if j.type not in {"revolute", "continuous", "prismatic"}:
            raise ValueError(f"Not a scalar joint: {j.name}")
        axis = frames[j.child] @ normalized_joint_axis(j)
        pivot = poses[j.child].position + frames[j.child] @ j.pivot
        mass = inertia = 0.0
        moment = np.zeros(3)
        for name in subtree(j.child):
            b = bodies[name]
            if b is None or not b.mass > 0:
                raise ValueError(f"Missing positive inertia for {name}")
            offset = poses[name].position + frames[name] @ b.com - pivot
            mass += b.mass
            moment += b.mass * offset
            local_axis = frames[name].T @ axis
            tensor = inertia_tensor(np.array([b.inertia]))[0]
            inertia += (
                local_axis @ tensor @ local_axis
                + b.mass * np.linalg.norm(np.cross(axis, offset)) ** 2
            )
        lever = max(MIN_LEVER, float(np.linalg.norm(np.cross(axis, moment / mass))))
        linear = j.type == "prismatic"
        p = LINEAR if linear else ANGULAR
        original = j.name in retained
        kind = classify(package, j, original)
        effort = GRAVITY * mass * (1 if linear else lever)
        damping = 2 * ZETA * (mass * SLIDE_OMEGA if linear else sqrt(inertia * effort))
        k, ref = j.stiffness, j.springref
        if kind == "return" and not original:
            k, ref = effort / p.sag, j.default_position
        result[j.name] = Dynamics(
            kind,
            linear,
            mass,
            float(inertia),
            lever,
            effort,
            j.damping
            if (package, j.name) in HELD_SOURCE_DAMPING
            else max(damping, p.damping_floor),
            max(FRICTION[kind] * effort, p.friction_floor),
            k,
            ref,
            original,
        )
    if set(retained) - result.keys():
        raise ValueError("Unknown retained passive spring")
    return result


def author(layer, ir, dynamics):
    """Edit the intake override layer, never the referenced source drives."""
    from pxr import Sdf

    for joint in ir.movable_joints:
        if joint.type == "floating":
            continue
        d = dynamics[joint.name]
        prim = layer.GetPrimAtPath(joint.source.element_path)
        tag = "unienvSimPassiveSpring" if d.retained else "unienvSimPassiveDamping"
        if not prim or not prim.customData.get(tag):
            raise ValueError(f"Expected {tag} on {joint.name}")
        # Keep the breakaway effort unchanged. Only held joints ask soft
        # friction solvers to resist creep, including when reclassifying.
        marker = "unienvSimFrictionHold"
        if d.kind == "held":
            prim.customData[marker] = True
        elif marker in prim.customData:
            del prim.customData[marker]
        axis = "linear" if d.linear else "angular"
        # USD angular drive coefficients are per degree; mjc attributes use radians.
        values = {
            f"drive:{axis}:physics:damping": d.damping
            if d.linear
            else d.damping * pi / 180,
            f"physxJointAxis:{axis}:staticFrictionEffort": d.friction,
            f"physxJointAxis:{axis}:dynamicFrictionEffort": d.friction,
        }
        if d.kind == "return" and not d.retained:
            values.update({"mjc:stiffness": d.stiffness, "mjc:springref": d.springref})
        for attr, value in values.items():
            spec = prim.attributes.get(attr) or Sdf.AttributeSpec(
                prim,
                attr,
                Sdf.ValueTypeNames.Float,
                declaresCustom=attr.startswith("mjc:"),
            )
            spec.default = float(value)


def revise(directory: Path, tree: Path):
    """Apply the rule to an existing staged package. Restage to regenerate the lock."""
    from pxr import Sdf

    path = directory / "package.toml"
    text = path.read_text()
    package = tomllib.loads(text)
    before = json.loads((tree / "package.json").read_text())
    for key in ("id", "version", "attribution"):
        if before[key] != package[key]:
            raise ValueError(f"Stale stage: {key}")
    for name in ("asset.usda", "collision.usda"):
        if (directory / name).read_bytes() != (tree / name).read_bytes():
            raise ValueError(f"Stale stage: {name}")
    physics = package["attribution"]["physics"]
    retained = physics.get("retained_passive_springs", ())
    ir = Asset.load(tree).ir
    dynamics = compute(ir, package["id"], retained)
    policy = POLICY
    if any((package["id"], name) in CUBE_HELD for name in dynamics):
        policy += " All 26 cubie joints use held friction."
    for name, d in dynamics.items():
        if (package["id"], name) in HELD_SOURCE_DAMPING:
            policy += (
                f" {name}: held worm; retain source damping {d.damping:.6g} N m s/rad"
                " for OvPhysX contact stability at 2 and 5 ms."
            )
    layer = Sdf.Layer.OpenAsAnonymous(str(directory / "asset.usda"))
    added = author_contact_exclusions(layer, ir, package["id"])
    if any(d.kind == "held" for d in dynamics.values()):
        policy += (
            " Held joints request dry friction hold without raising breakaway effort."
        )
    if not dynamics or (not added and physics["joint_policy"] == policy):
        raise ValueError("No policy update")
    author(layer, ir, dynamics)
    version = package["version"]
    prefix, patch = version.rsplit(".", 1)
    text = text.replace(
        f'version = "{version}"', f'version = "{prefix}.{int(patch) + 1}"', 1
    )
    text = re.sub(
        r"^joint_policy = .*$", f'joint_policy = "{policy}"', text, flags=re.MULTILINE
    )
    updated = tomllib.loads(text)
    if (
        updated["attribution"]["physics"]["joint_policy"] != policy
        or updated["version"] == version
    ):
        raise ValueError("Could not update metadata")
    (directory / "asset.usda").write_text(layer.ExportToString())
    path.write_text(text)
    return dynamics
