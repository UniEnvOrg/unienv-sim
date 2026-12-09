#!/usr/bin/env python3
"""Prepare exact source lists and conservative PhysX shape groups from a sweep."""
import argparse
from collections import Counter, defaultdict
from dataclasses import asdict
from functools import cache
import json
from pathlib import Path

CHECKS = {'collision_geometry.volume', 'collision_geometry.signed_distance'}
BACKENDS = ('mujoco', 'mjwarp', 'genesis', 'isaaclab', 'isaaclab-newton', 'mjx')


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'))


@cache
def _mesh_content(path):
    # Mesh side-file bytes can affect the cooker (e.g. external glTF buffers).
    import os
    from unienv_sim.assets._resources import resource_files
    from unienv_sim.assets.ir import file_hash

    return tuple((os.path.relpath(name, path.parent) if name != path else '<mesh>',
                  file_hash(resolved) if resolved.is_file() else None)
                 for name, resolved in sorted(resource_files(path).items()))


def _shape_groups(rows):
    from unienv_sim import Asset
    from unienv_sim.assets._resources import resolve
    from unienv_sim.assets.ir import Mesh

    groups = defaultdict(list)
    for row in rows:
        findings = [i for i in row['items'] if i['status'] == 'failed' and i['check'] in CHECKS]
        if not findings:
            continue
        path = row['source']
        evidence = row['evidence']
        repx = evidence['physx_repx']
        source = evidence['asset_selection']['isaaclab:physics']
        asset = Asset.load(path)
        slots = {f'{link.name}/{geom.name}': (link.name, slot, geom)
                 for link in asset.ir.links for slot, geom in enumerate(link.collisions)}
        for item in findings:
            link, slot, geom = slots[item['subject']]
            loaded = [g for g in repx['shapes'].get(link, ()) if g['canonical_slot'] == slot]
            lookup = loaded[0] if len(loaded) == 1 else None
            key = None
            if isinstance(geom.geometry, Mesh) and lookup is not None and not source['native']:
                params = asdict(geom.geometry)
                params['file_format'] = Path(params.pop('path')).suffix.lower()
                params['content'] = _mesh_content(resolve(asset.ir, geom.geometry.path))
                key = dict(mesh=params, approximation=geom.mesh_approximation or 'convex_hull',
                           source_target=source['target'], mesh_import=(source.get('source') or {}).get('mesh'),
                           local_pose=asdict(geom.origin), cooked_type=lookup['type'], cooked_vertices=lookup['cooked_vertex_count'],
                           repx_version=repx['repx_version'])
            # Unknown ownership or a native override is never grouped on name.
            if key is None:
                key = dict(unshared={'source': path, 'subject': item['subject']})
            groups[_json(key)].append(dict(source=path, subject=item['subject'], slot=slot, link=link,
                                           native_shape=lookup, check=item['check'], expected=item['expected'],
                                           actual=item['actual'], tolerance=item['tolerance']))
    result = []
    for key, members in sorted(groups.items()):
        # Experiment on the lexically first real affected pair, not a newly
        # synthesized asset. This is a diagnostic, never parity for any member.
        lead = min(members, key=lambda m: (m['source'], m['subject']))
        result.append(dict(key=json.loads(key), representative={k: lead[k] for k in ('source', 'subject', 'slot', 'link')},
                           members=members))
    return result


def _reasons(backend, row):
    reasons = set()
    for item in row['items']:
        cause, check = item['cause'], item['check']
        if backend == 'isaaclab' and item['status'] == 'unavailable' and 'consumed this host' in (item.get('detail') or ''):
            reasons.add('terminal_repx_surrogate')
        if item['status'] == 'failed' and cause == 'unexplained' and (check in CHECKS or check == 'actuator_response'):
            reasons.add(check)
        if item['status'] == 'approximated' and check == 'actuator_response':
            reasons.add('previous_actuator_intervention')
        if check == 'actuator_response' and item['status'] == 'unavailable' and cause in {
                'oracle_contact_at_all_poses', 'oracle_perturbed_contact', 'oracle_no_interior_command',
                'oracle_pinned_build_unavailable', 'oracle_signal_below_resolution'}:
            reasons.add('updated_probe_coverage')
    if row.get('evidence', {}).get('actuator_probe_pin'):
        reasons.add('independent_pin_verification')
    return reasons


def plan(old, commit, *, accept_running=False):
    import subprocess

    if not accept_running:
        root = Path(subprocess.check_output(['git', 'rev-parse', '--show-toplevel'], text=True).strip())
        if subprocess.check_output(['git', '-C', str(root), 'status', '--porcelain'], text=True).strip():
            raise ValueError('New sweep plan must come from a clean checkout')
        if subprocess.check_output(['git', '-C', str(root), 'rev-parse', 'HEAD'], text=True).strip() != commit:
            raise ValueError('New sweep plan does not match the clean audit checkout')
    reports = json.loads((old / 'plan.json').read_text())
    historical = reports['commit']
    expected = set(reports['inputs'])
    if historical == commit:
        raise ValueError('Expected a new revision for the follow-up')
    output = {'historical_revision': historical, 'target_revision': commit, 'selection_only': True, 'backends': {}}
    for backend in BACKENDS:
        data = json.loads((old / f'{backend}.json').read_text())
        rows = data['reports']
        if (data['audit_commit'] != historical or any(r['audit_commit'] != historical for r in rows)
                or len(rows) != len({r['source'] for r in rows}) or any(r['backend'] != backend for r in rows)):
            raise ValueError(f'{backend}: prior evidence has conflicting revisions or rows')
        actual = {r['source'] for r in rows}
        if not (actual <= expected if accept_running else actual == expected):
            raise ValueError(f'{backend}: old sweep is incomplete or did not use its declared source set')
        result = output['backends'][backend] = {'historical_rows': len(rows), 'sources': {}}
        for row in rows:
            if reasons := _reasons(backend, row):
                result['sources'][row['source']] = sorted(reasons)
        result['reasons'] = dict(Counter(x for reasons in result['sources'].values() for x in reasons))
        if backend == 'isaaclab':
            result['geometry_groups'] = _shape_groups(rows)
    return output


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('historical', type=Path)
    cli.add_argument('--target-revision', required=True)
    cli.add_argument('--out', type=Path, required=True)
    args = cli.parse_args()
    payload = plan(args.historical, args.target_revision)
    with args.out.open('x') as stream:
        json.dump(payload, stream, indent=2, allow_nan=False)
