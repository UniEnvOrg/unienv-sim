"""Optional call-time arm park search and public workstation report implementation."""

from dataclasses import asdict, replace
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np
from unienv_sim.assets.cache_store import cache_home, lock
from unienv_sim_collection import embodiments

from ._keep_out import DUAL_HOME_CONFLICTS
from ._station_clearance import Track
from ._station_model import ARMS, Model, load, package
from ._station_park import Search
from ._station_reach import sweep
from .catalog import canonical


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


def _search(family, spec, arm):
    bare = Model(family, spec, arm)
    for i, mount in enumerate(spec.mounts):
        home_gap = bare.closest(bare.arms[i], bare.solids)
        if home_gap < .010:
            raise ValueError(f'{mount.name}: no park possible; best candidate {mount.park_q} has '
                             f'clearance at most {home_gap:.6f} m at packaged home')
    models = [bare]
    for hand in embodiments.EEF_SEATS:
        if (family, hand, hand) not in DUAL_HOME_CONFLICTS:
            equipped = Model(family, spec, arm, hand)
            for closed in (False, True):
                equipped.reset(closed)
                for i, mount in enumerate(spec.mounts):
                    gap = equipped.closest(equipped.tools[i], equipped.solids)
                    if gap < .005:
                        raise ValueError(f'{mount.name} {hand}: no park possible; best candidate {mount.park_q} '
                                         f'has clearance at most {gap:.6f} m at packaged home')
            models.append(equipped)
    rng = np.random.RandomState(418171)
    parks = []
    for i in range(2):
        _, active = sweep(bare, 1-i)
        search = Search(models, i, active, parks[0] if parks else None, rng)
        parks.append(tuple(map(float, search.run())))
    mounts = tuple(replace(m, park_q=q) for m, q in zip(spec.mounts, parks, strict=True))
    return replace(spec, mounts=mounts, swept=_extend(bare, parks))


def repark(family, spec):
    """Cache the deterministic result, not live simulator state or pickles."""
    arm = package('robots/parts/arms/' + ARMS[family])
    folder = cache_home() / 'workstation' / 'v2' / arm.digest.removeprefix('sha256:')
    path = folder / (spec._digest() + '.json')
    with lock(path.with_suffix('.lock')):
        if path.exists():
            row = json.loads(path.read_text())
            result = type(spec).from_dict(row['spec'])
            if result._digest() != row['digest']:
                raise ValueError(f'Invalid workstation cache entry: {path}')
            return result
        result = _search(family, spec, load(arm.ref))
        with NamedTemporaryFile('w', dir=folder, delete=False) as tmp:
            tmp.write(canonical({'spec': asdict(result), 'digest': result._digest()}))
        Path(tmp.name).replace(path)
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
        spec = replace(spec, mounts=original.mounts, swept=original.swept)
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
