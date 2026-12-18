"""Generate layouts offline by default. Explicitly opt into priming a local store."""

import argparse
import json
from dataclasses import replace
from pathlib import Path
from time import sleep

from unienv_sim_assets import resolve

from .catalog import RoomCatalog, canonical
from .programs import PROGRAMS
from .room import room
from .workstation import WorkstationSpec


def main(argv=None):
    parser = argparse.ArgumentParser(prog='unienv-sim-procgen')
    cmd = parser.add_subparsers(required=True).add_parser('room')
    cmd.add_argument('program', choices=PROGRAMS)
    cmd.add_argument('--index', required=True, type=Path, help='pinned public index.json')
    cmd.add_argument('--cache', type=Path, required=True, help='placement index cache directory')
    cmd.add_argument('--ids', type=Path, help='JSON array of selected placement package IDs')
    cmd.add_argument('--workstation', type=Path, help='optional WorkstationSpec JSON')
    cmd.add_argument('--fetch', action='store_true', help='allow paced downloads for missing packages')
    cmd.add_argument('--seed', type=int, required=True)
    cmd.add_argument('--out', type=Path, required=True)
    args = parser.parse_args(argv)
    program = PROGRAMS[args.program]
    if args.workstation:
        program = replace(program, workstation=WorkstationSpec.from_dict(json.loads(args.workstation.read_text())))
    index = json.loads(args.index.read_text())
    ids = (
        json.loads(args.ids.read_text())
        if args.ids
        else [k for k in index['packages'] if k.startswith(('objects/abo/', 'fixtures/molmospaces/'))]
    )
    from .catalog import ANNOTATIONS

    if not args.ids:
        ids.extend(k for k in ANNOTATIONS if k in index['packages'])
    ids.extend(k for k in index['packages'] if k.startswith(('material/', 'hdri/')))
    catalog = RoomCatalog.build(index, args.cache, ids=ids, offline=not args.fetch)
    if args.fetch:
        for key in sorted(
            {'material/' + s for s in program.floors + program.walls + program.ceilings}
            | {'hdri/' + s for s in program.sky}
        ):
            sleep(2.0)
            resolve(catalog.media[key])
    args.out.write_text(canonical(room(program, catalog, args.seed)) + '\n')


if __name__ == '__main__':
    main()
