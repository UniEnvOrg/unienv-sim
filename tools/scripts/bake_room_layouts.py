#!/usr/bin/env python3
"""Convert a legacy baked room JSON to an S5 authoring recipe (no simulator).

Legacy poses already use the room frame and radians. The mapping explicitly
identifies separately imported and licensed shell / fixture packages; no
legacy geometry is loaded, copied, or licensed by this tool.
"""
import argparse
import json
from pathlib import Path
import re

from unienv_sim_assets.layout import decode_layout, layout_document


def bake(legacy, mapping, receptacles):
    shell_id = legacy.get('shell_id')
    # A legacy procedural room has no shell ID. Supply the reusable shell
    # explicitly, rather than synthesizing different geometry at load time.
    shell_key = shell_id if shell_id is not None else 'procedural'
    fixtures = {}
    for index, item in enumerate(legacy.get('furniture', ())):
        name = re.sub(r'[^A-Za-z0-9_.-]', '_', item['object_id'])
        name = f'fixture_{index}_{name}'
        source = f"{item['source']}/{item['object_id']}"
        # A mapped standing quaternion handles legacy assets not already Z-up.
        # Bake it explicitly rather than introducing source-specific runtime code.
        entry = mapping['fixtures'][source]
        data = {'ref': entry} if isinstance(entry, str) else entry
        pose = {'position': item['pos']}
        if 'quat' in data:
            pose['quat'] = data['quat']
        fixtures[name] = {'ref': data['ref'], 'pose': pose, 'yaw': item.get('yaw', 0.),
                          'initial_open': item.get('initial_open', {})}
    shell = mapping['shells'][shell_key]
    result = {'version': 1, 'shell': {'ref': shell} if isinstance(shell, str) else shell,
              'fixtures': fixtures, 'receptacles': receptacles}
    decode_layout(result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('legacy', type=Path, help='legacy baked room JSON')
    parser.add_argument('mapping', type=Path, help='shell and fixture ID → package-ref mapping JSON')
    parser.add_argument('output', type=Path, help='authoring layout.json (use a new output path)')
    parser.add_argument('--receptacles', type=Path, help='authored receptacle table JSON')
    args = parser.parse_args()
    try:
        result = bake(layout_document(args.legacy), layout_document(args.mapping),
                      layout_document(args.receptacles) if args.receptacles else {})
        with args.output.open('x', encoding='utf-8') as file:
            json.dump(result, file, indent=2, sort_keys=True, allow_nan=False)
            file.write('\n')
    except (OSError, KeyError, TypeError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
