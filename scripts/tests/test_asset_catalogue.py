"""Live export contracts: exact media, pagination, and gated-package hygiene."""
import json
from pathlib import Path
import sys

import pytest

pytest.importorskip('unienv_sim_assets')

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _asset_catalogue as cat

REPO = 'UniEnvOrg/unienv-sim-asset-renders'
KEY = 'a' * 64
PIN = 'f' * 40


def card(pid='objects/gso/jenga', version='0.1.1', kind='object'):
    want = ['preview'] if kind == 'hdri' else sorted(cat.GEOMETRY)
    return {'id':pid, 'version':version, 'kind':kind, 'title':'Jenga', 'tier':'public', 'published':True,
            'licenses':['MIT'], 'license_complete':True, 'digest':KEY, 'render_key':KEY,
            'media': {cl:{'still':f'renders/{pid}/{version}/{cl}/still.webp', 'motion':None} for cl in want}}


def versions(*cards):
    out = {}
    for c in cards:
        out.setdefault(c['id'], []).append({'version':c['version'], 'repo':f"UniEnvOrg/unienv-sim-assets{'-nc' if c['tier']=='nc' else ''}",
                                           'digest':f"sha256:{c['digest']}"})
    return out


def paths(*cards):
    return {v['still'] for c in cards for v in c['media'].values()}


def test_pagination_and_exact_links_for_latest_versions():
    cards = [card(f'objects/gso/cube_{i:04}') for i in range(401)]
    old = card(cards[-1]['id'], '0.1.0')
    v = versions(*cards, old)
    ready = cat.prepare(cards, [old], v, repo=REPO, available=paths(*cards))
    output = cat.documents(ready, v, [], REPO, PIN)
    index = json.loads(output[cat.INDEX])
    assert [row['count'] for row in index['sections']['gso']['pages']] == [200, 200, 1]
    assert set(output) == {cat.INDEX, 'catalog/gso.json', 'catalog/gso-2.json', 'catalog/gso-3.json'}
    asset = index['assets'][-1]
    assert asset['page'] == 3 and asset['version'] == '0.1.1'
    assert [v['version'] for v in asset['versions']] == ['0.1.1', '0.1.0']
    assert f'/resolve/{PIN}/' in asset['still']
    assert list(json.loads(output['catalog/gso-3.json'])['cards'][0]['media']) == sorted(cat.GEOMETRY)


def test_adding_a_card_keeps_existing_media_pins():
    existing, new = card(), card('objects/gso/other')
    v = versions(existing, new)
    before = cat.documents([existing], v, [], REPO, PIN)
    previous = json.loads(before['catalog/gso.json'])['cards']
    next_pin = 'e' * 40
    after = cat.documents([existing, new], v, [], REPO, next_pin, previous=previous)
    kept, added = json.loads(after['catalog/gso.json'])['cards']
    assert cat._dump(kept) == cat._dump(previous[0])
    assert f'/resolve/{next_pin}/' in added['media']['ray-traced-pbr']['still']

    replaced = existing['media']['ray-traced-pbr']['still']
    after = cat.documents([existing], v, [], REPO, next_pin, previous=previous, changed_media={replaced})
    revised, = json.loads(after['catalog/gso.json'])['cards']
    assert f'/resolve/{next_pin}/' in revised['media']['ray-traced-pbr']['still']
    assert revised['media']['frame'] == previous[0]['media']['frame']


@pytest.mark.parametrize('pid,kind,version,digest', [
    ('robots/parts/eefs/leap_v2_adv_right', 'eef', '0.1.0', '620d52b8763d5b5beb67f0661e3a273f1cc3c2185f2b1dd2fbb76e6a666bf5e3'),
    ('robots/assembled/fr3__leap_v2_adv_right', 'assembled', '0.1.0', 'f9c6daa62c5c6e94551621977d92288b54aaa6899ce61ba7b3987164430e4d8e'),
    ('robots/parts/eefs/leap_v2_adv_right', 'eef', '0.2.0', '3878030cb29ad1e6dc2e328a23d5132777eace40dfd80f8548b2c43c01ec1c2e'),
    ('robots/assembled/fr3__leap_v2_adv_right', 'assembled', '0.2.0', '17d91830f65634b9a634ceeb5123b0ef2afa61cbf2374ff0bf481df4a6b2f6b4'),
])
def test_leap_right_no_public_preview_is_digest_bound(pid, kind, version, digest):
    c = card(pid, version=version, kind=kind)
    c.update(tier='nc', digest=digest)
    assert 'all 59' in cat.gated_preview_note(c)
    other = '0.1.0' if version == '0.2.0' else '0.2.0'
    assert cat.gated_preview_note(dict(c, version=other)) is None
    assert cat.gated_preview_note(dict(c, digest=KEY)) is None
    assert cat.gated_preview_note(dict(c, published=False)) is None


