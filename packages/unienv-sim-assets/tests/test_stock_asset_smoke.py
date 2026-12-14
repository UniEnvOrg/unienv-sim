"""Offline CPU proof of the PR smoke contract, using the actual publisher."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from unittest.mock import patch

import pytest
from unienv_sim_assets.publish.catalog import Catalog
from unienv_sim_assets.publish.common import LOCK
from unienv_sim_assets.publish.stage import stage

source = Path(__file__).resolve().parents[3] / 'scripts/stock_asset_smoke.py'
module = spec_from_file_location('stock_asset_smoke', source)
smoke = module_from_spec(module)
module.loader.exec_module(smoke)

HAND = 'robots/parts/eefs/test'


def _fixture(library, file_source, pad='finger'):
    author = library / HAND
    author.mkdir(parents=True)
    (author / 'package.toml').write_text(f'''id = "{HAND}"
kind = "eef"
[files]
"model.xml" = "{file_source}"
[sources]
"*" = "model.xml"
[licenses]
"**" = "MIT"
[frame]
mount_face = "mount_face"
pads = ["{pad}"]
[interface]
role = "eef"
frames = {{ mount_face = {{ link = "base" }}, mount = {{ link = "base" }}, tcp = {{ link = "finger" }} }}
''')
    return author


XML = '''<mujoco><worldbody><body name="base"><geom size=".02"/>
 <body name="finger" pos=".1 0 0"><joint name="finger_joint" axis="0 0 1"/>
 <geom type="box" size=".04 .02 .01" pos=".02 0 0"/>
 </body></body></worldbody><keyframe><key name="home" qpos=".2"/></keyframe></mujoco>'''


@pytest.fixture
def empty(tmp_path, monkeypatch):
    monkeypatch.setenv('UNIENV_SIM_ASSETS_POLICY', 'public-only')
    monkeypatch.setenv('UNIENV_SIM_CACHE', str(tmp_path / 'cache'))
    return 'dir://' + str(tmp_path / 'public')


def test_missing_exact_archive_is_unsupported_not_a_pass(tmp_path, empty, capsys):
    library, intake = tmp_path / 'library', tmp_path / 'private'
    _fixture(library, 'intake:model.xml')
    intake.mkdir()
    (intake / 'model.xml').write_text(XML)
    stage([HAND], library=library, intake=intake, out=tmp_path / 'preflight', catalog=Catalog('public', empty))
    work = tmp_path / 'smoke'
    work.mkdir()
    # Even readable private bytes on this machine must not be treated as CI inputs.
    assert smoke.smoke([HAND], library, work, Catalog('public', empty)) == 0
    out = capsys.readouterr().out
    assert f'UNSUPPORTED {HAND}' in out and 'no published archive' in out and 'PASS' not in out
    assert not (work / 'stage').exists()


@pytest.mark.parametrize('mode', ['pass', 'missing_pad', 'stale_lock'])
def test_stock_lock_and_native_landmarks(tmp_path, empty, mode, capsys):
    pytest.importorskip('mujoco')
    from unienv_sim.plugins import backends

    if 'mujoco' not in backends():
        pytest.skip('MuJoCo backend spec not installed')
    library = tmp_path / 'library'
    author = _fixture(library, 'repo:model.xml', pad='missing' if mode == 'missing_pad' else 'finger')
    model = author / 'model.xml'
    model.write_text(XML)
    stage([HAND], library=library, intake=None, out=tmp_path / 'preflight', catalog=Catalog('public', empty))
    original = (author / LOCK).read_bytes()
    if mode == 'stale_lock':
        model.write_text(XML.replace('.04 .02 .01', '.06 .02 .01'))
    work = tmp_path / 'smoke'
    work.mkdir()
    scratch = work / 'library'
    paths = [author / name for name in ('package.toml', LOCK, 'model.xml')]
    smoke._checkout_copy(paths, library, scratch)
    if mode == 'pass':
        assert smoke.smoke([HAND], scratch, work, Catalog('public', empty)) == 1
        assert f'PASS {HAND}: pins verified; home=home' in capsys.readouterr().out
    else:
        message = 'no loaded MuJoCo body' if mode == 'missing_pad' else 'differs from the committed package lock'
        with pytest.raises(ValueError, match=message):
            smoke.smoke([HAND], scratch, work, Catalog('public', empty))
        assert 'PASS' not in capsys.readouterr().out
    assert (author / LOCK).read_bytes() == original


@patch.dict('os.environ')  # The CLI sets public-only policy, token handling and a temporary cache.
def test_doc_only_diff_and_unexercised_native_check_are_not_success(tmp_path, monkeypatch, capsys):
    from subprocess import check_call, check_output

    monkeypatch.chdir(tmp_path)
    check_call(['git', 'init', '-q'])
    library = Path('library')
    author = _fixture(library, 'repo:model.xml')
    (library / 'README.md').write_text('Original documentation')
    check_call(['git', 'add', 'library'])
    commit = ['git', '-c', 'user.name=Test', '-c', 'user.email=test@example.com', 'commit', '-qam']
    check_call([*commit, 'Base'])
    base = check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
    (library / 'README.md').write_text('Updated documentation')
    check_call([*commit, 'Docs only'])
    monkeypatch.setattr('sys.argv', ['stock_asset_smoke.py', '--base', base])
    assert smoke.main() == smoke.NO_NATIVE_CHECKS
    assert 'NO NATIVE COVERAGE' in capsys.readouterr().out
    for file in ('NOTICE.md', 'LICENSE.rst'):
        (author / file).write_text('Package input, not excluded by its extension')
    check_call(['git', 'add', 'library'])
    check_call([*commit, 'Package notices changed'])
    assert smoke.changed(base, library, smoke.tracked_files(library)) == [HAND]
    monkeypatch.setattr(smoke, 'smoke', lambda *args: 0)
    old_cwd = Path.cwd()
    try:
        assert smoke.main() == smoke.NO_NATIVE_CHECKS
    finally:
        monkeypatch.chdir(old_cwd)
    assert 'all changed packages were unsupported' in capsys.readouterr().out


@pytest.mark.parametrize('mode', ['intake', 'part_pin', 'local_part'])
def test_published_version_conflict_fails_instead_of_unsupported(tmp_path, empty, capsys, mode):
    from unienv_sim_assets.publish.common import REPOS, write
    from unienv_sim_assets.store import read_json

    library, intake = tmp_path / 'library', tmp_path / 'private'
    hand = _fixture(library, 'intake:model.xml')
    intake.mkdir()
    (intake / 'model.xml').write_text(XML)
    staged = tmp_path / 'preflight'
    stage([HAND], library=library, intake=intake, out=staged, catalog=Catalog('public', empty))
    actual = read_json(hand / LOCK)['digest']
    conflict = 'sha256:' + 'b' * 64
    index = Path(empty.removeprefix('dir://'))
    index.mkdir()
    write(index / 'index.json', {'schema': 1, 'tier': 'public', 'packages': {
        HAND: {'0.1.0': {'digest': actual if mode == 'local_part' else conflict}},
    }})
    package = HAND
    if mode != 'intake':
        package = 'robots/assembled/test'
        assembly = library / package
        assembly.mkdir(parents=True)
        (assembly / 'package.toml').write_text(f'id = "{package}"\nkind = "assembled"\n[licenses]\n"**" = "MIT"\n')
        from unienv_sim_assets.spec import package_digest

        write(assembly / LOCK, {'files': {}, 'external': {}, 'digest': package_digest({}),
                                'parts': {'hand': f'hf://{REPOS["public"]}/{HAND}@0.1.0#{actual}'}})
        if mode == 'local_part':
            lock = read_json(hand / LOCK)
            write(hand / LOCK, {**lock, 'digest': conflict})
    work = tmp_path / 'smoke'
    work.mkdir()
    with pytest.raises(ValueError, match='immutable'):
        smoke.smoke([package], library, work, Catalog('public', empty))
    assert 'UNSUPPORTED' not in capsys.readouterr().out
