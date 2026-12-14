"""Binding G7 support-hold policy, including the reviewed non-regression exception."""
from dataclasses import replace
from math import isfinite
from pathlib import Path
from tempfile import TemporaryDirectory

from unienv_sim import Asset

from .. import bump
from . import parity


DESCRIPTIVE = 'not run (descriptive-only)'
UNCHANGED = 'not run (physics unchanged)'
MAX_DEPTH = .002
HALF_WIDTH = 3.
THICKNESS = .022


def required(spec):
    return spec.kind == 'object' and spec.metadata.get('fixed') is not True


def same_physics(old, new):
    """Exact comparison, not a G8 version tolerance. Uncertain selections must run."""
    if any(a.composition or set(a.sources) != {'*'} or len(bump._options(a, '*')) != 1 for a in (old, new)):
        return False
    a, b = old.intrinsic_ir, new.intrinsic_ir

    def without_geometry(ir):
        return replace(ir, name='', provenance=None, frames=(),
                       links=tuple(replace(link, visuals=(), collisions=()) for link in ir.links))

    if without_geometry(a) != without_geometry(b):
        return False
    for x, y in zip(a.links, b.links, strict=True):
        if len(x.collisions) != len(y.collisions):
            return False
        for g, h in zip(x.collisions, y.collisions, strict=True):
            if replace(g, geometry=h.geometry) != h or not bump._geometry_equal(a, b, g, h):
                return False
    # Older runs centered the datum rather than the collider. An identical
    # package is not evidence of support if the test could miss the slab.
    from .support_hold import legacy_fits

    return legacy_fits(new)


def check_placement(receipt, tree, sidecar, catalog):
    """Validate pre-centering receipts at publish, including a reviewed parent."""
    def legacy(rows):
        return any('offset_m' not in r or 'slab_size_m' not in r for r in rows.values())

    current = receipt['status'] == UNCHANGED or legacy(receipt['backends'])
    parent = receipt['status'] == 'reviewed' and legacy(receipt['parent_backends'])
    if not (current or parent):
        return
    from .support_hold import legacy_fits

    with TemporaryDirectory(prefix='unienv-hold-') as tmp:
        work = Path(tmp)
        if current and not legacy_fits(Asset.load(catalog.recipe_tree(tree, sidecar, work))):
            raise ValueError('Stale G7 support_hold placement; rerun verify')
        if parent:
            prior, meta = catalog.locate(receipt['parent'], work, published=True)
            if not legacy_fits(Asset.load(catalog.recipe_tree(prior, meta, work))):
                raise ValueError('Stale parent G7 support_hold placement; rerun verify')


def reviews(entries, ids):
    reasons = {}
    for entry in entries:
        key, _, reason = entry.partition('=')
        if key not in ids or key in reasons or not parity._specific_reason(reason):
            raise ValueError('Expected --review-support-hold ID=REASON once per reviewed object')
        reasons[key] = parity.scrub(reason.strip())
    return reasons


def _regression(old, new):
    return ((old['passed'] and not new['passed']) or (new['lost'] and not old['lost'])
            or new['depth_m'] > old['depth_m'] + .0005
            or new['late_motion_m'] > max(old['late_motion_m'] * 2, old['late_motion_m'] + .0005))


def _check_rows(rows):
    if not isinstance(rows, dict) or set(rows) != set(parity.RELEASE_BACKENDS):
        raise ValueError('G7 support_hold requires MuJoCo and OvPhysX')
    for backend, row in rows.items():
        if 'offset_m' in row or 'slab_size_m' in row:
            for key in ('offset_m', 'slab_size_m'):
                values = row.get(key)
                if not isinstance(values, list) or len(values) != 3 or not all(
                        type(x) in (float, int) and isfinite(x) for x in values):
                    raise ValueError(f'Invalid {backend} G7 support_hold {key}')
            x, y, z = row['slab_size_m']
            if min(x, y) < 2 * HALF_WIDTH or z != THICKNESS:
                raise ValueError(f'Invalid {backend} G7 support_hold slab')
        if row.get('inconclusive') and backend == 'ovphysx' and row.get('articulated') is True:
            continue
        if (not all(isinstance(row.get(k), bool) for k in ('lost', 'articulated', 'passed'))
                or not all(isfinite(row[k]) and row[k] >= 0 for k in ('depth_m', 'late_motion_m', 'tip_deg'))
                or row['passed'] != (not row['lost'] and row['depth_m'] <= MAX_DEPTH)):
            raise ValueError(f'Invalid {backend} G7 support_hold measurement')
    if rows['mujoco']['articulated'] != rows['ovphysx']['articulated']:
        raise ValueError('G7 support_hold disagrees on articulation')


def verdict(receipt, evidence):
    """Apply the same binding limits on verify and publish; never trust a verdict alone."""
    pin = evidence.get('previous')
    if pin and evidence.get('descriptive_only'):
        return DESCRIPTIVE
    if pin and evidence.get('same_physics'):
        return UNCHANGED
    rows = receipt.get('backends')
    _check_rows(rows)
    if rows['mujoco']['articulated']:
        return 'advisory'
    failed = [b for b, r in rows.items() if not r['passed']]
    if not failed:
        return 'passed'
    if not pin or receipt.get('parent') != pin or not parity._specific_reason(receipt.get('reason')):
        raise ValueError(f'G7 support_hold failed (depth >2 mm or loss): {", ".join(failed)}')
    previous = receipt.get('parent_backends')
    _check_rows(previous)
    for backend in rows:
        if previous[backend]['articulated'] or _regression(previous[backend], rows[backend]):
            raise ValueError(f'G7 support_hold: {backend} regression; review refused')
    return 'reviewed'


def run(receipt, evidence, tree, catalog, work, host_env, supervisor, reason):
    def measure(root, label):
        return {backend: parity.run_hold(root, work / f'{label}-{backend}.json', backend,
                                         host_env=host_env, supervisor=supervisor)
                for backend in parity.RELEASE_BACKENDS}

    receipt['status'] = 'failed'
    if not evidence.get('descriptive_only') and not evidence.get('same_physics'):
        receipt['backends'] = measure(tree, 'hold')
        if reason:
            pin = evidence.get('previous')
            if not pin:
                raise ValueError('G7 support_hold: cannot review a new object without a parent')
            prior, meta = catalog.locate(pin, work, published=True)
            receipt.update(parent=pin, reason=reason,
                           parent_backends=measure(catalog.recipe_tree(prior, meta, work), 'parent-hold'))
    receipt['status'] = verdict(receipt, evidence)