def test_nc_has_public_renders_but_no_private_evidence_or_source_fields():
    c = card('robots/parts/arms/demo', kind='arm')
    c.update(tier='nc', parity={'private': 'report'}, source={'url':'https://example.org/private'},
             attribution='private note', snippet={'local':'/home/owner/private'})
    result, = cat.prepare([c], [], versions(c), restricted_ids={c['id']}, repo=REPO, available=paths(c))
    assert result['tier'] == 'nc' and result['nc'] and result['media'] == c['media']
    assert not {'source','parity','attribution','snippet'} & result.keys()
    assert cat.section({**c,'group':'test'}) == 'tests'


def test_only_bound_filament_deferral_relaxes_media_validation():
    c = card()
    del c['media']['raster-pbr']
    actual = paths(c)
    d = {'filament': {'reason':cat.FILAMENT_REASON, 'until':cat.FILAMENT_UNTIL, 'render_keys':[KEY]}}
    with pytest.raises(ValueError, match='raster-pbr'):
        cat.prepare([c], [], versions(c), repo=REPO, available=actual)
    result, = cat.prepare([c], [], versions(c), repo=REPO, available=actual, deferrals=d)
    assert result['filament_pending']['until'] == cat.FILAMENT_UNTIL
    with pytest.raises(ValueError, match='missing render file'):
        cat.prepare([c], [], versions(c), repo=REPO, available=set(), deferrals=d)
    with pytest.raises(ValueError, match='materialize newest'):
        cat.prepare([c], [], versions(c, card(version='0.2.0')), repo=REPO, available=actual, deferrals=d)
    c['media']['frame']['still'] = f'https://huggingface.co/datasets/{REPO}/resolve/main/{c["media"]["frame"]["still"]}'
    with pytest.raises(ValueError, match='Unpinned'):
        cat.prepare([c], [], versions(c), repo=REPO, available=actual, deferrals=d)


def test_simulated_motion_unlinks_only_superseded_interpolated_media():
    c = card('robots/parts/arms/demo', kind='arm')
    for klass in ('raster-no-pbr', 'raster-pbr', 'ray-traced-pbr'):
        entry = c['media'][klass]
        entry['motion'] = entry['still'].replace('still.webp', 'motion.webm')
    actual = paths(c) | {e['motion'] for e in c['media'].values() if e['motion']}
    legacy, = cat.prepare([c], [], versions(c), repo=REPO, available=actual)
    assert legacy['media']['raster-pbr']['motion']
    for klass in ('raster-no-pbr', 'ray-traced-pbr'):
        c['media'][klass].update(motion_version=2, showcase={'engine': 'MuJoCo'})
    result, = cat.prepare([c], [], versions(c), repo=REPO, available=actual)
    assert result['media']['raster-pbr'] == {**c['media']['raster-pbr'], 'motion': None}
    assert result['media']['raster-no-pbr']['motion'] and result['media']['ray-traced-pbr']['motion']
    assert c['media']['raster-pbr']['motion']  # neither source data nor bytes change


def test_compatibility_is_from_authored_catalog_metadata():
    assert cat.compatibility({'version':'1.2.3'}) == {}
    assert cat.compatibility({'metadata':{'catalog':{'asset_spec':2,'min_unienv_sim':'0.2.1'}}}) == {
        'asset_spec':2,'min_unienv_sim':'0.2.1'}
    with pytest.raises(ValueError, match='positive integer'):
        cat.compatibility({'metadata':{'catalog':{'asset_spec':True}}})


@pytest.mark.parametrize(('package_id', 'detail'), [
    ('objects/ycb/windex_bottle', '19.6 mm'),
    ('objects/ycb/a_colored_wood_blocks', 'its walls are missing'),
])
def test_upstream_scan_notes_do_not_follow_a_new_version(package_id, detail):
    affected = card(package_id, '0.1.0')
    latest, = cat.prepare([affected], [], versions(affected), repo=REPO, available=paths(affected))
    assert latest['scan_artifact']['label'] == 'Upstream scan artifact'
    assert detail in latest['scan_artifact']['detail']
    new = card(affected['id'], '0.2.0')
    latest, = cat.prepare([new], [latest], versions(affected, new), repo=REPO, available=paths(new))
    assert 'scan_artifact' not in latest


