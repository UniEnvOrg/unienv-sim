"""Render the committed schema snapshots; building docs never imports simulators."""
import json
from pathlib import Path
import sys

import mkdocs_gen_files

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
try:
    from _repo import ROOT, native_option_snapshots
finally:
    sys.path.pop(0)


def cell(value):
    return str(value).replace('\n', ' ').replace('|', '\\|')


def value(item):
    return '`' + cell(json.dumps(item, ensure_ascii=False)) + '`'


def describe(row):
    if 'anyOf' in row:
        return ' or '.join(describe(rule) for rule in row['anyOf'])
    if 'enum' in row:
        return ', '.join(value(v) for v in row['enum'])
    if row.get('type') == 'array':
        length = str(row['minItems']) if row.get('minItems') == row.get('maxItems') and 'minItems' in row else ''
        return f'array{f"[{length}]" if length else ""} of {describe(row.get("items", {}))}'
    return row.get('type', '—')


for source in native_option_snapshots():
    schema = json.loads(source.read_text(encoding='utf-8'))
    name = schema['backend']
    dest = f'backends/native-options/{name}.md'
    with mkdocs_gen_files.open(dest, 'w') as out:
        print(f'# `{name}` native options\n', file=out)
        print('Generated from ' + ', '.join(f'`{k} {v}`' for k, v in schema['versions'].items()) + '.', file=out)
        print('\nSee [Native simulator options](../../guides/native-options.md) for precedence and recording. '
              'Defaults can be overridden by the adapter or derived from the scene; the build report gives the actual values.', file=out)
        for role in ('physics', 'render'):
            for group, fields in schema.get(role, {}).items():
                print(f'\n## `{group}`\n\nSet in `SceneSpec.{role}.backends["{name}"]`.', file=out)
                print('\n| Field | Type / choices | Default | Range / aliases | Rebuild | Description |\n'
                      '| --- | --- | --- | --- | --- | --- |', file=out)
                for key, row in sorted(fields.items()):
                    detail = cell(row.get('description', ''))
                    if reason := row.get('reserved'):
                        detail = f'**Reserved.** {cell(reason)} {detail}'
                    elif reason := row.get('unsupported'):
                        detail = f'**Unsupported.** {cell(reason)} {detail}'
                    ranges = [f'{k} {value(row[k])}' for k in ('minimum', 'maximum', 'exclusiveMinimum', 'exclusiveMaximum') if k in row]
                    ranges.extend(f'{value(k)} → {value(v)}' for k, v in row.get('aliases', {}).items())
                    default = value(row['default']) if 'default' in row else '—'
                    print(f'| `{key}` | {describe(row)} | {default} | {", ".join(ranges) or "—"} | '
                          f'{"yes" if row["needs_rebuild"] else "no"} | {detail} |', file=out)
    mkdocs_gen_files.set_edit_path(dest, source.relative_to(ROOT))
