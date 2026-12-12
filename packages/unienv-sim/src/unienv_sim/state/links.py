"""Stable rigid link identities in authored scene and canonical asset order."""
from dataclasses import dataclass

import numpy as np

from .fields import SLOT_CHOICE
from .layout import slot_asset_key, slot_entity


@dataclass(frozen=True)
class LinkGroup:
    """Consecutive catalogue entries sharing a pose source and activity flag."""
    state_key: str
    entity: str
    choice: int | None
    count: int


@dataclass(frozen=True)
class LinkCatalog:
    """Canonical link names indexed by ID; ``keys[0] == ''`` denotes no link.

    Includes all choices (even parked or not yet loaded) and links without
    visuals. The catalogue does not depend on a camera or native model.
    """
    keys: tuple[str, ...]
    groups: tuple[LinkGroup, ...]
    _labels: tuple[str, ...]

    @classmethod
    def from_world(cls, world, entities=None):
        """Filter rigid entities in scene order, independent of filter order."""
        scene = world.scene
        rigid = [spec.name for spec in (*scene.robots, *scene.objects, *scene.slots)]
        if isinstance(entities, str):
            entities = (entities,)
        selected = set(rigid if entities is None else entities)
        if unknown := selected.difference(rigid):
            raise ValueError(f"Unknown rigid entities or slots: {sorted(unknown)}")
        keys, labels, groups = [""], [""], []
        for entity in rigid:
            if entity not in selected:
                continue
            slot = world.slot_specs.get(entity)
            variants = [(None, entity, entity, entity)] if slot is None else [
                (i, slot_asset_key(entity, obj.name), slot_entity(entity, obj.name), f"{entity}:{obj.name}")
                for i, obj in enumerate(slot.choices)]
            for index, asset_key, label, prefix in variants:
                links = world.asset_ir(asset_key).links
                keys.extend(f"{prefix}/{link.name}" for link in links)
                labels.extend(f"{label}/{link.name}" for link in links)
                source = label if entity in world.split_slots else entity
                groups.append(LinkGroup(source, entity, index, len(links)))
        if len(set(keys)) != len(keys):
            raise ValueError("Ambiguous canonical link names")
        return cls(tuple(keys), tuple(groups), tuple(labels))

    def seg_lookup(self, labels):
        """Map ``segmentation_labels(camera, 'link')`` IDs to catalogue IDs.

        Returns a dense int32 NumPy table. Background and unrelated geometry
        map to zero. Renderer slot labels use ``slot.choice``, not ``slot:choice``.
        """
        ids = {label: i for i, label in enumerate(self._labels)}
        ids.update({key: i for i, key in enumerate(self.keys)})
        result = np.zeros(max(labels, default=0) + 1, dtype=np.int32)
        for index, label in labels.items():
            if index > 0:
                result[index] = ids.get(label, 0)
        return result

    def pose_table(self, world, state, *, bodies=None):
        """Gather (n,L,7) xyz/wxyz and (n,L) activity from canonical L0 state.

        Uses public body poses (including FK fallback) on playback worlds too.
        ``bodies`` can supply already computed, canonical per-entity poses.
        The unbound column is inactive, as are all inactive slot choices.
        """
        xp = world.backend
        if bodies is None:
            sources = dict.fromkeys(group.state_key for group in self.groups)
            bodies = {name: world.body_poses(name, state) for name in sources}
        n = bodies[self.groups[0].state_key].shape[0] if self.groups else world.batch_size
        poses = [xp.zeros((n, 1, 7), dtype=xp.float32, device=world.device)]
        active = [xp.zeros((n, 1), dtype=xp.bool, device=world.device)]
        for group in self.groups:
            poses.append(xp.astype(bodies[group.state_key], xp.float32, copy=False))
            flag = ~active[0] if group.choice is None else (state[group.entity][SLOT_CHOICE] == group.choice)[:, None]
            active.append(xp.broadcast_to(flag, (n, group.count)))
        return xp.concat(poses, axis=1), xp.concat(active, axis=1)
