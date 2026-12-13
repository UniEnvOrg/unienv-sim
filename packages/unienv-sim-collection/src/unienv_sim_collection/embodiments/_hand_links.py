"""Partition a hand's joint tree using its authored distal links."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Mapping

from unienv_sim.assets import AssetIR


@dataclass(frozen=True)
class DigitLinks:
    """A base-to-distal chain and its full subtree, including welded branches."""

    base: str
    distal: str
    chain: tuple[str, ...]
    links: tuple[str, ...]
    collidable: tuple[str, ...]


@dataclass(frozen=True)
class HandLinks:
    """Digits in profile order and the remaining links of the hand subtree."""

    root: str
    digits: Mapping[str, DigitLinks]
    palm: tuple[str, ...]
    palm_collidable: tuple[str, ...]


def hand_links(ir: AssetIR, root: str, digits: Mapping[str, str]) -> HandLinks:
    """Derive digit chains in kinematic order and link groups in IR order."""
    links = {link.name: link for link in ir.links}
    if root not in links:
        raise ValueError(f"Hand root {root!r} not found in asset {ir.name!r}")
    if not digits:
        raise ValueError("Hand digits must not be empty")

    parents = {joint.child: joint.parent for joint in ir.joints}
    children = defaultdict(list)
    for child, parent in parents.items():
        children[parent].append(child)

    def subtree(base):
        result = set()
        pending = [base]
        while pending:
            link = pending.pop()
            result.add(link)
            pending.extend(children[link])
        return result

    def collidable(names):
        return tuple(name for name in names if links[name].collisions)

    hand = subtree(root)
    paths = {}
    owners = {}
    for name, distal in digits.items():
        if distal not in links:
            raise ValueError(f"Digit {name!r}: distal link {distal!r} not found in asset {ir.name!r}")
        if distal not in hand:
            raise ValueError(f"Digit {name!r}: distal link {distal!r} outside hand subtree {root!r}")
        if distal in owners:
            raise ValueError(f"Digits {owners[distal]!r} and {name!r} share distal link {distal!r}")
        owners[distal] = name
        path = [distal]
        while path[-1] != root:
            path.append(parents[path[-1]])
        paths[name] = tuple(reversed(path))

    # Each path's shared prefix belongs to the palm, as does the root even
    # for a single digit. The first private link starts the digit subtree.
    uses = Counter(link for path in paths.values() for link in path)
    groups = {}
    assigned = set()
    for name, path in paths.items():
        distal = path[-1]
        if uses[distal] > 1:
            raise ValueError(f"Digit {name!r}: distal link {distal!r} is an ancestor of another digit's distal")
        if distal == root:
            raise ValueError(f"Digit {name!r}: distal link must be below hand root {root!r}")
        chain = tuple(link for link in path[1:] if uses[link] == 1)
        branch = subtree(chain[0])
        assert assigned.isdisjoint(branch), f"Overlapping digit subtree for {name!r}"
        assigned.update(branch)
        names = tuple(link for link in links if link in branch)
        groups[name] = DigitLinks(chain[0], distal, chain, names, collidable(names))

    palm = tuple(link for link in links if link in hand and link not in assigned)
    return HandLinks(root, groups, palm, collidable(palm))
