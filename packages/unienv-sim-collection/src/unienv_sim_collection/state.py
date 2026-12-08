"""Bind privileged state requests once, then return views or device gathers."""
from dataclasses import dataclass
from typing import Mapping

from unienv_interface.space import BoxSpace

from unienv_sim.nodes.generic import GenericNode
from unienv_sim.state import fields as f

__all__ = ["Leaf", "PrivilegedStateNode", "merge_leaves"]


@dataclass(frozen=True)
class Leaf:
    entity: str
    field: str
    names: tuple[str, ...] | None = None


def merge_leaves(*reqs: Mapping[str, Leaf]) -> dict[str, Leaf]:
    """Deduplicate equal requests; reject conflicting observation keys."""
    merged = {}
    for request in reqs:
        for key, leaf in request.items():
            if key in merged and merged[key] != leaf:
                raise ValueError(f"Conflicting privileged leaf {key!r}: {merged[key]} vs {leaf}")
            merged[key] = leaf
    return merged


def _columns(meta, axis_names, names):
    if not names or isinstance(names, str) or len(set(names)) != len(names):
        raise ValueError("Named selection needs one or more distinct names")
    unknown = set(names) - set(meta[axis_names])
    if unknown:
        raise ValueError(f"Unknown {axis_names}: {sorted(unknown)}")
    return [meta[axis_names].index(name) for name in names]


def _binding(world, leaf):
    xp = world.backend
    space = world.state_space[leaf.entity]
    field = leaf.field
    if field == f.BODY_POSE:
        # Backends may omit link poses from the portable snapshot; bind the
        # canonical layout once and use the world's normal FK fallback.
        def read(state):
            return world.body_poses(leaf.entity, state)
        if field in space.keys():
            source = space[field]
        else:
            root = space[f.ROOT_POSE]
            if leaf.entity in world.split_slots:
                # A split slot alias has a root row but no common named links.
                count, names = 1, []
            else:
                names = [link.name for link in world.asset_ir(leaf.entity).links]
                count = len(names)
            source = BoxSpace(xp, shape=(world.batch_size, count, 7), dtype=root.dtype,
                              device=world.device, low=-float("inf"), high=float("inf"),
                              metadata={**root.metadata, "body_names": names})
    else:
        source = space[field]

        def read(state):
            return state[leaf.entity][field]
    if leaf.names is None:
        return source, read

    names = list(leaf.names) if not isinstance(leaf.names, str) else leaf.names
    meta = dict(source.metadata)
    if field in (f.JOINT_POS, f.JOINT_VEL):
        _columns(meta, "joint_names", names)
        axis_names = "joint_names"
        cols, slices, q_offset, v_offset = [], {}, 0, 0
        for name in names:
            q, nq, v, nv = meta["joint_slices"][name]
            cols.extend(range(q, q + nq) if field == f.JOINT_POS else range(v, v + nv))
            slices[name] = (q_offset, nq, v_offset, nv)
            q_offset, v_offset = q_offset + nq, v_offset + nv
        meta["joint_slices"] = slices
        for key in ("joint_frames", "joint_rotation"):
            if key in meta:
                meta[key] = {name: meta[key][name] for name in names if name in meta[key]}
    else:
        axis_names = next((key for key in ("body_names", "actuator_names", "names") if key in meta), None)
        if axis_names is None:
            raise ValueError("This field has no named coordinates")
        cols = _columns(meta, axis_names, names)
    meta[axis_names] = names
    axis = 1 if axis_names != "names" else len(source.shape) - 1
    if axis_names != "body_names":
        for key in ("units", "names", "actuator_joints", "actuator_kinds"):
            if key != axis_names and isinstance(meta.get(key), (list, tuple)):
                meta[key] = [meta[key][i] for i in cols]
    ids = xp.asarray(cols, dtype=xp.default_index_dtype, device=world.device)
    shape = list(source.shape)
    shape[axis] = len(cols)
    index = (slice(None),) * axis + (ids,)
    subset = BoxSpace(xp, shape=tuple(shape), dtype=source.dtype, device=world.device,
                      low=xp.take(source.low, ids, axis=axis), high=xp.take(source.high, ids, axis=axis), metadata=meta)
    return subset, lambda state: read(state)[index]


def _bind_leaves(world, leaves):
    spaces, readers = {}, {}
    for key, leaf in leaves.items():
        try:
            spaces[key], readers[key] = _binding(world, leaf)
        except (KeyError, ValueError) as exc:
            raise ValueError(f"Cannot bind privileged leaf {key!r} ({leaf.entity}.{leaf.field}): {exc}") from exc
    return spaces, readers


def _read_leaves(readers, state):
    return {key: read(state) for key, read in readers.items()}


class PrivilegedStateNode(GenericNode):
    """Observe only requested canonical leaves using pre-bound device column indices."""
    interval_fusable = True
    reads_state_after_step = True

    def __init__(self, world, name="priv", leaves: Mapping[str, Leaf] | None = None):
        super().__init__(world, name)
        self.leaves = dict(leaves or {})

    def after_reload(self, *, priority=0, mask=None):
        spaces, self._readers = _bind_leaves(self.world, self.leaves)
        self.observation_space = self._dict(spaces)

    def get_observation(self):
        return _read_leaves(self._readers, self.world.state()) if self._readers else {}
