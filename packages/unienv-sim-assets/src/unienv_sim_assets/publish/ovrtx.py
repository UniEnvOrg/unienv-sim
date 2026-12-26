"""Bind the A8 single-frame OVRTX witness to a staged release envelope."""
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory

from unienv_sim.assets import prepare_usd_import, render_realization

from .. import store
from ._render_corrections import (NATIVE_VISUAL_CORRECTIONS, NESTED_VISUAL_CORRECTIONS, TRANSMISSION_STILLS,
                                  nested_still, transmissive)
from .common import write
from .pack import record

ROUTE, PHYSICS = render_realization.ROUTE, render_realization.PHYSICS
OVPHYSX_ROUTE = 'ovphysx.ovrtx'
# Epoch 1 was the pilot; epoch 2 draws the declared standing pose where present.
OVPHYSX_EPOCH = 2
ROUTES = {ROUTE: PHYSICS, OVPHYSX_ROUTE: 'ovphysx'}
STILL = 'reports/ovrtx.webp'
METADATA = 'reports/ovrtx.json'
INPUTS = (STILL, METADATA)


def input_hash(values):
    return sha256(json.dumps(values, sort_keys=True, allow_nan=False).encode()).hexdigest()


def render_key(sidecar, catalog, work):
    """Use the same content/part key as A8, following exact catalogue pins."""
    keys = {}

    def visit(metadata, stack):
        if 'alias' in metadata.get('manifest', {}):
            _, target = catalog.alias_target(metadata['parts']['alias'], metadata['kind'], work)
            return visit(target, stack)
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


def _picture_proof(info, image):
    """Only the new picture-only receipt; legacy descriptive reuse has no proof kind."""
    from ..ref import parse_ref

    proof = info.get('reused_from', {})
    if 'proof' not in proof and 'reuse_sha256' not in info:
        return None
    signed = dict(info)
    digest = signed.pop('reuse_sha256', None)
    if (digest != input_hash(signed)
            or proof.get('proof') not in ('mass-only', 'collider-and-mass-only')
            or proof.get('still_sha256') != record(image)['sha256']
            or not re.fullmatch('[0-9a-f]{64}', proof.get('inputs_sha256', ''))):
        raise ValueError('Changed OVRTX picture reuse evidence')
    parent = parse_ref(proof['ref'])
    if (not parent.digest or parent.digest[7:] != proof['render_key']
            or parent.digest[7:] in NATIVE_VISUAL_CORRECTIONS or parent.digest[7:] in NESTED_VISUAL_CORRECTIONS):
        raise ValueError('Invalid OVRTX picture reuse parent')
    return proof


def _check_still(image, metadata, key, *, expected_route=None, expected_visual=None, hashes=None,
                 source_required=False, expected_transmission=None):
    from PIL import Image

    if not store._regular(image) or not store._regular(metadata):
        raise ValueError('Missing regular OVRTX still or renderer metadata')
    info = store.read_json(metadata)
    frames, route = info.get('frames'), info.get('renderer')
    if (info.get('content_hash') != key or not isinstance(route, str) or route not in ROUTES
            or (expected_route is not None and route != expected_route) or info.get('physics') != ROUTES[route]
            or type(frames) is not int or frames < 1):
        raise ValueError('OVRTX still does not match the staged render key and route')
    correction = nested_still(key, route)
    if key in NESTED_VISUAL_CORRECTIONS and not correction:
        raise ValueError('Expected corrected nested-visual OVRTX still on the original route')
    glass = TRANSMISSION_STILLS[route]
    if expected_transmission or 'ovrtx_transmission' in info or info.get('render_epoch') == glass['render_epoch']:
        if expected_transmission is False:
            raise ValueError('Unexpected OVRTX transmission evidence')
        # A newer glass still must also prove any earlier nested-visual correction.
        correction.update(glass)
    if correction and (type(info.get('render_epoch')) is not int
                       or type(info.get('motion_version')) is not int or info['motion_version'] != 1
                       or any(info.get(k) != v for k, v in correction.items())):
        raise ValueError('Expected current nested-visual or transmission OVRTX still')
    if route == OVPHYSX_ROUTE and not correction and info.get('render_epoch') != OVPHYSX_EPOCH:
        raise ValueError('OvPhysX OVRTX evidence must be current-epoch')
    if (route == OVPHYSX_ROUTE or correction) and (
            frames != 1 or info.get('physics_realized') is not True or info.get('render_mode') != 'loaded'
            or info.get('render_api') != 'ovrtx' or 'loaded_route_refusal' in info):
        raise ValueError('Expected one OVRTX frame drawn with loaded physics')
    aligned = 'render_realization' in info or info.get('render_epoch') == render_realization.STILL_EPOCH
    if aligned or (route == ROUTE and expected_visual is not None) or key in NATIVE_VISUAL_CORRECTIONS:
        if source_required and expected_visual is None:
            raise ValueError('Neither the exact package nor the staged source proves native visual alignment')
        render_realization.validate(info, key, source=expected_visual, hashes=hashes)
    with Image.open(image) as frame:
        if frame.format != 'WEBP' or frame.n_frames != 1 or list(frame.size) != info.get('resolution'):
            raise ValueError('Expected a single A8 WebP frame at the recorded resolution')
        if all(lo == hi for lo, hi in frame.convert('RGB').getextrema()):
            raise ValueError('OVRTX rendered a blank frame')
    return _picture_proof(info, image)


class MissingStill(ValueError):
    """The store has no completed still. Invalid receipts must not trigger fallback."""


