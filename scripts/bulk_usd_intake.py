#!/usr/bin/env python3
"""Prepare bulk THOR, Warehouse or ArtVIP packages, without staging or publishing.

--ids is a text file of source IDs, one per line. Use a scratch --out:
its library/ and intake/ are the corresponding inputs to `stage`. Initial
language is category-derived. For release, supply --reviews JSON keyed by
lowercase source ID with {"annotation": "...", "reviewed": "YYYY-MM-DD"}.
Re-run into a fresh output after review; retain the pin ledgers in the
library alongside the recipes. --pins selects one external cumulative
ledger instead (for a single collection). Never run concurrent writers on
the same ledger. ArtVIP bulk publication requires separate licence approval.
Set UNIENV_COACD_CACHE to a trusted scratch directory outside Git and
package trees to reuse identical decompositions (off by default).
"""
import argparse
from datetime import date
import json
import math
from pathlib import Path
import re
from shutil import copyfile
from tempfile import TemporaryDirectory
import tomllib
from urllib.error import URLError

from unienv_sim.assets import _intake_coacd
from unienv_sim.assets.convert import AssetError
from _bulk_artvip import reflected_sites
from _bulk_usd_sources import ArtVIP, Pins, Thor
from _bulk_usd_wrapper import normalize
from _bulk_warehouse import Warehouse, WarehouseSource, REPO, package_name

HERE = Path(__file__).resolve().parent
LIBRARY = HERE.parent / 'library'
ADAPTERS = {'molmospaces': Thor, 'artvip': ArtVIP, 'warehouse': Warehouse}


def thor_family(name, categories):
    key = name.removeprefix('robothor_')
    for family in sorted(categories, key=len, reverse=True):
        if re.fullmatch(re.escape(family) + r'(?:_.*|\d+)?', key):
            return family
    raise ValueError(f'Unknown THOR family: {name}')


def _toml(path, identity, sections):
    # These flat tables contain only scalars and string arrays. JSON string
    # escapes (UTF-8, no surrogate escapes) also work in TOML basic strings.
    def encode(value):
        return json.dumps(value, ensure_ascii=False, allow_nan=False)

    lines = [f'{key} = {encode(val)}' for key, val in identity.items()]
    for section, values in sections.items():
        lines.extend(['', f'[{section}]'])
        for key, val in values.items():
            label = key if re.fullmatch('[A-Za-z0-9_-]+', key) else encode(key)
            lines.append(f'{label} = {encode(val)}')
    text = '\n'.join(lines) + '\n'
    tomllib.loads(text)
    path.write_text(text, encoding='utf-8')


