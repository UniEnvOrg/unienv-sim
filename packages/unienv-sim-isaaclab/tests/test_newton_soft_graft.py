"""CPU-only G7: real MJCF sources and checked USD stages; replay the solver readback."""
import json
from hashlib import sha256
from types import SimpleNamespace

import numpy as np
import pytest


def _package(tmp_path, monkeypatch, generated, *, direct=False, tuned=True):
    from unienv_sim import Asset
    from unienv_sim.assets.ir import file_hash
    from unienv_sim.assets.manifest import ResolvedAssetSource

    pins = {}
    monkeypatch.setattr('unienv_sim.assets.asset._resolve_ref', lambda uri, *_: pins[uri])
    monkeypatch.setenv('UNIENV_SIM_CACHE', str(tmp_path / 'cache'))

    def package(slot, source):
        folder = tmp_path / slot
        folder.mkdir()
        recipe = isinstance(source, dict)
        path = folder / ('composition.json' if recipe else 'model.xml')
        path.write_text(json.dumps(source) if recipe else source)
        manifest = {'composition': path.name} if recipe else {'sources': {'*': path.name}}
        manifest['hashes'] = {path.name: file_hash(path)}
        manifest['interface'] = {'role': 'arm', 'frames': {'flange': {'link': 'finger1'}}}
        (folder / 'manifest.json').write_text(json.dumps(manifest))
        if generated:  # publisher sandbox pins absolute part manifest paths
            return str(folder / 'manifest.json')
        digest = 'sha256:' + file_hash(folder / 'manifest.json')
        uri = f'fixture://{slot}#{digest}'
        pins[uri] = ResolvedAssetSource(folder, digest=digest)
        return uri

    tuning = 'solref=".005 1"' if tuned else ''
    hand = package('hand', f'''<mujoco><worldbody>
        <body name="finger1"><joint name="drive" type="slide" range="-.2 .2"/>
          <geom mass=".15" size=".01"/></body>
        <body name="finger2" pos="1 0 0"><joint name="follow" type="slide" range="-.2 .2"/>
          <geom mass=".15" size=".01"/></body>
        </worldbody><equality><joint joint1="follow" joint2="drive" {tuning}/></equality>
        <actuator><position name="servo" joint="drive" kp="20" kv="2" ctrlrange="-.2 .2"/></actuator></mujoco>''')
    if direct:
        return Asset.load(package('rig', {'root': 'hand', 'parts': {'hand': hand}, 'mounts': []}))
    body = package('body', {'root': 'hand', 'parts': {'hand': hand}, 'mounts': [],
                            'overrides': {'actuators': {'drive': {'kp': 750., 'kd': 3.}}}})
    rig = {'root': 'body', 'parts': {'body': body}, 'mounts': []}
    if generated:
        rig['overrides'] = {'actuators': {'drive': {'kp': 3000., 'kd': 35.}}}
    return Asset.load(package('rig', rig))