def test_ycb_collision_notes_are_distinct_and_version_scoped():
    old = card('objects/ycb/i_cups', '0.1.0')
    latest, = cat.prepare([], [old], versions(old), repo=REPO, available=paths(old))
    assert latest['collision_limitation']['label'] == 'Collision limitation'
    assert 'drain holes are intentional' in latest['collision_limitation']['detail']
    assert 'scan_artifact' not in latest
    assert 'collision_limitation' not in old
    new = card(old['id'], '0.2.0')
    latest, = cat.prepare([new], [latest], versions(old, new), repo=REPO, available=paths(new))
    assert 'collision_limitation' not in latest


def test_ycb_improved_shares_the_ycb_shard_but_not_the_original_warning():
    original = card('objects/ycb/i_cups', '0.1.0')
    improved = card('objects/ycb_improved/i_cups', '0.1.0')
    live = versions(original, improved)
    current = cat.prepare([original, improved], [], live, repo=REPO,
                          available=paths(original) | paths(improved))
    output = cat.documents(current, live, [], REPO, PIN)
    old, new = json.loads(output['catalog/ycb.json'])['cards']
    assert old['id'] == original['id'] and 'collision_limitation' in old
    assert new['id'] == improved['id'] and 'collision_limitation' not in new


@pytest.mark.parametrize(('asset', 'title'), [
    ('b_toy_airplane', 'Toy Airplane Kit — Driver'),
    ('c_toy_airplane', 'Toy Airplane Kit — Socket Bit'),
    ('d_toy_airplane', 'Toy Airplane Kit — Cross-head Bit'),
    ('e_toy_airplane', 'Toy Airplane Kit — Flat-head Bit'),
    ('pitcher_base', 'Pitcher with Lid'),
])
def test_ycb_card_copy_overrides_existing_live_card_without_touching_media(asset, title):
    old = card(f'objects/ycb/{asset}', '0.1.0')
    latest, = cat.prepare([], [old], versions(old), repo=REPO, available=paths(old))
    assert latest['title'] == title and latest['subtitle']
    assert {k: latest[k] for k in ('id', 'version', 'digest', 'render_key', 'media')} == {
        k: old[k] for k in ('id', 'version', 'digest', 'render_key', 'media')}
    new = card(old['id'], '0.2.0')
    latest, = cat.prepare([new], [latest], versions(old, new), repo=REPO, available=paths(new))
    assert latest['title'] == new['title']


def test_carry_legacy_metadata_only_layout_until_its_gallery_is_ready():
    recipe = card('layouts/drawer_room', '0.1.0', kind='layout')
    recipe.update(media={}, layout_parts=[f'hf://UniEnvOrg/unienv-sim-assets/scenes/room_shell@0.1.0#sha256:{KEY}'])
    current, = cat.prepare([], [recipe], versions(recipe), repo=REPO, available=set())
    output = cat.documents([current], versions(recipe), [], REPO, PIN)
    row, = json.loads(output[cat.INDEX])['assets']
    assert row['section'] == 'scenes' and row['still'] is None and row['kind'] == 'layout'
    layout, = json.loads(output['catalog/scenes.json'])['cards']
    assert layout['layout_parts'] == recipe['layout_parts'] and layout['media'] == {}
    assert 'filament_pending' not in layout
    for changes in ({'layout_parts': []}, {'license_complete': False}):
        with pytest.raises(ValueError, match='layouts require an exact licensed closure'):
            cat.prepare([{**recipe, **changes}], [], versions(recipe), repo=REPO, available=set())


def test_prerelease_is_discoverable_without_replacing_stable_card_or_media():
    stable = card(version='0.1.0')
    future = card(version='0.1.1-lod.1')
    future['digest'] = 'b' * 64
    base = versions(stable)
    both = versions(stable, future)
    ready = cat.prepare([future], [stable], both, repo=REPO, available=paths(stable))
    assert ready == [stable]
    prior = cat.documents([stable], base, [], REPO, PIN)
    after = cat.documents(ready, both, [], REPO, PIN)
    assert {k for k in prior if prior[k] != after[k]} == {cat.INDEX}
    row, = json.loads(after[cat.INDEX])['assets']
    assert row['version'] == stable['version']
    assert row['versions'] == [both[stable['id']][1], both[stable['id']][0]]  # exact prerelease ref is retained


