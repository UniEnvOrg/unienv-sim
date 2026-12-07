from typing import TYPE_CHECKING as _TYPE_CHECKING

from .._lazy import resolve as _resolve
from .fields import *  # noqa: F401,F403  (field name constants)
from .fields import L0_FIELDS, L1_FIELDS, NATIVE, OPTIONAL_FIELDS, Level, StateDict
from .layout import joint_slices

if _TYPE_CHECKING:
    from .compat import (
        CompatibilityReport,
        Mismatch,
        body_poses_from_joints,
        check_compatible,
        select,
    )
    from .spaces import deformable_state_space, entity_state_space

_exports = {
    **{name: f".compat:{name}" for name in ("Mismatch", "CompatibilityReport", "check_compatible", "select", "body_poses_from_joints")},
    **{name: f".spaces:{name}" for name in ("deformable_state_space", "entity_state_space")},
}
__all__ = (*[name for name in globals() if not name.startswith("_")], *_exports)


def __getattr__(name):
    return _resolve(globals(), _exports, name)


def __dir__():
    return sorted(set(globals()) | _exports.keys())
