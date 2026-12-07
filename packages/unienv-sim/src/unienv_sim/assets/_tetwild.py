"""Opt-in fTetWild CLI (MPL-2.0), invoked as an isolated external process."""

from functools import lru_cache
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

from ._stat_cache import snapshot
from .ir import _file_hash


@lru_cache(maxsize=8)
def _identity(path, state):
    help_result = subprocess.run([path, '--help'], capture_output=True, text=True, timeout=10, check=True)
    text = help_result.stdout + help_result.stderr
    required = ('--input', '--output', '--not-sort-input', '--no-binary')
    if any(option not in text for option in required):
        raise ValueError('The configured fTetWild binary lacks the deterministic CLI switches')
    return str(path), _file_hash(Path(path)), '--max-threads' in text


def mesher():
    """Return the executable digest and available deterministic CLI options."""
    configured = os.environ.get('UNIENV_SIM_FTETWILD')
    executable = shutil.which(configured or 'FloatTetwild_bin')
    if executable is None:
        if configured:
            raise ValueError(f'UNIENV_SIM_FTETWILD is not executable: {configured!r}')
        return None
    path = Path(executable).resolve()
    state = snapshot(path)
    return _identity(str(path), tuple(state))


def _medit(path):
    """Read the ASCII MEDIT vertices and linear tetrahedra from fTetWild."""
    tokens = [token for line in path.read_text(encoding='ascii').splitlines()
              for token in line.partition('#')[0].split()]
    def section(name, width, dtype):
        at = tokens.index(name) + 1
        n = int(tokens[at]); end = at+1+n*width
        if n <= 0 or end > len(tokens):
            raise ValueError(f'Invalid fTetWild {name} section')
        return np.asarray(tokens[at+1:end], dtype=dtype).reshape(n, width)[:, :-1]
    if int(tokens[tokens.index('Dimension')+1]) != 3:
        raise ValueError('fTetWild did not write a 3D mesh')
    return section('Vertices', 4, float), section('Tetrahedra', 5, np.int64)-1


def generate(vertices, faces, engine):
    """Mesher accepts oriented triangles in normalized coordinates."""
    if engine is None:
        raise ValueError('Surface has no interior star center; install a deterministically seeded fTetWild (MPL-2.0), set '
                         'UNIENV_SIM_FTETWILD, or supply a tetrahedral NPZ instead')
    executable, _, threads = engine
    midpoint = (vertices.min(axis=0) + vertices.max(axis=0))*.5
    size = np.linalg.norm(np.ptp(vertices, axis=0))
    # Upstream's insertion shuffle uses std::random_device. Supply our own
    # fixed-seed permutation and bypass that shuffle; use one worker thread.
    faces = faces[np.random.default_rng(0).permutation(len(faces))]
    with TemporaryDirectory(prefix='unienv-tetwild-') as folder:
        here = Path(folder)
        source, output = here/'surface.obj', here/'volume.mesh'
        with source.open('w', encoding='ascii') as stream:
            np.savetxt(stream, (vertices-midpoint)/size, fmt='v %.17g %.17g %.17g')
            np.savetxt(stream, faces+1, fmt='f %d %d %d')
        command = [executable, '--input', str(source), '--output', str(output), '--not-sort-input',
                   '--no-binary', '--no-color', '--use-input-for-wn', '--manifold-surface', '--epsr', '0.0005']
        if threads:
            command += ['--max-threads', '1']
        def run():
            subprocess.run(command, cwd=folder, capture_output=True, text=True, timeout=240, check=True,
                           env={**os.environ, 'OMP_NUM_THREADS': '1'})
            v, t = _medit(output)
            output.unlink()
            if not np.isfinite(v).all() or np.any(t < 0) or np.any(t >= len(v)):
                raise ValueError('fTetWild output contains non-finite vertices or invalid tetrahedron indices')
            order = np.lexsort(v.T[::-1])
            inv = np.argsort(order)
            t = np.sort(inv[t], axis=1)
            return v[order], t[np.lexsort(t.T[::-1])]

        try:
            v, t = run()
            again_v, again_t = run()
        except (OSError, subprocess.SubprocessError, ValueError) as exc:
            text = getattr(exc, 'stderr', None) or getattr(exc, 'stdout', None) or ''
            if isinstance(text, bytes):
                text = text.decode(errors='replace')
            raise ValueError(f'fTetWild did not produce a valid tetrahedral volume: {exc}\n{text[-4096:]}') from exc
        if not np.array_equal(v, again_v) or not np.array_equal(t, again_t):
            raise ValueError('fTetWild does not reproduce this topology: use a build with fixed-seed Geogram '
                             'shuffling (see the deformable-volume guide), or supply tetrahedral NPZ data')
    return v * size + midpoint, t