def bind_published(root, envelope, parent, catalog, work, *, asset):
    """Bind the immediate parent's published OVRTX card for a descriptive-only patch."""
    from PIL import Image

    prepare_usd_import()
    key = render_key(parent, catalog, work)
    if (key in NATIVE_VISUAL_CORRECTIONS or key in NESTED_VISUAL_CORRECTIONS
            or transmissive(asset) or render_realization.expected(asset) is not None):
        raise ValueError('This visual requires the full OVRTX store receipt')
    root = Path(root)
    path = Path('renders') / parent['id'] / parent['version'] / 'ray-traced-pbr'
    image, card = root / path / 'still.webp', root / path / 'render.json'
    pin = root / 'REVISION'
    for source in (pin, card, image):
        if not store._regular(source) or not source.resolve().is_relative_to(root.resolve()):
            raise ValueError('Expected regular files in the published renders mirror')
    revision = pin.read_text(encoding='ascii').strip()
    if not re.fullmatch(r'[0-9a-f]{40}', revision):
        raise ValueError('Expected the published renders commit in REVISION')
    info = store.read_json(card)
    route = info.get('renderer')
    if (info.get('render_key') != key or route not in ROUTES
            or any(type(info.get(k)) is not int for k in ('render_epoch', 'motion_version'))):
        raise ValueError('Published OVRTX card does not match the parent render key or route')
    with TemporaryDirectory(dir=work, prefix='published-ovrtx-') as tmp:
        still, meta = Path(tmp) / 'still.webp', Path(tmp) / 'still.json'
        shutil.copyfile(image, still)
        with Image.open(still) as frame:
            size = list(frame.size)
        source = {'repo': 'UniEnvOrg/unienv-sim-asset-renders', 'path': (path / 'still.webp').as_posix(),
                  'revision': revision, 'sha256': record(still)['sha256']}
        write(meta, {'content_hash': key, 'renderer': route, 'physics': ROUTES[route], 'frames': 1,
                     'resolution': size, 'render_epoch': info['render_epoch'],
                     'motion_version': info['motion_version'], 'source': source})
        _check_still(still, meta, key, expected_route=route, source_required=True)
        shutil.copyfile(still, envelope / STILL)
        shutil.copyfile(meta, envelope / METADATA)
    return {name: record(envelope / name) for name in INPUTS}


def bind(render_store, envelope, sidecar, catalog, work, *, asset=None):
    prepare_usd_import()
    key = render_key(sidecar, catalog, work)
    expected = render_realization.expected(asset)
    glass = transmissive(asset)
    aligned = expected is not None or key in NATIVE_VISUAL_CORRECTIONS
    if aligned and expected is None:
        raise ValueError('Historical OVRTX still is held; the staged source does not prove native alignment')
    for route in (ROUTE,) if key in NATIVE_VISUAL_CORRECTIONS else ROUTES:
        folder = Path(render_store) / key / route
        epoch = (OVPHYSX_EPOCH if route == OVPHYSX_ROUTE else render_realization.STILL_EPOCH if aligned else '*')
        if key in NESTED_VISUAL_CORRECTIONS:
            if route != NESTED_VISUAL_CORRECTIONS[key]:
                continue
            epoch = nested_still(key, route)['render_epoch']
        if glass:
            epoch = TRANSMISSION_STILLS[route]['render_epoch']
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
                _check_still(target / Path(STILL).name, target / Path(METADATA).name, key, expected_route=route,
                             expected_visual=expected, source_required=True, expected_transmission=glass)
                for name in INPUTS:
                    shutil.copyfile(target / Path(name).name, envelope / name)
            return {name: record(envelope / name) for name in INPUTS}
    raise MissingStill(f'No OVRTX still in the render store for render key {key}')


def check_inputs(envelope, inputs):
    for name in INPUTS:
        path = envelope / name
        if (name not in inputs or path.parent.is_symlink() or not store._regular(path)
                or record(path) != inputs[name]):
            raise ValueError(f'Missing or changed bound OVRTX evidence: {name}')


def _staged_asset(envelope, sidecar):
    # Release already verifies the plain tree against the bound inventory. Most
    # packages are not candidates; do not import their asset just to read a still.
    manifest = sidecar.get('manifest') or {}
    specs = tuple(manifest.get('sources', {}).values())
    path = specs[0] if len(specs) == 1 else None
    if isinstance(path, dict):
        path = path.get('file')
    if (sidecar.get('parts') or manifest.get('composition') or not isinstance(path, str)
            or Path(path).suffix.lower() not in ('.usd', '.usda', '.usdc')):
        return None
    from unienv_sim.assets import Asset

    return Asset.load(envelope / 'tree')


def check(envelope, sidecar, inputs, catalog, *, reused_from=None):
    prepare_usd_import()
    check_inputs(envelope, inputs)
    with TemporaryDirectory(prefix='unienv-publish-render-') as tmp:
        if reused_from is not None:
            # A descriptive-only version binds its parent's still; the payload is identical.
            _, parent = catalog.locate(reused_from, Path(tmp), published=True)
            if parent.get('parity') != sidecar.get('parity'):
                raise ValueError("Reused G7 rows differ from the parent's published rows")
            sidecar = parent
        key = render_key(sidecar, catalog, Path(tmp))
        if 'alias' in sidecar.get('manifest', {}):
            tree, sidecar = catalog.alias_target(sidecar['parts']['alias'], sidecar['kind'], Path(tmp))
            source = tree.parent
        else:
            source = envelope
        asset = _staged_asset(source, sidecar)
        expected = render_realization.expected(asset)
    proof = _check_still(envelope / STILL, envelope / METADATA, key, expected_visual=expected, source_required=True,
                         expected_transmission=transmissive(asset) if asset is not None else None)
    if reused_from is None and proof != sidecar.get('ovrtx_still_reuse'):
        raise ValueError('OVRTX picture reuse differs from the published sidecar')
