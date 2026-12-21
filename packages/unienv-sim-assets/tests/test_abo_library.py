"""Keep listing text out of the public ABO library without any network I/O."""
from pathlib import Path

try:
    import tomllib
except ImportError:  # Python 3.10
    import tomli as tomllib

from unienv_sim_assets.abo_labels import lint_abo_labels


def test_public_abo_labels():
    root = Path(__file__).resolve().parents[3] / 'library/objects/abo'
    specs = sorted(root.glob('*/package.toml'))
    assert specs, f'Missing ABO library at {root}'
    invalid = []
    for spec in specs:
        if spec.parent.name == 'b00x4sccfg':
            continue  # Only in the gated non-commercial repo, outside public ABO.
        with spec.open('rb') as f:
            metadata = tomllib.load(f).get('metadata', {})
        if errors := lint_abo_labels(metadata):
            invalid.append(f"{spec.parent.name}: {', '.join(errors)}")
    assert not invalid, f'{len(invalid)} invalid ABO packages; first ten:\n' + '\n'.join(invalid[:10])
