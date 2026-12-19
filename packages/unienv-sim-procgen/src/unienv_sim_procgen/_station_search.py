"""Optional call-time arm park search and public workstation report implementation."""

from dataclasses import asdict, replace
import warnings

import numpy as np
from unienv_sim.assets.cache_store import cache_home, lock
from unienv_sim_collection import embodiments

from . import _station_cache as cache
from ._keep_out import PartKeepOut
from ._station_clearance import Track
from ._station_model import ARMS, Model, equipped, fixtures, load, package, tools_for
from ._station_park import Search
from ._station_reach import sweep


def _extend(model, parks):
    """A8b bare-link origins and world AABBs, with 50 mm outward padding."""
    lower, upper = [], []
    for i, q in enumerate(parks):
        model.reset()
        ids = model.arms[i]
        boxes = model.m.geom_aabb[ids]
        bodies = np.unique(model.m.geom_bodyid[ids])
        for row in np.linspace(model.home, q, 601):
            model.put(i, row)
            rot = model.d.geom_xmat[ids].reshape(-1, 3, 3)
            center = model.d.geom_xpos[ids] + np.einsum('aij,aj->ai', rot, boxes[:, :3])
            size = np.einsum('aij,aj->ai', abs(rot), boxes[:, 3:])
            origins = model.d.xpos[bodies]
            lower.extend((center-size, origins))
            upper.extend((center+size, origins))
    lo, hi = np.vstack(lower), np.vstack(upper)
    cuts = [-np.inf, -.05, .04, .3, np.inf]
    layers = []
    for layer, bottom, top in zip(model.spec.swept, cuts[:-1], cuts[1:], strict=True):
        selected = (hi[:, 2] >= bottom) & (lo[:, 2] <= top)
        if not selected.any():
            layers.append(layer)
            continue
        low = np.floor((lo[selected].min(0)-.05)*1000 + 1e-9)/1000
        high = np.ceil((hi[selected].max(0)+.05)*1000 - 1e-9)/1000
        half = float(max(layer.y[1], -low[1], high[1]))
        x = (min(layer.x[0], float(low[0])), max(layer.x[1], float(high[0])))
        z = layer.z
        if top == np.inf:
            z = (z[0], ('base', max(z[1][1], float(high[2]))))
        layers.append(replace(layer, x=x, y=(-half, half), z=z))
    return tuple(layers)


def _search(family, spec, arm, tools=None, obstacles=None):
    bare = Model(family, spec, arm, obstacles=obstacles)
    for i, mount in enumerate(spec.mounts):
        home_gap = bare.closest(bare.arms[i], bare.solids)
        if home_gap < .010:
            raise ValueError(f'{mount.name}: no park possible; best candidate {mount.park_q} has '
                             f'clearance at most {home_gap:.6f} m at packaged home')
    models = [bare]
    if tools is None:
        tools = dict.fromkeys(tools_for(family))
    for hand, body in tools.items():
        model = Model(family, spec, arm, hand, body=body, obstacles=obstacles)
        for closed in (False, True):
            model.reset(closed)
            for i, mount in enumerate(spec.mounts):
                gap = model.closest(model.tools[i], model.solids)
                if gap < .005:
                    raise ValueError(f'{mount.name} {hand}: no park possible; best candidate {mount.park_q} '
                                     f'has clearance at most {gap:.6f} m at packaged home')
        models.append(model)
    rng = np.random.RandomState(418171)
    parks = []
    for i in range(2):
        _, active = sweep(bare, 1-i)
        search = Search(models, i, active, parks[0] if parks else None, rng)
        parks.append(tuple(map(float, search.run())))
    mounts = tuple(replace(m, park_q=q) for m, q in zip(spec.mounts, parks, strict=True))
    return replace(spec, mounts=mounts, swept=_extend(bare, parks))