def author(directory, package, name, family, category, source, frame, review, *, report=None):
    kind, collection, slug = package.split('/')
    if isinstance(source, WarehouseSource):
        collection = 'warehouse'
    thor = collection == 'molmospaces'
    up = frame.get('up', 'Y' if thor else 'Z')
    yaw = float(frame.get('yaw', 0))
    if not math.isfinite(yaw) or up not in ('Y', 'Z'):
        raise ValueError('Invalid frame correction')
    edits, physics = normalize(source.root, directory / 'asset.usda', category, thor=thor, up=up, yaw=yaw,
                               mdl_assets=source.mdl_assets, report=report, artvip_id=slug,
                               warehouse=source if collection == 'warehouse' else None)
    origins = edits.pop('mdl_preview_from', {})
    renamed = edits.pop('renamed_joints', {})
    mass_method = 'shell' if category['shell'] else 'solid'
    physics.update(author='UniEnv', mass_basis=f"bulk estimate: {mass_method} {category['material']}, "
                   f"clamped to {family} range {category['mass_kg_range']} kg")
    notices = ['NOTICE']
    if thor:
        repo = 'allenai/molmospaces'
        license_id = 'CC-BY-4.0'
        text = (f'MolmoSpaces THOR {name}. Model(s) by the Allen Institute for AI (Ai2), CC BY 4.0. '
                'Converter filesystem metadata removed. ')
        terms = 'https://creativecommons.org/licenses/by/4.0/legalcode.en'
    elif collection == 'warehouse':
        repo = REPO
        license_id = 'CC-BY-4.0'
        terms = 'https://creativecommons.org/licenses/by/4.0/legalcode.en'
        text = ('NVIDIA Physical AI SimReady Warehouse OpenUSD Dataset, NVIDIA Corporation, CC BY 4.0. '
                'UniEnv authored a standing wrapper, inertia and dry contact. ')
        if edits['source_meters_per_unit'] == .01:
            text += 'Units normalised to metres in the wrapper (0.01 scale); source layers unchanged by unit conversion. '
        if source.scale != 1.:
            extent = edits['source_longest_side_m']
            text += (f'Source authored at {1 / source.scale:g}× real size ({extent:.3g} m longest side); '
                     f'scaled {source.scale:g} in the wrapper. ')
            edits['source_scale_correction'] = source.scale
        if kind == 'objects':
            text += 'Enabled rigid body dynamics. '
        if physics.get('source_mass_used'):
            physics['mass_basis'] = 'Warehouse CSV, screened against summed convex hull volume'
            text += 'CSV mass. '
        else:
            text += 'Estimated mass. '
        if edits.get('backed_planar_colliders'):
            text += 'Planar decal collider disabled; backing panel collider retained. '
        if source.removed:
            text += ('Source physics material references an online library not covered by the dataset; '
                     'default contact material used. ')
            edits['removed_physics_references'] = [f'{p[1:]}: {url}' for p, url in source.removed.items()]
        edits['layer_sha256'] = source.hashes
        if source.scripts:
            text += 'Omniverse scripting properties removed. '
        if source.mdl_paths:
            if not edits.get('blocked_mdl_outputs') and not edits.get('deactivated_mdl_materials'):
                raise ValueError('mdl-only: no material fallback')
            edits['mdl_paths_removed'] = source.mdl_paths
            text += 'MDL references removed; materials approximated by UsdPreviewSurface. '
        if source.atlas:
            text += source.atlas + ' '
    else:
        repo = 'X-Humanoid/ArtVIP'
        license_id = 'Apache-2.0'
        text = (f'ArtVIP {name}, X-Humanoid (Beijing Innovation Center of Humanoid Robotics). '
                'Dataset card: Apache-2.0. ')
        if source.scripts:
            text += 'Omniverse scripting properties removed. '
        if source.mdl_paths:
            if not edits.get('blocked_mdl_outputs') and not edits.get('deactivated_mdl_materials'):
                raise ValueError('mdl-only: no material fallback')
            edits['mdl_paths_removed'] = source.mdl_paths
            text += 'MDL references removed in favor of UsdPreviewSurface. '
        if origins:
            inputs = sum(v == 'omnipbr-inputs' for v in origins.values())
            defaults = sum(v == 'omniglass-defaults' for v in origins.values())
            presets = len(origins) - inputs - defaults
            extra = f', {defaults} from OmniGlass defaults' if defaults else ''
            text += (f'MDL materials approximated by UsdPreviewSurface ({inputs} from authored OmniPBR/OmniGlass '
                     f'inputs, {presets} from a UniEnv preset table{extra}). ')
        copyfile(LIBRARY / 'fixtures/artvip/cabinet_4/LICENSE', directory / 'LICENSE')
        notices.append('LICENSE')
        terms = 'See LICENSE.'
    if unused := edits.get('deactivated_mdl_materials'):
        text += f'{len(unused)} unbound source MDL materials deactivated (unused by any geometry). '
    if collection != 'warehouse':
        text += ('UniEnv authored a standing wrapper, normalized passive joints and estimated link masses, '
                 'inertia and dry contact. ')
    if collection != 'warehouse' and edits.get('backed_planar_colliders'):
        text += 'Planar decal collider disabled; backing panel collider retained. '
    if renamed:
        text += 'Wrapper edits: duplicate joint names made unique. '
    for note in edits.get('joint_limit_corrections', []):
        text += note + '. '
    for note in edits.get('assembly_notes', []):
        text += note.rstrip('.') + '. '
    if 'disabled_colliders' in edits:
        text += 'Original visual geometry retained. ' + physics['collision_basis'] + '.'
    else:
        text += ('Original visual and remaining collider geometry retained.' if edits.get('backed_planar_colliders')
                 else 'Original visual and collider geometry retained.')
    if physics.get('inertia_notes'):
        text += ' ' + '; '.join(physics['inertia_notes']) + '.'
    (directory / 'NOTICE').write_text(f'{text}\nSource: {source.url}\n{terms}\n', encoding='utf-8')
    files = {f: 'repo:' + f for f in ['asset.usda', *notices]}
    for file in sorted(source.root.parent.rglob('*')):
        if file.is_file():
            rel = file.relative_to(directory).as_posix()
            files[rel] = f'intake:{package}/{rel}'
    revision = ADAPTERS[collection].revision
    attribution = dict(text=text, source=source.url, source_id=name, notices=notices,
                       license_source=f'https://huggingface.co/datasets/{repo}/blob/{revision}/README.md',
                       modified=['asset.usda', *source.modified], scripts_removed=source.scripts,
                       original_sha256=source.original_sha256, **edits)
    if source.modified_sha256:
        attribution['original_layer_sha256'] = source.modified_sha256
    noun = source.noun if isinstance(source, WarehouseSource) and source.noun else category['noun']
    annotations = [noun]
    provenance = dict(source='category', basis=f'{collection}: {family}')
    if review is not None:
        annotation = review['annotation'].strip()
        if not annotation:
            raise ValueError('Missing visual review annotation')
        annotations.append(annotation)
        provenance = dict(source='visual-review', reviewed=date.fromisoformat(review['reviewed']).isoformat(),
                          basis=annotation)
    _toml(directory / 'package.toml', dict(id=package, version='0.1.0', kind=kind[:-1]), {
        'sources': {'*': 'asset.usda'}, 'frame': dict(up='+z', front='+x', origin='base'),
        'files': files, 'licenses': {'**': license_id}, 'attribution': attribution,
        **({'attribution.mdl_preview_from': origins} if origins else {}),
        **({'attribution.renamed_joints': renamed} if renamed else {}),
        'attribution.physics': physics, 'metadata': dict(noun=noun, language_annotations=annotations),
        'metadata.language_provenance': provenance,
    })
    result = {k: v for k, v in (('mdl_preview_from', origins), ('renamed_joints', renamed)) if v}
    result.update((key, value) for key, value in edits.items()
                  if key.startswith('slab_') or key in ('articulation_root', 'joint_anchor_corrections',
                                                         'joint_limit_corrections', 'assembly_notes'))
    return result


