"""Selected canonical FK for portable link observations without native poses."""

from ..state import fields as f
from ..state.kinematics import bind_body_poses
from ..state.layout import slot_asset_key


class LinkPoseFK:
    """One lazy FK plan per entity, including only the requested ancestor paths."""

    def __init__(self, columns):
        self.columns = columns
        self.dtype = None
        self.cache = None

    def _bind(self, world, entity, dtype):
        names = world.index[entity].body_names
        selected = tuple(names[i] for i in self.columns)
        assets = [world.asset_ir(entity)]
        if entity in world.slot_modes and len(names) > 1:
            # Shared topology does not imply identical variant joint origins.
            assets.extend(world.asset_ir(slot_asset_key(entity, obj.name))
                          for obj in world.slot_specs[entity].choices[1:])
        self.readers = tuple(bind_body_poses(asset, selected, backend=world.backend,
                                             dtype=dtype, device=world.device) for asset in assets)
        self.dtype = dtype

    def read(self, world, entity, fields):
        root, q, choice = fields[f.ROOT_POSE], fields.get(f.JOINT_POS), fields.get(f.SLOT_CHOICE)
        # state() copies mapping shells, but retains the snapshot array leaves.
        # Never key by id alone (objects may be recycled) or reuse across steps.
        if self.cache:
            last_root, last_q, last_choice, poses = self.cache
            if root is last_root and q is last_q and choice is last_choice:
                return poses
        xp = world.backend
        base = xp.asarray(root, device=world.device)
        if not xp.dtype_is_real_floating(base.dtype):
            base = xp.astype(base, xp.default_floating_dtype)
        joints = None if q is None else xp.asarray(q, dtype=base.dtype, device=world.device)
        if self.dtype != base.dtype:
            self._bind(world, entity, base.dtype)
        poses = self.readers[0](base, joints)
        for i, read in enumerate(self.readers[1:], 1):
            poses = xp.where((choice == i)[:, None, None], read(base, joints), poses)
        if self.cache is not None:
            self.cache = root, q, choice, poses
        return poses


def share_link_fk(combined):
    """Bind a common fallback when multiple generic nodes read an entity."""
    from .generic import LinkPoseNode

    groups = {}
    for node in combined.get_nodes_by_type(LinkPoseNode):
        if type(node) is LinkPoseNode:
            groups.setdefault(node.entity, []).append(node)
    shared = []
    for nodes in groups.values():
        if len(nodes) < 2:
            continue
        fk = LinkPoseFK(tuple(i for node in nodes for i in node.binding().columns))
        start = 0
        for node in nodes:
            end = start + len(node.binding().columns)
            node._fk, node._fk_slice = fk, slice(start, end)
            start = end
        shared.append(fk)
    return shared
