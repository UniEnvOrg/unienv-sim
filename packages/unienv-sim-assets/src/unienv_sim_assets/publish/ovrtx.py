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
OVPHYSX_ROUTE = 'ovphysx.ovrtx'
# Epoch 1 was the pilot; epoch 2 draws the declared standing pose where present.
OVPHYSX_EPOCH = 2
ROUTES = {ROUTE: PHYSICS, OVPHYSX_ROUTE: 'ovphysx'}
STILL = 'reports/ovrtx.webp'
METADATA = 'reports/ovrtx.json'
INPUTS = (STILL, METADATA)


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


def _check_still(image, metadata, key, *, expected_route=None):
    from PIL import Image

    if not store._regular(image) or not store._regular(metadata):
        raise ValueError('Missing regular OVRTX still or renderer metadata')
    info = store.read_json(metadata)
    frames, route = info.get('frames'), info.get('renderer')
    if (info.get('content_hash') != key or not isinstance(route, str) or route not in ROUTES
            or (expected_route is not None and route != expected_route) or info.get('physics') != ROUTES[route]
            or type(frames) is not int or frames < 1):
        raise ValueError('OVRTX still does not match the staged render key and route')
    if route == OVPHYSX_ROUTE and (frames != 1 or info.get('physics_realized') is not True
                                  or info.get('render_mode') != 'loaded' or info.get('render_api') != 'ovrtx'
                                  or 'loaded_route_refusal' in info or info.get('render_epoch') != OVPHYSX_EPOCH):
        raise ValueError('OvPhysX OVRTX evidence must be one current-epoch frame drawn with loaded OvPhysX physics')
    with Image.open(image) as frame:
        if frame.format != 'WEBP' or frame.n_frames != 1 or list(frame.size) != info.get('resolution'):
            raise ValueError('Expected a single A8 WebP frame at the recorded resolution')
        if all(lo == hi for lo, hi in frame.convert('RGB').getextrema()):
            raise ValueError('OVRTX rendered a blank frame')


def bind(render_store, envelope, sidecar, catalog, work):
    key = render_key(sidecar, catalog, work)
    for route in ROUTES:
        folder = Path(render_store) / key / route
        epoch = OVPHYSX_EPOCH if route == OVPHYSX_ROUTE else '*'
        for image in sorted(folder.glob(f'epoch-{epoch}/env-*/still.webp'), reverse=True):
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
                _check_still(target / Path(STILL).name, target / Path(METADATA).name, key, expected_route=route)
                for name in INPUTS:
                    shutil.copyfile(target / Path(name).name, envelope / name)
            return {name: record(envelope / name) for name in INPUTS}
    raise ValueError(f'No OVRTX still in the render store for render key {key}')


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
