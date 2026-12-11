"""RepX is terminal to the actual host, not merely its current world lease."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from unienv_sim.assets import _parity_runner as runner


@pytest.mark.parametrize('needs_surrogate', [True, False])
def test_repx_supervisor_uses_fresh_host_and_preserves_original_report(tmp_path, monkeypatch, needs_surrogate):
    from unienv_sim import plugins
    from unienv_sim.remote import launch

    events = []
    live = set()

    class Host:
        def __init__(self, spec, config, *, kill_on_owner_exit, disposable_asset_audit):
            assert kill_on_owner_exit and not live
            self.address = f'host-{len(events)}'
            live.add(self.address)
            events.append(('open', self.address, disposable_asset_audit))

        def close(self):
            live.remove(self.address)
            events.append(('close', self.address))

    monkeypatch.setattr(plugins, 'get_backend', lambda name: SimpleNamespace(name=name))
    monkeypatch.setattr(launch, 'Session', Host)

    def worker(command, log, timeout):
        cfg = json.loads(Path(command[-2]).read_text())
        address = cfg['address']
        assert live == {address}
        assert 0 < timeout <= 300  # Shared Kit deadline, including cold startup and any surrogate.
        events.append(('worker', address, cfg['surrogate_only']))
        if cfg['surrogate_only']:
            assert not cfg['disposable'] and not cfg.get('defer_surrogate')
            report = {'status': 'passed', 'items': [], 'checks': {'actuator_response': {'passed': 1}}}
        else:
            assert cfg['disposable'] and cfg['defer_surrogate']
            report = {'status': 'incomplete', 'items': [{'status': 'unavailable', 'cause': 'coverage'}],
                      'checks': {'actuator_response': {'unavailable': 1}}, '_request_surrogate': needs_surrogate}
        Path(command[-1]).write_text(json.dumps({**report, 'backend': cfg['backend'], 'source': cfg['path']}))

    monkeypatch.setattr(runner, '_run_process', worker)
    report = runner._run_asset(tmp_path, {'path': 'original.xml', 'backend': 'isaaclab', 'timeout': 60}, 'kit')
    stages = [('open', 'host-0', True), ('worker', 'host-0', False), ('close', 'host-0')]
    if needs_surrogate:
        stages += [('open', 'host-3', False), ('worker', 'host-3', True), ('close', 'host-3')]
        assert report['evidence']['actuator_surrogate']['status'] == 'passed'
        assert report['evidence']['actuator_surrogate']['evidence_only']
    assert events == stages and not live
    assert '_request_surrogate' not in report
    assert report['status'] == 'incomplete' and report['checks']['actuator_response'] == {'unavailable': 1}


def test_local_kit_audit_uses_an_empty_profile_for_each_phase(tmp_path, monkeypatch):
    roots = []

    def worker(command, log, timeout, *, kit_audit_root):
        root = Path(kit_audit_root)
        assert root.parent == tmp_path and not list(root.iterdir())
        (root / 'user.config.json').write_text('{}')
        roots.append(root)
        cfg = json.loads(Path(command[-2]).read_text())
        Path(command[-1]).write_text(json.dumps({
            'source': cfg['path'], 'backend': cfg['backend'], 'status': 'passed',
            'items': [], 'checks': {}, '_request_surrogate': not cfg['surrogate_only'],
        }))

    monkeypatch.setattr(runner, '_run_process', worker)
    report = runner._run_asset(tmp_path, {'path': 'original.xml', 'backend': 'isaaclab', 'timeout': 60}, None)
    assert report['status'] == 'passed' and report['evidence']['actuator_surrogate']['status'] == 'passed'
    assert len(set(roots)) == 2 and not any(root.exists() for root in roots)


@pytest.mark.parametrize('capture_fails', [False, True])
def test_terminal_repx_consumes_the_host_across_client_reconnection(monkeypatch, capture_fails):
    import sys
    from concurrent.futures import ThreadPoolExecutor
    from functools import partial
    from queue import Empty
    from time import monotonic

    from unienv_interface.remote import RemoteClient, RemoteError, RemoteServer
    from unienv_sim.remote.endpoint import DisposableAssetAudit, Endpoint, MainThread, _OPS

    executor = MainThread()
    opened, captured, closed = [], [], []

    def open_world(endpoint):
        opened.append(endpoint)
        endpoint.obj = SimpleNamespace(close=lambda: closed.append(True))
        endpoint.lease = 'lease'
        endpoint.roles = frozenset({'physics'})
        return endpoint.lease

    def capture(world, entity):
        captured.append((world, entity))
        if capture_fails:
            raise RuntimeError('native capture failed')
        return {'captured': True}

    monkeypatch.setitem(_OPS, 'open', _OPS['open']._replace(handler=open_world))
    monkeypatch.setitem(sys.modules, 'unienv_sim_isaaclab._repx', SimpleNamespace(snapshot_disposable_kit_world=capture))
    spec = SimpleNamespace(name='isaaclab')
    audit = DisposableAssetAudit()
    server = RemoteServer()
    server.register_factory(spec.name, partial(audit.endpoint, Endpoint, spec, executor), release_after=0)
    # The terminal lease invariant is transport-independent. An ephemeral TCP
    # port also works when pytest's temporary directory exceeds sockaddr_un.
    address = server.listen('tcp://127.0.0.1:0')

    def call(proxy, op, *args):
        return proxy.transform(None, (op, args, {}))

    def clients():
        with RemoteClient.connect(address, timeout=3) as client:
            proxy = client.transformation(spec.name)
            assert call(proxy, 'open') == (True, 'lease')
            if capture_fails:
                with pytest.raises(RemoteError, match='native capture failed'):
                    call(proxy, 'loaded_parity', 'lease', 'asset', 'terminal_repx')
            else:
                assert call(proxy, 'loaded_parity', 'lease', 'asset', 'terminal_repx') == {'captured': True}
            with pytest.raises(RemoteError, match='consumed this host'):
                call(proxy, 'open')
            with pytest.raises(RemoteError, match='consumed this host'):
                call(proxy, 'loaded_parity', 'lease', 'asset', 'terminal_repx')
            call(proxy, 'close', 'lease')  # Teardown is still legal.
            client.release(spec.name)
        with RemoteClient.connect(address, timeout=3) as client:
            # Some factory implementations can still hand out an existing
            # endpoint during asynchronous lease teardown. Either path must
            # forbid opening the native world again on the same socket.
            with pytest.raises(RemoteError, match='consumed this host'):
                call(client.transformation(spec.name), 'open')

    def serve_until(done):
        deadline = monotonic() + 15
        while not done.done():
            assert monotonic() < deadline, 'RPC did not complete'
            try:
                executor.run_one(timeout=.05)
            except Empty:
                pass
        done.result()

    with ThreadPoolExecutor(max_workers=1) as pool:
        try:
            serve_until(pool.submit(clients))
        finally:
            serve_until(pool.submit(server.close))
    assert len(opened) == len(captured) == len(closed) == 1
    # Even once all factory teardown completed, the host-level latch remains.
    with pytest.raises(RuntimeError, match='consumed this host'):
        audit.endpoint(Endpoint, spec, executor)


@pytest.mark.parametrize('swap', [False, True])
def test_repx_compares_live_stage_pair_identities_not_membership_counts(monkeypatch, swap):
    pytest.importorskip('pxr')
    from pxr import Usd, UsdGeom, UsdPhysics
    from unienv_sim.assets import AssetIR, Box, CollisionGeom, CollisionFilter, Link
    from unienv_sim.assets.loaded_parity import Audit, ParityTolerances, _audit_kit_repx
    from unienv_sim_isaaclab._repx import _stage_excluded_pairs

    names = tuple('ABCD')
    filt = CollisionFilter(exclude_pairs=(('A', 'B'), ('C', 'D')))
    ir = AssetIR('four', 'A', tuple(Link(n, collisions=(CollisionGeom('box', Box((1., 1., 1.))),))
                                   for n in names), collision_filter=filt)
    stage = Usd.Stage.CreateInMemory()
    UsdGeom.Xform.Define(stage, '/Asset')
    for name in names:
        UsdGeom.Xform.Define(stage, '/Asset/' + name)
        box = UsdGeom.Cube.Define(stage, f'/Asset/{name}/C0_box')
        box.GetPrim().SetDisplayName('box')
        UsdPhysics.CollisionAPI.Apply(box.GetPrim())
    # Both declarations enroll every link in exactly one excluded pair.
    for a, b in (('AC', 'BD') if swap else ('AB', 'CD')):
        UsdPhysics.FilteredPairsAPI.Apply(stage.GetPrimAtPath('/Asset/' + a)).CreateFilteredPairsRel().AddTarget('/Asset/' + b)
    excluded = _stage_excluded_pairs(stage, {'/Asset/' + n: n for n in names}, ir)
    assert len(excluded) == 2
    observed = {'stage_excluded_pairs': excluded, 'geoms': {n: [dict(
        type='box', size=[.5, .5, .5], position=[0., 0., 0.], quaternion=[1., 0., 0., 0.],
        filter_words=[0, i + 1, 0, 0])] for i, n in enumerate(names)}}
    a = Audit('isaaclab', ir, ParityTolerances())
    _audit_kit_repx(a, SimpleNamespace(_loaded_parity=lambda *_: observed), object(), 0)
    report = a.result()
    assert report['checks']['collision_filter.shape_pair_membership'] == {'passed': 4}
    assert report['checks']['collision_filter'] == {'unavailable': 1}
    assert report['checks']['collision_filter.stage_declarations'] == {('failed' if swap else 'passed'): 1}
    assert report['status'] == ('failed' if swap else 'incomplete')


@pytest.mark.parametrize('swap', [False, True])
def test_repx_rebases_native_usd_collider_paths_with_duplicate_display_names(tmp_path, swap):
    pytest.importorskip('pxr')
    from pxr import Usd, UsdGeom, UsdPhysics
    from unienv_sim import Asset
    from unienv_sim.assets.loaded_parity import Audit, ParityTolerances, _kit_stage_pairs
    from unienv_sim_isaaclab._repx import _stage_excluded_pairs
    from unienv_sim_isaaclab._usd import _prepare_asset_prim

    path = tmp_path / 'native.usda'
    authored = Usd.Stage.CreateNew(str(path))
    authored.SetDefaultPrim(UsdGeom.Xform.Define(authored, '/Native').GetPrim())
    authored.GetDefaultPrim().SetDisplayName('world')
    authored.GetDefaultPrim().SetCustomDataByKey('unienvSimLink', True)
    UsdGeom.SetStageUpAxis(authored, UsdGeom.Tokens.z)
    UsdGeom.SetStageMetersPerUnit(authored, 1.)
    for link, count in [('base', 2), ('tip', 1)]:
        prim = UsdGeom.Xform.Define(authored, f'/Native/{link}').GetPrim()
        UsdPhysics.RigidBodyAPI.Apply(prim)
        for i in range(count):
            collider = UsdGeom.Cube.Define(authored, f'/Native/{link}/native{i}').GetPrim()
            collider.SetDisplayName('box')
            UsdPhysics.CollisionAPI.Apply(collider)
    joint = UsdPhysics.PrismaticJoint.Define(authored, '/Native/slide')
    joint.GetBody0Rel().SetTargets(['/Native/base'])
    joint.GetBody1Rel().SetTargets(['/Native/tip'])
    joint.CreateCollisionEnabledAttr(True)
    original = UsdPhysics.FilteredPairsAPI.Apply(authored.GetPrimAtPath('/Native/base/native0'))
    original.CreateFilteredPairsRel().SetTargets(['/Native/tip/native0'])
    authored.GetRootLayer().Save()

    handle = Asset.load({'*': path}).handle('isaaclab', 'physics')
    live = Usd.Stage.CreateInMemory()
    paths, root, links = _prepare_asset_prim(live, '/World/env_0/Asset0', handle, (0., 0., 0., 1., 0., 0., 0.),
                                             False, consumer='isaaclab')
    assert handle.native
    ir = handle.ir
    base = next(link for link in ir.links if link.name == 'base')
    assert [(g.name, g.source.element_path) for g in base.collisions] == [
        ('box', '/Native/base/native0'), ('box_2', '/Native/base/native1')]
    owners = {str(p.GetPath()): link for link, p in links.items()}
    if swap:
        # Only the live stage changes. Both source prims have the same display
        # name; switching the exclusion must still be reported as a failure.
        base_path, tip_path = (links[n].GetPath() for n in ('base', 'tip'))
        live.GetPrimAtPath(base_path.AppendChild('native0')).GetRelationship('physics:filteredPairs').SetTargets([])
        other = UsdPhysics.FilteredPairsAPI.Apply(live.GetPrimAtPath(base_path.AppendChild('native1')))
        other.CreateFilteredPairsRel().SetTargets([tip_path.AppendChild('native0')])
    assert str(root.GetPath()) != '/Native'
    excluded = _stage_excluded_pairs(live, owners, ir, collider_paths=paths)
    assert excluded == [(('base', 'box_2' if swap else 'box'), ('tip', 'box'))]
    a = Audit('isaaclab', ir, ParityTolerances())
    _kit_stage_pairs(a, {'stage_excluded_pairs': excluded})
    assert a.result()['checks']['collision_filter.stage_declarations'] == {('failed' if swap else 'passed'): 1}


@pytest.mark.parametrize('drop_pair', [False, True])
def test_repx_rebases_supplied_composition_collider_paths_not_graft_locations(tmp_path, drop_pair):
    pytest.importorskip('pxr')
    pytest.importorskip('mujoco')
    from dataclasses import replace

    from pxr import Usd, UsdPhysics
    from unienv_sim import Asset
    from unienv_sim.assets import Frame
    from unienv_sim.assets.composition import Composition, Mount, PartInterface
    from unienv_sim.assets.loaded_parity import Audit, ParityTolerances, _kit_stage_pairs
    from unienv_sim_isaaclab._composition import composed_stage
    from unienv_sim_isaaclab._repx import _stage_excluded_pairs
    from unienv_sim_isaaclab._usd import spawn_physics

    arm_path, hand_path = tmp_path / 'arm.xml', tmp_path / 'hand.xml'
    arm_path.write_text('''<mujoco model="arm"><worldbody><body name="arm"><joint name="slide" type="slide"/>
      <geom name="box" type="box" size=".1 .1 .1"/><geom name="box_2" type="box" size=".1 .1 .1" pos=".3 0 0"/>
      </body></worldbody></mujoco>''')
    hand_path.write_text('''<mujoco model="hand"><worldbody><body name="hand">
      <geom name="tip" type="box" size=".05 .05 .05"/></body></worldbody></mujoco>''')
    arm, hand = Asset.load(arm_path), Asset.load(hand_path)
    arm._interface = PartInterface('arm', {'flange': Frame('flange', 'arm')})
    hand._interface = PartInterface('eef', {'mount': Frame('mount', 'hand'), 'tcp': Frame('tcp', 'hand')})
    recipe = Composition('arm', {'arm': arm, 'eef': hand}, (Mount('eef', 'arm', 'flange', prefix='g_'),))
    supplied = Asset.compose(recipe, name='demo').export('usd', tmp_path / 'supplied', role='physics').path
    authored = Usd.Stage.Open(str(supplied))
    for prim in list(authored.Traverse()):
        if not prim or not prim.HasAPI(UsdPhysics.CollisionAPI) or prim.GetDisplayName() not in ('box', 'box_2'):
            continue
        short = 'first' if prim.GetDisplayName() == 'box' else 'second'
        prim.SetDisplayName('box')
        editor = Usd.NamespaceEditor(authored)
        assert editor.MovePrimAtPath(prim.GetPath(), prim.GetPath().GetParentPath().AppendChild(short))
        assert editor.ApplyEdits()
    authored.GetRootLayer().Save()
    original_bytes = supplied.read_bytes()

    asset = Asset.compose(replace(recipe, sources={'isaaclab:physics': supplied}), name='demo')
    handle = asset.handle('isaaclab', 'physics')
    resolved = composed_stage(handle, consumer='isaaclab', newton=False)
    assert handle.composition.realization == 'supplied' and handle.consistency_passed
    live = Usd.Stage.CreateInMemory()
    links, _, _, _, _, paths, sdf = spawn_physics(live, '/Env/Entity0', handle, (0, 0, 0, 1, 0, 0, 0), True,
                                             resolved=resolved)
    assert not sdf  # Arbitrary USD sources do not opt into the locked overlay.
    assert supplied.read_bytes() == original_bytes
    for g in next(link for link in handle.ir.links if link.name == 'arm').collisions:
        assert g.source.file == str(arm_path)  # The graft deliberately retains its leaf locations.
    owner = links['arm'].GetPath()
    assert dict(paths)[owner.AppendChild('first')] == ('arm', 'box')
    assert dict(paths)[owner.AppendChild('second')] == ('arm', 'box_2')
    if drop_pair:
        # Replace the link-wide exclusion with one on only the first collider.
        for prim in links.values():
            if prim.HasAPI(UsdPhysics.FilteredPairsAPI):
                prim.GetRelationship('physics:filteredPairs').SetTargets([])
        first = live.GetPrimAtPath(owner.AppendChild('first'))
        UsdPhysics.FilteredPairsAPI.Apply(first).CreateFilteredPairsRel().SetTargets([links['g_hand'].GetPath()])
    owners = {str(prim.GetPath()): name for name, prim in links.items()}
    excluded = _stage_excluded_pairs(live, owners, handle.ir, collider_paths=paths)
    expected = [(('arm', 'box'), ('g_hand', 'g_tip'))]
    if not drop_pair:
        expected.append((('arm', 'box_2'), ('g_hand', 'g_tip')))
    assert excluded == expected
    audit = Audit('isaaclab', handle.ir, ParityTolerances())
    _kit_stage_pairs(audit, {'stage_excluded_pairs': excluded})
    assert audit.result()['checks']['collision_filter.stage_declarations'] == {('failed' if drop_pair else 'passed'): 1}

    from unienv_sim_isaaclab._repx import _bind_canonical_slots

    # RepX may use a namespace unrelated to the canonical collider name.
    # Reverse the reported order so a positional fallback cannot pass.
    second, first = (str(owner.AppendChild(short)) for short in ('second', 'first'))
    shapes = [{'shape_path': path} for path in (second, first)]
    filters = [{'shape': path} for path in (second, first)]
    observed = {'geoms': {'arm': shapes}, 'filter_words': filters}
    _bind_canonical_slots(observed, handle.ir, paths)
    assert [s['canonical_slot'] for s in shapes] == [1, 0]
    assert [f['canonical_slot'] for f in filters] == [1, 0]
    with pytest.raises(ValueError, match='does not match its selected USD collider'):
        _bind_canonical_slots({**observed, 'geoms': {'g_hand': shapes}}, handle.ir, paths)


def test_hosted_g7_uses_effective_composition_after_override_fallback(tmp_path, monkeypatch):
    pytest.importorskip('pxr')
    pytest.importorskip('mujoco')
    from unienv_sim import Asset
    from unienv_sim.assets import _loaded_model
    from unienv_sim.assets.asset import Assets
    from unienv_sim.assets.composition import Composition, Mount
    from unienv_sim.assets.loaded_parity import Audit, ParityTolerances, _publication_evidence
    from unienv_sim.assets.overrides import ActuatorOverride, AssetOverrides
    from unienv_sim.plugins.registry import get_backend
    from unienv_sim.remote.documents import archive_assets, open_assets
    from unienv_sim_isaaclab._composition import composed_stage

    arm_dir, hand_dir = tmp_path / 'arm', tmp_path / 'hand'
    arm_dir.mkdir()
    hand_dir.mkdir()
    arm_file, hand_file = arm_dir / 'arm.xml', hand_dir / 'hand.xml'
    arm_file.write_text('<mujoco><worldbody><body name="arm"><geom type="box" size=".1 .1 .1"/>'
                        '</body></worldbody></mujoco>')
    hand_file.write_text('''<mujoco><worldbody><body name="hand"><body name="finger">
      <joint name="hinge" range="-90 90"/><geom type="box" size=".05 .05 .05"/>
      </body></body></worldbody><actuator><position name="drive" joint="hinge" kp="2"/></actuator></mujoco>''')
    for path, role, link, frames in ((arm_file, 'arm', 'arm', ('flange',)), (hand_file, 'eef', 'hand', ('mount', 'tcp'))):
        path.with_name('manifest.json').write_text(json.dumps({
            'version': 1, 'sources': {'*': path.name},
            'interface': {'role': role, 'frames': {name: {'link': link} for name in frames}}}))
    arm, hand = Asset.load(arm_dir), Asset.load(hand_dir)
    recipe = Composition('arm', {'arm': arm, 'hand': hand}, (Mount('hand', 'arm', 'flange', prefix='g_'),))
    # As on FR3×Allegro, a graft-level hand drive override forces the
    # adapter to flatten what the pre-build client selects as verbatim.
    a = Asset.compose(recipe, name='demo', overrides=AssetOverrides(actuators={'g_hinge': ActuatorOverride(kp=3)}))
    client = a.handle('isaaclab', 'physics')
    archive = archive_assets(get_backend('isaaclab'), Assets({'asset': client}, 'physics'), Assets({}, 'render'), {'physics'})
    hosted = open_assets(json.loads(json.dumps(archive)))[0]['asset']
    assert client.native and client.composition.realization == 'verbatim'
    _, _, paths = composed_stage(hosted, consumer='isaaclab', newton=False)
    assert paths and hosted.composition.realization == 'generated' and not hosted.native and hosted.consistency_passed

    # Only the simulator array reader is stubbed. Exercise the real hosted
    # handle selection, host snapshot serializer and client G7 consumer.
    monkeypatch.setattr(_loaded_model, '_isaac', lambda *_: {})
    world = SimpleNamespace(_compiled=True, index={'asset': None}, backend_name='isaaclab', physics_assets={'asset': hosted})
    snapshot = _loaded_model.snapshot(world, 'asset')
    audit = Audit('isaaclab', a.ir, ParityTolerances())
    key = 'isaaclab:physics'
    audit.evidence['asset_selection'] = {key: client.provenance.to_metadata()}
    _publication_evidence(audit, client, snapshot, 0, assembled=True)
    effective = audit.evidence['asset_selection'][key]
    assert effective == hosted.provenance.to_metadata() and effective['target'] == 'usd' and not effective['native']
    assert 'asset.composition.generated' in {item['rule_id'] for item in effective['decisions']}
    assert audit.evidence['realization']['status'] == 'passed'
    assert client.composition.realization == 'verbatim'  # not the authority


@pytest.mark.parametrize('opinion', ['points', 'collider_transform', 'owner_transform', 'animated_orientation',
                                     'holes', 'left_handed', 'owner_scale', 'reduction', 'remesh',
                                     'sampled_reduction', 'weld', 'future_cook_field'])
def test_kit_sdf_preserves_only_canonical_effective_collider_data(tmp_path, monkeypatch, opinion):
    pytest.importorskip('mujoco')
    pytest.importorskip('pxr.Usd')
    from pxr import Gf, Sdf, Usd, UsdGeom, UsdPhysics, Vt
    from unienv_sim import Asset
    from unienv_sim.assets._kit_sdf import canonical_hull, triangle_hash
    from unienv_sim_isaaclab import _sdf

    # Use real USD composition, including schema attributes that only become
    # defined when applied, without loading the Kit extension in CPU tests.
    types = {str: Sdf.ValueTypeNames.Token, bool: Sdf.ValueTypeNames.Bool,
             int: Sdf.ValueTypeNames.Int, float: Sdf.ValueTypeNames.Float}
    applied = []

    class Schema:
        @staticmethod
        def GetSchemaAttributeNames():
            return [*_sdf._SDF_COOK, *(['extra'] if opinion == 'future_cook_field' else [])]

        @staticmethod
        def Apply(prim):
            applied.append(prim)
            for name, value in _sdf._SDF_COOK.items():
                prim.CreateAttribute(name, types[type(value)], custom=False)
            return True

    monkeypatch.setattr(_sdf, '_sdf_schema', lambda: Schema)
    (tmp_path / 'mesh.obj').write_text('v 0 0 0\nv .1 0 0\nv 0 .1 0\nv 0 0 .1\nf 1 3 2\nf 1 2 4\nf 1 4 3\nf 2 3 4\n')
    source = tmp_path / 'model.xml'
    source.write_text('''<mujoco><asset><mesh name="m" file="mesh.obj"/>
      </asset><worldbody><body name="arm"><joint name="hinge"/><geom name="hull" type="mesh" mesh="m"/>
      </body></worldbody></mujoco>''')
    asset = Asset.load(source)
    geom, = next(link.collisions for link in asset.ir.links if link.name == 'arm')
    points, faces = canonical_hull(asset.ir, geom)
    digest = triangle_hash(points, faces)
    monkeypatch.setattr(_sdf, 'authored_hulls', lambda asset: {('arm', 'hull'): digest})

    upstream = Usd.Stage.CreateNew(str(tmp_path / 'provided.usda'))
    owner = UsdGeom.Xform.Define(upstream, '/Arm')
    upstream.SetDefaultPrim(owner.GetPrim())
    mesh = UsdGeom.Mesh.Define(upstream, '/Arm/C0_hull')
    mesh.CreatePointsAttr(Vt.Vec3fArray.FromNumpy(points))
    mesh.CreateFaceVertexCountsAttr([3] * len(faces))
    mesh.CreateFaceVertexIndicesAttr(faces.ravel().tolist())
    UsdPhysics.CollisionAPI.Apply(mesh.GetPrim())
    UsdPhysics.MeshCollisionAPI.Apply(mesh.GetPrim()).CreateApproximationAttr('convexHull')
    if opinion in {'collider_transform', 'owner_transform'}:
        op = (mesh if opinion == 'collider_transform' else owner).AddTranslateOp()
        op.Set(Gf.Vec3d(0))
        op.Set(Gf.Vec3d(.010, .020, .030), 0)
    elif opinion == 'animated_orientation':
        mesh.CreateOrientationAttr('rightHanded').Set('leftHanded', 0)
    elif opinion == 'holes':
        mesh.CreateHoleIndicesAttr(list(range(len(faces))))
    elif opinion == 'left_handed':
        mesh.CreateOrientationAttr('leftHanded')
    elif opinion == 'owner_scale':
        owner.AddScaleOp().Set(Gf.Vec3f(2, 2, 2))
    elif opinion in {'reduction', 'sampled_reduction'}:
        mesh.GetPrim().CreateAttribute(_sdf._SDF_PREFIX + 'sdfTriangleCountReductionFactor', Sdf.ValueTypeNames.Float,
                                       custom=False).Set(.05, 0 if opinion == 'sampled_reduction' else Usd.TimeCode.Default())
    elif opinion == 'remesh':
        mesh.GetPrim().CreateAttribute(_sdf._SDF_PREFIX + 'sdfEnableRemeshing', Sdf.ValueTypeNames.Bool,
                                       custom=False).Set(True)
    elif opinion == 'weld':
        mesh.GetPrim().CreateAttribute('physxTriangleMeshCollision:weldTolerance', Sdf.ValueTypeNames.Float,
                                       custom=False).Set(.03)
    elif opinion == 'points':
        mesh.GetPointsAttr().Set(Vt.Vec3fArray.FromNumpy(points * 2), 0)
    upstream.GetRootLayer().Save()

    live = Usd.Stage.CreateInMemory()
    link = live.DefinePrim('/Asset/arm', 'Xform')
    link.GetReferences().AddReference(upstream.GetRootLayer().identifier)
    collider = live.GetPrimAtPath('/Asset/arm/C0_hull')
    handle = SimpleNamespace(_asset=asset, ir=asset.ir)
    if opinion not in {'points', 'reduction', 'remesh'}:
        with pytest.raises(ValueError, match='time-sampled |collider topology|non-rigid owner|alternate mesh cook|unrecognized native'):
            _sdf.author(handle, live, {'arm': link}, ())
        assert not applied
    else:
        _sdf.author(handle, live, {'arm': link}, ())
        assert applied == [collider]
        result = UsdGeom.Mesh(collider)
        assert not result.GetPointsAttr().GetNumTimeSamples()
        assert triangle_hash(result.GetPointsAttr().Get(0), faces) == digest
        assert UsdPhysics.MeshCollisionAPI(collider).GetApproximationAttr().Get(0) == 'sdf'
        assert {name: collider.GetAttribute(name).Get(0) for name in _sdf._SDF_COOK} == _sdf._SDF_COOK


@pytest.mark.parametrize('shape, expected', [('prism32', False), ('prism33', True), ('sphere48', True)])
def test_kit_sdf_cap_lock_uses_vertices_or_convex_polygons(tmp_path, shape, expected):
    import numpy as np
    from scipy.spatial import ConvexHull

    from unienv_sim import Asset
    from unienv_sim.assets._kit_sdf import canonical_hull, cap_hull_locks, triangle_hash

    pytest.importorskip('mujoco')
    n = int(shape[-2:])
    if shape.startswith('prism'):
        phi = 2 * np.pi / n * np.arange(n)
        ring = np.stack((np.cos(phi), np.sin(phi), np.zeros(n)), axis=1)
        points = np.concatenate((ring, ring + [0, 0, 1]))
        # 64 vertices and 34 convex polygons (but 124 triangles) fits.
    else:
        z = 2 * (np.arange(n) + .5) / n - 1
        phi = np.arange(n) * np.pi * (3 - np.sqrt(5))
        r = np.sqrt(1 - z*z)
        points = np.stack((r*np.cos(phi), r*np.sin(phi), z), axis=1)
        # 48 vertices and >64 convex polygons does not fit.
    faces = ConvexHull(points).simplices + 1
    (tmp_path / 'mesh.obj').write_text(''.join(f'v {x:.9f} {y:.9f} {z:.9f}\n' for x, y, z in points)
                                       + ''.join(f'f {a} {b} {c}\n' for a, b, c in faces))
    mjcf = tmp_path / 'model.xml'
    mjcf.write_text('<mujoco><asset><mesh name="mesh" file="mesh.obj"/></asset><worldbody>'
                    '<body name="base"><geom name="hull" type="mesh" mesh="mesh"/>'
                    '<geom name="primitive" type="sphere" size=".5"/></body></worldbody></mujoco>')
    ir = Asset.load(mjcf).ir
    geom = next(g for link in ir.links for g in link.collisions if g.name == 'hull')
    assert cap_hull_locks(ir) == ({'base/hull': triangle_hash(*canonical_hull(ir, geom))} if expected else {})
