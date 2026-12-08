"""Conservative build-time capacity planning for PhysX USD deformable clones."""
import logging
import resource
from typing import NamedTuple

from unienv_sim.errors import UnsupportedError
from unienv_sim.world.build_report import DEFORMABLE_RULES

log = logging.getLogger(__name__)
PAIR_CAPACITY = "gpu_found_lost_pairs_capacity"
PAIR_OPTION = f"physics.backends.isaaclab.physx.{PAIR_CAPACITY}"
AUTO_PAIR_LIMIT = 2**26  # Measured allocation cost is about 32 bytes per entry.
VERIFIED_CLOTH_LIMIT = 4095  # 4,096th surface rejected on Isaac Sim 6.2.


class CloneCapacity(NamedTuple):
    pairs: int
    minimum_pairs: int
    fds: int


def refuse_capacity(detail):
    message = f"isaaclab: {detail}"
    item = DEFORMABLE_RULES.decide("deformable.clone_capacity.unsupported", "physics/isaaclab",
                                  consumer="isaaclab:physics", role="physics", detail=message)
    return UnsupportedError(message, items=(item,))


def plan(clones, rigid_shapes, deformables):
    """Estimate setup demand before the clone filters cull broadphase reports."""
    bodies = clones * deformables
    # At 1024 clones the K=1..4 measurements track choose(K*N, 2),
    # plus local pairs. Use 25% headroom then round up for allocation.
    all_pairs = bodies * (bodies - 1) // 2
    local = max((6 * all_pairs + 99) // 100, 16 * bodies * (rigid_shapes + deformables))
    minimum = all_pairs + local
    safe = (5 * minimum + 3) // 4
    # Observed peak was ~320 + 2 FDs per deformable across USD clones.
    return CloneCapacity(1 << (safe - 1).bit_length(), minimum, 384 + 3 * bodies)


def check_capacity(capacity, override, cloth_count):
    if cloth_count > VERIFIED_CLOTH_LIMIT:
        raise refuse_capacity(f"{cloth_count:,} cloth instances exceed the tested PhysX 6.2 limit "
                              f"of {VERIFIED_CLOTH_LIMIT:,}; reduce clone or cloth count (raising {PAIR_OPTION} "
                              "does not raise the PhysX surface limit)")
    if override is None and capacity.pairs > AUTO_PAIR_LIMIT:
        raise refuse_capacity(f"estimated {capacity.pairs:,} found/lost pairs exceed the automatic limit of "
                              f"{AUTO_PAIR_LIMIT:,}; reduce clone or deformable count, or set {PAIR_OPTION} "
                              f"explicitly to {capacity.pairs:,} if GPU memory permits")
    if override is not None and override < capacity.minimum_pairs:
        raise refuse_capacity(f"{PAIR_OPTION}={override:,} is below the estimated minimum of "
                              f"{capacity.minimum_pairs:,} and may silently drop contacts; raise the value, "
                              "omit it for automatic sizing, or reduce clone or deformable count")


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