@pytest.mark.parametrize('with_fallback', [False, True])
def test_prerelease_only_and_yanked_cards_do_not_become_default(with_fallback):
    old = card(version='0.1.0')
    yanked = card(version='0.1.1')
    pre = card(version='0.2.0-rc.1')
    # Exporter supplies only non-yanked versions to the live version inventory.
    candidates = versions(pre, old) if with_fallback else versions(pre)
    ready = cat.prepare([pre] + ([old] if with_fallback else []), [yanked], candidates,
                        repo=REPO, available=paths(old) if with_fallback else set())
    assert ready == ([old] if with_fallback else [])
    index = json.loads(cat.documents(ready, candidates, [], REPO, PIN)[cat.INDEX])
    assert [r['version'] for r in index['assets']] == (['0.1.0'] if with_fallback else [])
    assert not any(v['version'] == '0.1.1' for r in index['assets'] for v in r['versions'])


def test_cross_tier_index_rows_and_misidentified_cards_never_reach_public_documents():
    public = card()
    nc = {**card(public['id'], '0.2.0-rc.1'), 'tier': 'nc', 'source': {'private': 'not-public'},
          'media': {'frame': {'still': 'https://private.example/secret.webp'}}}
    mix = versions(public, nc)
    with pytest.raises(ValueError, match='cross-tier source ID overlap'):
        cat.prepare([nc], [public], mix, repo=REPO, available=paths(public), excluded={public['id']})
    with pytest.raises(ValueError, match='cross-tier source ID overlap'):
        cat.documents([public], mix, [], REPO, PIN)
    wrong_scope = {**nc, 'version': public['version'], 'nc': True}
    with pytest.raises(ValueError, match='card tier disagrees'):
        cat.prepare([wrong_scope], [public], versions(public), repo=REPO, available=paths(public))
    with pytest.raises(ValueError, match='card tier disagrees'):
        cat.documents([wrong_scope], versions(public), [], REPO, PIN)


def test_layout_upgrade_exact_stills_only_and_no_downgrade():
    current = card('layouts/drawer_room', kind='layout')
    current['layout_parts'] = [f'hf://UniEnvOrg/unienv-sim-assets/scenes/room_shell@0.1.0#sha256:{KEY}']
    media = current['media']
    del media['frame']
    for entry in media.values():
        entry['render_key'] = KEY
    legacy = {**current, 'media': {}}
    v = versions(current)
    ready = cat.prepare([current], [legacy], v, repo=REPO, available=paths(current))
    output = cat.documents(ready, v, [], REPO, PIN, previous=[legacy])
    layout, = json.loads(output['catalog/scenes.json'])['cards']
    assert layout['layout_parts'] == current['layout_parts']
    assert layout['media'].keys() == media.keys()
    assert all(PIN in e['still'] and e['motion'] is None for e in layout['media'].values())
    row, = json.loads(output[cat.INDEX])['assets']
    assert row['still'] == layout['media']['ray-traced-pbr']['still']
    with pytest.raises(ValueError, match='missing render file'):
        cat.prepare([current], [legacy], v, repo=REPO, available=set())
    for invalid in ({}, {'raster-pbr': media['raster-pbr']}, {**media, 'frame': {}}, {**media, 'keyframe.x': {}},
                    {**media, 'raster-pbr': {**media['raster-pbr'], 'motion': 'clip.webm'}},
                    {**media, 'raster-pbr': {**media['raster-pbr'], 'keyframe': 'x'}},
                    {**media, 'raster-pbr': {**media['raster-pbr'], 'render_key': 'b' * 64}}):
        with pytest.raises(ValueError, match='three exact geometry stills'):
            cat.prepare([{**current, 'media': invalid}], ready, v, repo=REPO, available=paths(current))


def test_exact_selection_preserves_unlisted_cards_without_skipping_pin_checks():
    old, newer = card(version='0.1.0'), card(version='0.2.0')
    selected = card('objects/gso/box')
    old['aliases'] = ['old reverse link']
    inventory = versions(old, newer, selected)
    options = dict(repo=REPO, available=paths(old, selected))
    with pytest.raises(ValueError, match='materialize newest'):
        cat.prepare([selected], [old], inventory, **options)
    ready = cat.prepare([selected], [old], inventory, selection={selected['id']}, **options)
    assert old in ready
    with pytest.raises(ValueError, match='materialize newest'):
        cat.prepare([selected], [dict(old, digest='b' * 64)], inventory, selection={selected['id']}, **options)
