#!/usr/bin/env python3
"""Run a command with a hash-locked backend wheel set over a read-only floor.

Example: python scripts/backend_overlay.py --backend mjx --python /abs/floor/python \
    --directory /scratch/overlays -- python -m pytest -q tests
Use --wheel-dir for an offline wheelhouse. The caller handles GPU admission.
"""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tomllib

from _interpreters import python_path

MATRIX = Path(__file__).with_name('version_matrix.toml')


def wheel_sets():
    with MATRIX.open('rb') as stream:
        matrix = tomllib.load(stream)
    result = {}
    for profile in matrix.values():
        for name in profile['backends']:
            if name in result:
                raise ValueError(f'duplicate wheel set for {name}')
            result[name] = profile
    return result


def _verify(python, expected, env, site=None):
    # Check the effective launcher, not just what pip placed in the venv.
    check = '''
from importlib.metadata import distribution
import json, pathlib, sys
for name, expected in json.loads(sys.argv[1]).items():
    dist = distribution(name)
    if dist.version != expected:
        sys.exit(f'{name}: expected {expected}, found {dist.version}')
    if sys.argv[2] and pathlib.Path(dist.locate_file('')).resolve() != pathlib.Path(sys.argv[2]).resolve():
        sys.exit(f'{name} not loaded from the overlay')
'''
    subprocess.run([python, '-c', check, json.dumps(expected), site or ''], check=True, env=env, timeout=30)


def _launcher(path, python, site, *, top):
    # The RPC anchor inherits PYTHONPATH from the candidate, as do checkpoint
    # children. Remove only our own site and reinstate it only for the candidate.
    path.write_text(f'''#!/bin/bash
set -eu
site={shlex.quote(str(site))}
clean=()
IFS=: read -r -a paths <<< "${{PYTHONPATH:-}}"
for part in "${{paths[@]}}"; do
    if [[ -n "$part" && "$part" != "$site" ]]; then clean+=("$part"); fi
done
{'clean=("$site" "${clean[@]}")' if top else ''}
if (( ${{#clean[@]}} )); then
    export PYTHONPATH="$(IFS=:; echo "${{clean[*]}}")"
else
    unset PYTHONPATH
fi
exec {shlex.quote(str(python))} "$@"
''', encoding='utf-8')
    path.chmod(0o700)


def prepare(profile, directory, python, anchor, *, env, wheel_dir=None):
    """Return candidate and floor launchers; never install into either interpreter."""
    _verify(python, profile['floor'], env)
    key = json.dumps([str(python), str(anchor), profile], sort_keys=True).encode()
    digest = hashlib.sha256(key + Path(__file__).read_bytes()).hexdigest()[:20]
    root = directory.absolute() / digest
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    top, floor = root / 'run', root / 'anchor'
    site = root / 'site'
    wheels = profile['top']
    ready = root / 'READY'
    with (root / 'install.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not ready.exists():
            requirements = root / 'requirements.txt'
            requirements.write_text(''.join(f"{name}=={w['version']} --hash=sha256:{w['sha256']}\n"
                                            for name, w in wheels.items()), encoding='utf-8')
            venv = root / 'venv'
            subprocess.run([python, '-I', '-m', 'venv', '--system-site-packages', '--without-pip', venv],
                           env=env, check=True, timeout=90)
            source = ['--no-index', '--find-links', wheel_dir] if wheel_dir else ['--index-url', 'https://pypi.org/simple']
            subprocess.run([venv / 'bin/python', '-I', '-m', 'pip', '--isolated', '--disable-pip-version-check',
                            'install', '--target', site, '--upgrade', '--no-deps', '--only-binary=:all:',
                            '--no-compile', '--require-hashes', *source, '-r', requirements],
                           env=env, check=True, timeout=600, stdout=sys.stderr)
            _launcher(top, python, site, top=True)
            _launcher(floor, anchor, site, top=False)
        _verify(top, {name: w['version'] for name, w in wheels.items()}, env, site)
        # A separately configured CPU interpreter must still be the floor.
        # Reproduce the environment seen by a candidate's drift subprocess.
        if 'mujoco' in profile['floor']:
            inherited = os.pathsep.join((str(site), env.get('PYTHONPATH', '')))
            _verify(floor, {'mujoco': profile['floor']['mujoco']}, {**env, 'PYTHONPATH': inherited})
        if not ready.exists():
            ready.touch()
    return top, floor


def main():
    profiles = wheel_sets()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--backend', required=True, choices=sorted(profiles))
    parser.add_argument('--python', required=True, type=python_path)
    parser.add_argument('--directory', required=True, type=Path)
    parser.add_argument('--wheel-dir', type=Path)
    parser.add_argument('command', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ['--'] else args.command
    if not command:
        parser.error('supply a command after --')
    env = {**os.environ, 'PYTHONNOUSERSITE': '1', 'PYTHONDONTWRITEBYTECODE': '1'}
    top, _ = prepare(profiles[args.backend], args.directory, args.python, args.python, env=env, wheel_dir=args.wheel_dir)
    if command[0] in ('python', 'python3', str(args.python)):
        command = command[1:]
    else:
        command = ['-c', 'import os,sys; os.execvp(sys.argv[1], sys.argv[1:])', *command]
    os.execve(top, [top, *command], env)


if __name__ == '__main__':
    main()
