"""Conservative build-time capacity planning for PhysX USD deformable clones."""
import logging
import resource
from typing import NamedTuple

from unienv_sim.errors import UnsupportedError
from unienv_sim.world.build_report import DEFORMABLE_RULES

log = logging.getLogger(__name__)
PAIR_CAPACITY = "gpu_found_lost_pairs_capacity"


class CloneCapacity(NamedTuple):
    pairs: int
    fds: int


def plan(clones, rigid_shapes, deformables, asset_prototypes):
    """Estimate setup work before clone filters cull broadphase reports.

    Reserve one pair per ordered clone pair per deformable, plus slack for
    local shapes. This empirical estimate is not a bound on solver contacts.
    """
    pairs = clones * deformables * (clones + 16 * (rigid_shapes + deformables))
    # Leave descriptors for the process and budget per clone for USD assets.
    fds = 512 + clones * (8 + 2 * asset_prototypes)
    return CloneCapacity(1 << (pairs - 1).bit_length(), 1 << (fds - 1).bit_length())


def ensure_fds(required):
    """Keep the process-wide soft limit at least this high before cloning."""
    key = resource.RLIMIT_NOFILE
    soft, hard = resource.getrlimit(key)
    inf = resource.RLIM_INFINITY

    def refuse(reason):
        message = (f"isaaclab: batched deformable USD build needs RLIMIT_NOFILE >= {required} "
                   f"(soft={soft}, hard={hard}): {reason}. Raise the open-file limit "
                   "for the shell or service running Kit (e.g. ulimit -Hn / LimitNOFILE).")
        item = DEFORMABLE_RULES.decide("deformable.clone_files.unsupported", "physics/isaaclab",
                                      consumer="isaaclab:physics", role="physics", detail=message)
        return UnsupportedError(message, items=(item,))

    effective = soft
    if soft != inf and soft < required:
        if hard != inf and hard < required:
            raise refuse("the process hard limit is too low")
        try:
            resource.setrlimit(key, (required, hard))
        except (OSError, ValueError) as exc:
            raise refuse("could not raise the process soft limit") from exc
        effective = required
        log.info("Raised Kit RLIMIT_NOFILE soft limit from %d to %d (hard=%s)", soft, effective,
                 "unlimited" if hard == inf else hard)
    return {"required": required, "soft_before": None if soft == inf else soft,
            "soft": None if effective == inf else effective, "hard": None if hard == inf else hard}
