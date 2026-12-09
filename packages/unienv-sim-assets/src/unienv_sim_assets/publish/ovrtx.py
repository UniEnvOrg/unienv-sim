"""Bind the A8 single-frame OVRTX witness to a staged release envelope."""
from hashlib import sha256
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from .. import store
from .pack import record

ROUTE = 'isaaclab-newton.ovrtx'
PHYSICS = 'isaaclab-newton'
STILL = 'reports/ovrtx.webp'
METADATA = 'reports/ovrtx.json'
INPUTS = (STILL, METADATA)


def disposition(rows):
    """A valid OvPhysX no-usable-USD disposition also names the render refusal."""
    from .parity import NO_USABLE_USD

    ov = rows.get('ovphysx', {})
    if ov.get('status') == 'gave_up' and ov.get('admissible'):
        reason = (ov.get('give_up') or {}).get('reason', {})
        if reason.get('kind') == NO_USABLE_USD:
            return {'status': 'gave_up', 'reason': reason}
    return None


def render_key(sidecar, catalog, work):
    """Use the same content/part key as A8, following exact catalogue pins."""
    keys = {}

    def visit(metadata, stack):
        digest = metadata['digest'].removeprefix('sha256:')
        parts = []
        for ref in metadata['parts'].values():
            if ref in stack:
                raise ValueError(f'Cyclic render part ref: {ref}')
            if ref not in keys:
                _, part = catalog.locate(ref, work)
                keys[ref] = visit(part, stack | {ref})
            parts.append(keys[ref])
        return sha256(json.dumps([digest, *sorted(parts)]).encode()).hexdigest() if parts else digest

    return visit(sidecar, frozenset())


def _check_still(image, metadata, key):
    from PIL import Image

    if not store._regular(image) or not store._regular(metadata):
        raise ValueError('Missing regular OVRTX still or renderer metadata')
    info = store.read_json(metadata)
    frames = info.get('frames')
    if (info.get('content_hash') != key or info.get('renderer') != ROUTE or info.get('physics') != PHYSICS
            or type(frames) is not int or frames < 1):
        raise ValueError('OVRTX still does not match the staged render key and route')
    with Image.open(image) as frame:
        if frame.format != 'WEBP' or frame.n_frames != 1 or list(frame.size) != info.get('resolution'):
            raise ValueError('Expected a single A8 WebP frame at the recorded resolution')
        if all(lo == hi for lo, hi in frame.convert('RGB').getextrema()):
            raise ValueError('OVRTX rendered a blank frame')


def bind(render_store, envelope, sidecar, catalog, work):
    key = render_key(sidecar, catalog, work)
    route = Path(render_store) / key / ROUTE
    for image in sorted(route.glob('epoch-*/env-*/still.webp'), reverse=True):
        meta = image.with_suffix('.json')
        if not meta.is_file():
            continue  # The renderer commits metadata last.
        with TemporaryDirectory(dir=work, prefix='ovrtx-') as tmp:
            target = Path(tmp)
            # Copy before examining, so the bytes we checked are the ones we bind.
            for source, name in ((image, STILL), (meta, METADATA)):
                if not store._regular(source):
                    raise ValueError('Missing regular OVRTX still or renderer metadata')
                shutil.copyfile(source, target / Path(name).name)
            _check_still(target / Path(STILL).name, target / Path(METADATA).name, key)
            for name in INPUTS:
                shutil.copyfile(target / Path(name).name, envelope / name)
        return {name: record(envelope / name) for name in INPUTS}
    raise ValueError(f'No OVRTX still in the render store for render key {key}')


def needs_still(report):
    waiver = disposition(report['parity'])
    recorded = report['gates']['G7'].get('evidence', {}).get('ovrtx')
    if waiver != recorded or waiver and set(INPUTS) & report['inputs'].keys():
        raise ValueError('OVRTX gave_up must match the bound OvPhysX no-usable-USD disposition')
    return waiver is None


def check_inputs(envelope, inputs):
    for name in INPUTS:
        path = envelope / name
        if (name not in inputs or path.parent.is_symlink() or not store._regular(path)
                or record(path) != inputs[name]):
            raise ValueError(f'Missing or changed bound OVRTX evidence: {name}')


def check(envelope, sidecar, inputs, catalog):
    check_inputs(envelope, inputs)
    with TemporaryDirectory(prefix='unienv-publish-render-') as tmp:
        key = render_key(sidecar, catalog, Path(tmp))
    _check_still(envelope / STILL, envelope / METADATA, key)