@pytest.mark.parametrize('generated,direct,tuned', [
    (False, False, True), (True, False, True), (False, True, True), (False, True, False),
], ids=['referenced-parts', 'whole-graft', 'direct', 'direct-default-tuning'])
def test_newton_soft_reference(tmp_path, monkeypatch, generated, direct, tuned):
    mj = pytest.importorskip('mujoco')
    pytest.importorskip('pxr.Usd')
    pytest.importorskip('warp')
    from unienv_sim.assets._loaded_model import realization_evidence
    from unienv_sim.assets._probe_configurations import ProbeUnavailable
    from unienv_sim.assets._soft_equality_probe import SourceChanged, reference
    from unienv_sim.assets.loaded_parity import Audit, ParityTolerances
    from unienv_sim.state.fields import ROOT_POSE
    from unienv_sim_isaaclab._composition import composed_stage
    from unienv_sim_isaaclab._newton_upstream import _graft_usd

    asset = _package(tmp_path, monkeypatch, generated, direct=direct, tuned=tuned)
    backend = 'isaaclab-newton'
    handle = asset.handle(backend, 'physics', visual_quality='lossless', collision_quality='lossless')
    handle.prepare()
    resolved = composed_stage(handle, consumer=backend, newton=True)
    root = resolved[1].GetRootLayer()
    retained = resolved, sha256(root.ExportToString().encode()).hexdigest() if root.anonymous else None
    proof = _graft_usd(handle, retained)
    assert bool(proof['anonymous_root_sha256']) == (not generated)
    row = {'eq_type': int(mj.mjtEq.mjEQ_JOINT), 'eq_objtype': int(mj.mjtObj.mjOBJ_UNKNOWN),
           'eq_active0': True, 'eq_active': True, 'eq_data': [0., 1.] + [0.] * 8 + [1.],
           'eq_solref': [.005 if tuned else .02, 1.], 'eq_solimp': [.9, .95, .001, .5, 2.], 'objects': ['follow', 'drive']}
    # Newton 1.9 exports parent exclusions; the adapter uses primitive box contacts.
    disabled = (mj.mjtDisableBit.mjDSBL_MULTICCD | mj.mjtDisableBit.mjDSBL_FILTERPARENT
                | mj.mjtDisableBit.mjDSBL_NATIVECCD)
    packet = {'solver': 'SolverMuJoCo', 'fixed': True, 'scale': 1., 'mujoco_version': mj.__version__,
              'realization': realization_evidence(handle), 'graft_usd': proof, 'checked_referenced_usd': direct,
              'scene_options': {'timestep': .002, 'integrator': int(mj.mjtIntegrator.mjINT_IMPLICITFAST),
                                'disableflags': int(disabled),
                                'run_collision_detection': True},
              'equalities': {'native': row}}
    initial = {ROOT_POSE: np.array([[0., 0., 0., 1., 0., 0., 0.]])}
    world = SimpleNamespace(world_timestep=.002, physics_assets={'asset': handle})

    def probe(**changes):
        adapter = SimpleNamespace(backend_name=backend, _loaded_parity=lambda *_: packet | changes)
        return reference(audit, asset, world, adapter, 'asset', initial, host=object())

    audit = Audit(backend, asset.ir, ParityTolerances())
    oracle = probe()
    assert audit.result()['checks']['equality_parameters'] == {'passed': 1}
    assert oracle.evidence['mode'] == 'canonical_mjcf_soft_equality'
    assert oracle.evidence['canonical_sources'][0]['graft_usd'] == proof
    kp, kd = (20., 2.) if direct else (3000., 35.) if generated else (750., 3.)
    np.testing.assert_array_equal(oracle.model.actuator('servo').biasprm[:3], [0., -kp, -kd])
    response = oracle.step(np.zeros((1, 2)), [.001])
    assert np.all(response > 0.) and not np.isclose(*response)  # finite compliance, not an ideal follower

    # A transmission the independent solver cannot translate still permits
    # the published direct signature, never a nested/gain-patched substitute.
    from unienv_sim.assets import _soft_equality_probe as soft

    def unsupported(*args):
        raise soft._UnsupportedControl('unsupported control')

    with monkeypatch.context() as patch:
        patch.setattr(soft, '_control', unsupported)
        audit = Audit(backend, asset.ir, ParityTolerances())
        if direct:
            assert probe() is None
            assert audit.result()['checks'][soft.REFERENCED_SIGNATURE] == {'passed': 1}
            assert audit.evidence['transient_oracle']['reason'] == 'unsupported control'
        else:
            with pytest.raises(ProbeUnavailable, match='unsupported control'):
                probe()

    for change in ({'eq_active': False}, {'objects': ['drive', 'follow']}, {'eq_solref': [.03, 1.]}):
        audit = Audit(backend, asset.ir, ParityTolerances())
        probe(equalities={'native': row | change})
        assert audit.result()['checks']['equality_parameters'] == {'failed': 1}
    audit = Audit(backend, asset.ir, ParityTolerances())
    if direct:
        assert probe(graft_usd=None) is None
        assert audit.evidence['transient_oracle']['mode'] == 'hard_tangent'
        assert audit.result()['checks']['equality_parameters.native_signature'] == {'passed': 1}
    else:
        with pytest.raises(ProbeUnavailable, match='closure evidence'):
            probe(graft_usd=None, checked_referenced_usd=True)
        assert audit.result()['status'] == 'incomplete'
    audit = Audit(backend, asset.ir, ParityTolerances())
    with pytest.raises(ProbeUnavailable, match='USD changed'):
        probe(graft_usd=dict(proof, files=dict.fromkeys(proof['files'], '0' * 64)))
    assert audit.result()['status'] == 'failed'
    audit = Audit(backend, asset.ir, ParityTolerances())
    if direct:
        with pytest.raises(ProbeUnavailable, match='closure evidence'):
            probe(realization={'status': 'failed'})
        return
    gains = asset.composition.parts['body'].overrides.actuators['drive']
    with monkeypatch.context() as patch:
        patch.setattr(gains, 'kp', 751.)  # unpinned runtime edit, even if shadowed by the parent
        with pytest.raises(ProbeUnavailable, match='original recipe'):
            probe()
    assert audit.result()['status'] == 'incomplete'
    audit = Audit(backend, asset.ir, ParityTolerances())
    (tmp_path / 'body/composition.json').write_text('{}')
    with pytest.raises(ProbeUnavailable, match='recipe does not match'):
        probe()
    assert audit.result()['status'] == 'failed'
    disk = next(layer for layer in resolved[1].GetUsedLayers() if not layer.anonymous)
    disk.comment = 'changed'
    with pytest.raises(SourceChanged, match='differs from disk'):
        _graft_usd(handle, retained)
    if not generated:
        root.comment = 'changed'
        with pytest.raises(SourceChanged, match='anonymous USD opinions'):
            _graft_usd(handle, retained)