def prepare(collection, ids, out, pins=None, reviews=None, *, mirror=None):
    if mirror and collection != 'warehouse':
        raise ValueError('--mirror is Warehouse only')
    adapter = Warehouse(mirror) if collection == 'warehouse' else ADAPTERS[collection]()
    categories = tomllib.loads((HERE / '_bulk_categories.toml').read_text())[collection]
    frames = tomllib.loads((HERE / '_bulk_yaw.toml').read_text())[collection]
    ids = list(ids)
    names = [item.lower() for item in ids]
    if (not names or any(not re.fullmatch('[a-z][a-z0-9_-]*', name) for name in names) or
            len({name.replace('-', '_') for name in names}) != len(names)):
        raise ValueError('Missing, invalid or duplicate package name')
    out = out.resolve()
    _intake_coacd.check_directory(out / 'library', out / 'intake')
    out.mkdir(exist_ok=True, parents=True)
    report, ledgers = {}, {}
    for raw_name, name in zip(ids, names):
        row = report[name] = {}
        try:
            family = (thor_family(name, categories) if collection == 'molmospaces' else adapter.entry(name)[0])
            category = categories[family]
            warehouse = collection == 'warehouse'
            group = Path(category['kind'] + 's') / ('simready' if warehouse else collection)
            slug = package_name(name, LIBRARY) if warehouse else name.replace('-', '_')
            package = (group / slug).as_posix()
            target = out / 'library' / package
            intake = out / 'intake' / package
            if target.exists() or intake.exists():
                raise FileExistsError(package)
            rel = group / '_bulk_pins.json'
            pin_path = pins or out / 'library' / rel
            if pin_path not in ledgers:
                ledgers[pin_path] = Pins(pin_path, adapter.revision)
            ledger = ledgers[pin_path]
            ledger.load(LIBRARY / rel)
            with TemporaryDirectory(dir=out) as tmp:
                directory = Path(tmp)
                source = adapter.fetch(name, directory / 'source', ledger)
                ledger.save()
                if collection == 'artvip':
                    from pxr import Usd
                    row['reflected_sites'] = reflected_sites(Usd.Stage.Open(str(source.root)))
                row.update(author(directory, package, raw_name, family, category, source, frames.get(name, {}),
                                  reviews[name] if reviews is not None else None, report=row))
                target.parent.mkdir(parents=True, exist_ok=True)
                intake.mkdir(parents=True)
                (directory / 'source').rename(intake / 'source')
                directory.rename(target)
            row.update(package=package, family=family)
        except URLError as exc:
            # Never log redirects (signed URLs).
            row.update(hold=f'fetch: {type(exc).__name__}')
        except (AssetError, ValueError, KeyError, RuntimeError, OSError) as exc:
            row.update(hold=f'{type(exc).__name__}: {exc}')
        print(name, report[name], flush=True)
    (out / f'{collection}-intake.json').write_text(json.dumps(report, indent=2) + '\n')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--collection', required=True, choices=ADAPTERS)
    parser.add_argument('--ids', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--pins', type=Path)
    parser.add_argument('--reviews', type=Path)
    parser.add_argument('--mirror', type=Path, help='Local Warehouse snapshot at the pinned revision')
    args = parser.parse_args()
    report = prepare(args.collection, args.ids.read_text().split(), args.out, args.pins,
                     json.loads(args.reviews.read_text()) if args.reviews else None, mirror=args.mirror)
    if any('hold' in row for row in report.values()):
        raise SystemExit('One or more items held; see intake report')


if __name__ == '__main__':
    main()
