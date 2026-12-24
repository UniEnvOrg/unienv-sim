"""Map compiled CPU MuJoCo collision geoms to scene/IR names."""
import warnings

from .segmentation import canonical_geom_name


def geom_identity(model, parts, *, skip_bodies=()):
    """One entry per compiled geom; non-collision visuals have no identity."""
    owners = {}
    for part in parts.values():
        if part.present:
            for link, body in zip(part.ir.links, part.index.native_body_ids, strict=True):
                if body >= 0:
                    owners[body] = part, link.name, {geom.name for geom in link.collisions}
    explicit = set(model.pair_geom1) | set(model.pair_geom2)
    result, unresolved = [], []
    for i, body in enumerate(model.geom_bodyid):
        if body in skip_bodies:
            result.append(None)  # per-world variant bindings replace these entries
            continue
        label = model.geom(i).name
        identity = None
        entity = '?'
        if body in owners:
            part, link, collisions = owners[body]
            entity = part.entity
            name = canonical_geom_name(label.removeprefix(part.prefix), generated=part.generated_geom_names,
                                       collision=True)
            if name in collisions:
                identity = (entity, link, name)
        if identity is None and (model.geom_contype[i] or model.geom_conaffinity[i] or i in explicit):
            identity = (entity, '?', label)
            unresolved.append(identity)
        result.append(identity)
    if unresolved:
        warnings.warn(f'MuJoCo: {len(unresolved)} unresolved collision geom(s); first: {unresolved[0]}',
                      RuntimeWarning, stacklevel=2)
    return tuple(result)


def contact_identity(model, parts, flexes, *, skip_bodies=()):
    """Native geom IDs followed by native flex IDs, one collider per surface."""
    surfaces = [None] * model.nflex
    for entity, flex in flexes.items():
        surfaces[flex.id] = (entity, 'surface', 'surface')
    return geom_identity(model, parts, skip_bodies=skip_bodies) + tuple(surfaces)