@pytest.mark.parametrize('generated', [False, True], ids=['referenced-parts', 'whole-graft'])
def test_newton_runtime_recipe_pin(tmp_path, monkeypatch, generated):
    pytest.importorskip('mujoco')
    pytest.importorskip('pxr.Usd')
    from unienv_sim import Asset
    from unienv_sim.assets._probe_configurations import ProbeUnavailable
    from unienv_sim.assets._soft_equality_probe import SourceChanged, _pin, needs_graft_proof
    from unienv_sim_isaaclab._composition import composed_stage

    body = _package(tmp_path, monkeypatch, False).composition.parts['body']
    recipe = body.composition
    hand = recipe.parts['hand']
    asset = Asset.compose(recipe, name='runtime', overrides=body.overrides if generated else None)
    assert needs_graft_proof(asset)
    handle = asset.handle('isaaclab-newton', 'physics', visual_quality='lossless', collision_quality='lossless')
    handle.prepare()
    composed_stage(handle, consumer='isaaclab-newton', newton=True)
    assert handle.composition.realization == ('generated' if generated else 'verbatim')
    sources, checks = [], []
    _pin(asset, handle, (), sources, checks, newton=True, graft=True)
    pin, = (row for row in sources if 'recipe' in row)
    assert pin['recipe_source'] == 'in_memory' and len(pin['recipe']['<in-memory>']) == 64
    assert pin['part_digests'] == {'hand': hand.manifest.resolved_digest}
    assert sources[-1] == {'part': ['hand'], 'files': dict(hand.manifest.hashes)}
    for check in checks:
        check()
    with pytest.raises(ProbeUnavailable, match='actuator overrides' if generated else 'strict pinned supplied USD'):
        _pin(asset, handle, (), [], [], newton=True)
    # Replacing the same slot must invalidate its recursive pin, even for an
    # equivalent asset. Also check edits that only affect the serialized form.
    with monkeypatch.context() as patch:
        patch.setitem(recipe.parts, 'hand', hand.with_overrides(hand.overrides))
        with pytest.raises(SourceChanged, match='in-memory composition'):
            checks[0]()
    with monkeypatch.context() as patch:
        if generated:
            patch.setattr(asset.overrides.actuators['drive'], 'kp', 751.)
        else:
            patch.setitem(recipe.keyframes, 'added', {'drive': 0.})
        with pytest.raises(SourceChanged, match='in-memory composition'):
            checks[0]()
    # A local manifest with file hashes but no resolved package digest is not enough.
    recipe.parts['hand'] = Asset.load(tmp_path / 'hand')
    with pytest.raises(ProbeUnavailable, match='digest-pinned recipe part: hand'):
        _pin(asset, handle, (), [], [], newton=True, graft=True)
    with (tmp_path / 'hand/model.xml').open('a') as stream:
        stream.write('<!-- changed -->')
    with pytest.raises(SourceChanged, match='MJCF dependency changed'):
        checks[-1]()
