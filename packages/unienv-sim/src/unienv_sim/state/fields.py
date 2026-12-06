"""The state dictionary: entity name -> field -> batched array.

State is a nested dict keyed by entity name, then field, with batched arrays (first axis: the
environment) at the leaves, described by a UniEnv ``DictSpace`` (``SimWorld.state_space``).
Nesting stops at the field: joints, bodies, vertices and particles are arrays in canonical order,
with their names in the space metadata. ``"_native"`` holds backend-only state (level L2).

Levels: L0 (kinematic: poses, twists, joint positions / velocities, vertices, particles) and L1
(L0 plus actuation: joint targets, controller state) transfer between backends; L2 (``_native``)
restores only on the same backend.
"""

from __future__ import annotations

from typing import Any, Literal, Mapping

#: entity -> field -> array (N, ...)
StateDict = Mapping[str, Mapping[str, Any]]

NATIVE = "_native"

# ---- rigid bodies and articulations (L0)
ROOT_POSE = "root_pose"            # (N, 7) position + quat wxyz, world frame
ROOT_TWIST = "root_twist"          # (N, 6) linear + angular velocity, world frame
JOINT_POS = "joint_pos"            # (N, J) canonical joint order (movable joints)
JOINT_VEL = "joint_vel"            # (N, J)
BODY_POSE = "body_pose"            # (N, B, 7) optional; computed by forward kinematics if absent
BODY_TWIST = "body_twist"          # (N, B, 6) optional
# ---- actuation (L1)
JOINT_TARGET_POS = "joint_target_pos"   # (N, J)
JOINT_TARGET_VEL = "joint_target_vel"   # (N, J)
JOINT_EFFORT = "joint_effort"           # (N, J) commanded effort
CONTROLLER = "controller"               # dict: controller-internal state (e.g. IK warm start)
# ---- deformables (L0)
VERTEX_POS = "vertex_pos"          # (N, V, 3) world frame
VERTEX_VEL = "vertex_vel"          # (N, V, 3)
# ---- particles (L0)
PARTICLE_POS = "pos"               # (N, P, 3), P = the spec's max_particles
PARTICLE_VEL = "vel"               # (N, P, 3)
PARTICLE_ACTIVE = "active"         # (N, P) bool
# ---- object slots
SLOT_CHOICE = "choice"             # (N,) int: index of the active choice

Level = Literal["L0", "L1"]

#: Fields per level, for building state spaces and selecting what to transfer.
L0_FIELDS = (ROOT_POSE, ROOT_TWIST, JOINT_POS, JOINT_VEL, BODY_POSE, BODY_TWIST,
             VERTEX_POS, VERTEX_VEL, PARTICLE_POS, PARTICLE_VEL, PARTICLE_ACTIVE, SLOT_CHOICE)
L1_FIELDS = L0_FIELDS + (JOINT_TARGET_POS, JOINT_TARGET_VEL, JOINT_EFFORT, CONTROLLER)
#: Fields a backend may omit (the core can recompute or skip them).
OPTIONAL_FIELDS = (BODY_POSE, BODY_TWIST, CONTROLLER)
