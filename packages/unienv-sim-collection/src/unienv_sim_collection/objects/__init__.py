"""Local package catalogue and portable object choices for scenes."""
from collections.abc import Iterable
from dataclasses import dataclass

from unienv_sim import ObjectSpec, Pose
from unienv_sim.scene import ObjectSlot

from .catalog import ObjectEntry, language_for, load_catalog

__all__ = ["ObjectEntry", "ObjectSet", "language_for", "load_catalog"]


def _selected(value):
    return None if value is None else frozenset((value,) if isinstance(value, str) else value)


@dataclass(frozen=True)
class ObjectSet:
    """An ordered selection of object entries, without loading their assets."""

    entries: tuple[ObjectEntry, ...]

    def __iter__(self):
        return iter(self.entries)

    def __len__(self):
        return len(self.entries)

    def __getitem__(self, i):
        return self.entries[i]

    @classmethod
    def from_catalog(cls, collection: str, *, ids: Iterable[str] | str | None = None,
                     tags: Iterable[str] | str | None = None, limit: int | None = None, tier="public") -> "ObjectSet":
        """Select sorted IDs matching every requested tag, then apply the limit."""
        if limit is not None and (type(limit) is not int or limit < 0):
            raise ValueError("Object catalogue limit must be a nonnegative integer")
        ids, tags = _selected(ids), _selected(tags) or frozenset()
        return cls(tuple(entry for key, entry in load_catalog(collection, tier=tier).items()
                         if (ids is None or key in ids) and tags <= entry.tags)[:limit])

    def spec(self, i: int, name: str, **kw) -> ObjectSpec:
        """Describe the selected object; its local ref is resolved at scene build."""
        entry = self.entries[i]
        params = dict(scale=entry.scale, mass=entry.mass, fixed=entry.fixed,
                      pose=entry.standing[0] if entry.standing else Pose())
        params.update(kw)
        return ObjectSpec(name, entry.ref, **params)

    def slot(self, name: str, *, mode=None, allow_empty=False, pose=Pose()) -> ObjectSlot:
        """Return an ordinary core slot; selection and parking stay in the backend."""
        if not self.entries:
            raise ValueError("An object slot needs at least one catalogue choice")
        return ObjectSlot(name, [self.spec(i, entry.id) for i, entry in enumerate(self.entries)],
                          mode=mode, allow_empty=allow_empty, pose=pose)