def repark(family, spec):
    """Follow an exact-input alias or resolve the models and reuse a physics record."""
    root = cache_home() / 'workstation'
    records = root / cache.REVISION
    name = spec._digest() + '.json'
    selectors = tools_for(family)
    alias = cache.alias_path(root, family, spec, selectors)
    if path := cache.follow(alias, records, name):
        return cache.read(path, spec)

    pkg = package('robots/parts/arms/' + ARMS[family])
    legacy = root / 'v2' / pkg.digest.removeprefix('sha256:') / name
    arm = load(pkg.ref)
    try:
        # A miss must search the very same models whose fingerprints we took.
        tools = {hand: equipped(arm, ref) for hand, ref in selectors.items()}
        obstacles = fixtures(spec)
    except (FileNotFoundError, PermissionError):
        if legacy.exists():
            warnings.warn('Using v2 park with unresolved dependencies; tool changes are unchecked.',
                          RuntimeWarning, stacklevel=2)
            return cache.read(legacy, spec)
        return _search(family, spec, arm)

    parts = [(v.ref, cache.physics_digest(obj)) for v, (obj, _) in zip(spec.keep_out, obstacles, strict=True)
             if isinstance(v, PartKeepOut)]
    envelope = cache.envelope_digest(family, tools)
    physics = cache.cache_key(arm, envelope, parts)
    path = records / physics / name
    with lock(path.with_suffix('.lock')):
        if path.exists():
            result = cache.read(path, spec)
        else:
            if legacy.exists() and cache.can_promote(family, envelope, parts):
                result = cache.read(legacy, spec)
            else:
                result = _search(family, spec, arm, tools, obstacles)
            cache.write(path, {'spec': asdict(result), 'digest': result._digest()})
    # A floating selection may have advanced during online resolution.
    if alias is not None and cache.alias_path(root, family, spec, selectors) == alias:
        cache.write(alias, {'physics': physics})
    return result


def _arbitration(model, i, cells, path):
    model.reset()
    trace = Track(model, i, path)
    moving = model.arms[i]

    def compare(group):
        gaps = np.full(len(path), .010)
        trace.closest(moving, group, .010, samples=gaps)
        model.put(i, model.home)
        home = model.closest(moving, group, np.inf)
        nearest = np.minimum(home, gaps.reshape(-1, 6).min(1))
        return {'minimum_m': min(home, trace.closest(moving, group, np.inf).value),
                'home_m': home,
                'cells': [cell for cell, gap in zip(cells, nearest, strict=True) if gap < .010],
                'intersecting_cells': [cell for cell, gap in zip(cells, nearest, strict=True) if gap <= 0]}

    result = {'reachable': len(cells), 'keep_out': [compare(group) for group in model.fixtures]}
    if model.count == 2:
        j = 1-i
        result['other_home'] = compare(model.arms[j])
        model.put(j, model.spec.mounts[j].park_q)
        result['other_park'] = compare(model.arms[j])
    return result


def report(spec, keep_out):
    # Match the fixed station geometry without adding an identity field to old specs.
    result = {'swept': [asdict(v) for v in spec.swept]}
    if keep_out is not None:
        spec = replace(spec, keep_out=keep_out)
    result['keep_out'] = [asdict(v) for v in spec.keep_out]
    if spec.setback == .244 and spec.calibrated_base_z == 1.254573:
        # Marvin's reservation is a recorded episode envelope, not a flange IK grid.
        return {**result, 'station': 'marvin_ccs_696', 'reach': None}
    for family in ARMS:
        original = getattr(embodiments, family + '_workstation')(dual=bool(spec.mounts))
        if (spec.setback, spec.footprint) == (original.setback, original.footprint) and (
            spec.mounts or spec.swept == original.swept
        ):
            break
    else:
        raise ValueError('Report requires a catalogue workstation')
    if spec.mounts and keep_out is not None:
        spec = replace(spec, mounts=original.mounts, swept=original.swept, flush_neighbors=None)
        if keep_out:
            spec = repark(family, spec)
    result['station'] = family
    result['swept'] = [asdict(v) for v in spec.swept]
    result['mounts'] = [asdict(v) for v in spec.mounts]
    model = Model(family, spec, load(package('robots/parts/arms/' + ARMS[family]).ref))
    result['reach'] = {}
    for i in range(model.count):
        name = spec.mounts[i].name if spec.mounts else 'arm'
        result['reach'][name] = _arbitration(model, i, *sweep(model, i))
    return result
