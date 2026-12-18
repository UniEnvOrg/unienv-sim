"""The state dictionary: entity name -> field -> batched array.

State is a nested dict keyed by entity name, then field, with batched arrays (first axis: the
environment) at the leaves, described by a UniEnv ``DictSpace`` (``SimWorld.state_space``).
Nesting stops at the field: joints, bodies, vertices and particles are arrays in canonical order,
with their names in the space metadata. ``"_native"`` holds backend-only state (level L2).

Levels: L0 (kinematic: poses, twists, joint positions / velocities, coupling flags, vertices, particles) and L1
(L0 plus actuation: joint targets, controller state) transfer between backends; L2 (``_native``)
restores only on the same backend.
"""

from __future__ import annotations

from types import MappingProxyType
from typing import Any, Literal, Mapping

#: entity -> field -> array (N, ...)
StateDict = Mapping[str, Mapping[str, Any]]

NATIVE = "_native"

# ---- rigid bodies and articulations (L0)
ROOT_POSE = "root_pose"            # (N, 7) position + quat wxyz, world frame
ROOT_TWIST = "root_twist"          # (N, 6) linear + angular velocity, world frame
JOINT_POS = "joint_pos"            # (N, nq) generalized positions, canonical joint order
JOINT_VEL = "joint_vel"            # (N, nv) generalized velocities
COUPLING_ACTIVE = "coupling_active"  # (N, C) bool, authored JointCoupling order
# Joint widths follow MuJoCo: revolute / continuous / prismatic 1 (q) / 1 (v); spherical 4 (quat wxyz) / 3
# (angular velocity in the child frame); floating (inside an articulation) 7 / 6; planar (x, y, theta)
# 3 / 3 in the joint reference frame. The space metadata carries
# "joint_names" and "joint_slices" (name -> [q_start, q_len, v_start, v_len]). A floating base is
# root_pose / root_twist, not a joint.
BODY_POSE = "body_pose"            # (N, B, 7) optional; computed by forward kinematics if absent
BODY_TWIST = "body_twist"          # (N, B, 6) optional
# ---- actuation (L1)
# Targets are per actuator, (N, A), with "actuator_names" (and each actuator's joint) in the metadata.
ACTUATOR_TARGET_POS = "actuator_target_pos"   # (N, A)
ACTUATOR_TARGET_VEL = "actuator_target_vel"   # (N, A)
ACTUATOR_EFFORT = "actuator_effort"           # (N, A) commanded effort
ACTUATOR_TARGET_FIELDS = MappingProxyType({"position": ACTUATOR_TARGET_POS, "velocity": ACTUATOR_TARGET_VEL,
                                           "effort": ACTUATOR_EFFORT})
CONTROLLER = "controller"          # node name -> (N, J) IK warm-start coordinates in canonical order
# ---- deformables (L0)
VERTEX_POS = "vertex_pos"          # (N, V, 3) world frame
VERTEX_VEL = "vertex_vel"          # (N, V, 3)
# ---- particles (L0)
PARTICLE_POS = "pos"               # (N, P, 3), P = the spec's max_particles
PARTICLE_VEL = "vel"               # (N, P, 3)
PARTICLE_ACTIVE = "active"         # (N, P) bool
# ---- object slots
# If all choices share one layout (same links / joints, e.g. rigid objects), the slot is one entity holding
# the active choice's fields plus "choice". Otherwise each choice is its own entity "<slot>.<choice>" with
# an "active" (N,) bool field, and the slot entity holds only "choice" and the active choice's root_pose /
# root_twist.
SLOT_CHOICE = "choice"             # (N,) int: index of the active choice
ACTIVE = "active"                  # (N,) bool: for per-choice slot entities

Level = Literal["L0", "L1"]

#: Fields per level, for building state spaces and selecting what to transfer.
L0_FIELDS = (ROOT_POSE, ROOT_TWIST, JOINT_POS, JOINT_VEL, COUPLING_ACTIVE, BODY_POSE, BODY_TWIST,
             VERTEX_POS, VERTEX_VEL, PARTICLE_POS, PARTICLE_VEL, PARTICLE_ACTIVE, SLOT_CHOICE, ACTIVE)
L1_FIELDS = L0_FIELDS + (ACTUATOR_TARGET_POS, ACTUATOR_TARGET_VEL, ACTUATOR_EFFORT, CONTROLLER)
#: Fields a backend may omit (the core can recompute or skip them).
OPTIONAL_FIELDS = (BODY_POSE, BODY_TWIST, CONTROLLER)
