import pytest
from unienv_sim_assets.publish.checks import privacy


def write_usd(tmp_path, assignment, suffix="usda"):
    name = f"base.{suffix}"
    (tmp_path / name).write_text(f'''#usda 1.0
def Xform "RootNode" {{
    {assignment}
    def Xform "Geometry" {{
        def Mesh "Mesh" {{}}
    }}
}}
''', encoding="utf-8")
    return name


@pytest.mark.parametrize(("field", "value"), [
    ("string prim", "/RootNode/Geometry/Mesh"),
    ("custom string OmniUsdPrimPath", "/RootNode/Geometry/Mesh"),
    ("custom string OmniUsdPrimPath", "/World/sm_hammer_01/sm_hammer_handle_01"),
])
@pytest.mark.parametrize("suffix", ["usda", "usd"])
def test_g10_allows_only_the_usd_prim_selector(tmp_path, field, value, suffix):
    name = write_usd(tmp_path, f'{field} = "{value}"', suffix)
    privacy(tmp_path, [name], external=[name])


@pytest.mark.parametrize("value", [
    "/home/artist/scene",
    "/Users/artist/scene",
    "/tmp/scene",
    r"C:\\project\\scene.usda",
    "file:///tmp/scene.usda",
    "FILE://server/share/scene.usda",
    r"\\\\server\\share\\scene.usda",
    "//server/share/scene.usda",
    "/RootNode/../../home/artist/scene",
    "/RootNode/Geometry/scene.usda",
    "/AnotherRoot/Geometry/Mesh",
])
def test_g10_still_rejects_paths_in_omni_prim_field(tmp_path, value):
    name = write_usd(tmp_path, f'custom string OmniUsdPrimPath = "{value}"')
    with pytest.raises(ValueError, match="Private path"):
        privacy(tmp_path, [name], external=[name])


@pytest.mark.parametrize(("assignment", "suffix"), [
    ('custom string OmniUsdPrimPath = "/RootNode/Geometry/Mesh" # /tmp/private', "usda"),
    ('custom string OmniUsdPrimPath = "/RootNode/Geometry/Mesh"', "txt"),
    ('custom string OtherField = "/RootNode/Geometry/Mesh"', "usda"),
])
def test_g10_exemption_does_not_hide_other_text(tmp_path, assignment, suffix):
    name = write_usd(tmp_path, assignment, suffix)
    with pytest.raises(ValueError, match="Private path"):
        privacy(tmp_path, [name], external=[name])


@pytest.mark.parametrize("entry", ['double "/physics/pickingForce" = 7.62',
                                  'string boundCamera = "/OmniverseKit_Persp"'])
@pytest.mark.parametrize("suffix", ["usd", "usda"])
def test_g10_accepts_exact_omniverse_metadata(tmp_path, entry, suffix):
    name = write_usd(tmp_path, entry, suffix)
    privacy(tmp_path, [name], external=[name])


@pytest.mark.parametrize(("entry", "suffix"), [
    ('double "/physics/local/review" = 2', 'usda'),
    ('string key = "/physics/pickingForce"', 'usda'),
    ('string boundCamera = "/home/artist/camera.usda"', 'usda'),
    ('string other = "/OmniverseKit_Persp"', 'usda'),
    ('string boundCamera = "/OmniverseKit_Persp/private.usda"', 'usda'),
    ('string boundCamera = "/OmniverseKit_Persp" # /tmp/scene.usda', 'usda'),
    ('double "/physics/pickingForce" = 7.62 # file:///home/artist/scene', 'usda'),
    ('double "/physics/pickingForce" = 7.62', 'txt'),
])
def test_g10_still_scans_paths_near_omniverse_metadata(tmp_path, entry, suffix):
    name = write_usd(tmp_path, entry, suffix)
    with pytest.raises(ValueError, match="Private path"):
        privacy(tmp_path, [name], external=[name])


@pytest.mark.parametrize("identity", ["testartista", "testrenderhosta"])
def test_g10_still_scans_identity_next_to_omniverse_metadata(tmp_path, monkeypatch, identity):
    from unienv_sim_assets.publish import checks

    monkeypatch.setattr(checks.getpass, "getuser", lambda: "testartista")
    monkeypatch.setattr(checks.socket, "gethostname", lambda: "testrenderhosta")
    name = write_usd(tmp_path, 'string boundCamera = "/OmniverseKit_Persp" # ' + identity)
    with pytest.raises(ValueError, match="Private path"):
        privacy(tmp_path, [name], external=[name])


@pytest.mark.parametrize("suffix", ["usd", "usdc"])
def test_privacy_scans_crate_metadata_and_fails_closed(tmp_path, suffix):
    pytest.importorskip("pxr")
    from pxr import Sdf

    path = tmp_path / f"model.{suffix}"
    layer = Sdf.Layer.CreateAnonymous()
    prim = Sdf.CreatePrimInLayer(layer, "/RootNode")
    prim.customData = {"label": "public"}
    assert layer.Export(str(path), args={"format": "usdc"})
    assert path.read_bytes().startswith(b"PXR-USDC")
    privacy(tmp_path, [path.name])

    prim.customData = {"default": Sdf.AssetPath("/home/example/texture.png")}
    assert layer.Export(str(path), args={"format": "usdc"})
    with pytest.raises(ValueError, match="Private path, user or host"):
        privacy(tmp_path, [path.name])

    path.write_bytes(b"PXR-USDC")
    with pytest.raises(ValueError, match="Cannot inspect binary USD"):
        privacy(tmp_path, [path.name])


def test_g10_text_usd_asset_path_in_custom_data(tmp_path):
    name = write_usd(tmp_path, 'asset inputs:file = @./a.png@ (customData = { asset default = @/home/example/a.png@ })')
    with pytest.raises(ValueError, match="Private path"):
        privacy(tmp_path, [name])


@pytest.mark.parametrize('format', ['usda', 'usdc'])
@pytest.mark.parametrize('field', ['attribute', 'metadata', 'asset', 'nested_asset', 'reference', 'payload', 'sublayer'])
def test_retained_upstream_usd_is_only_for_strings(tmp_path, field, format):
    pytest.importorskip('pxr')
    from pxr import Sdf

    layer = Sdf.Layer.CreateAnonymous()
    prim = Sdf.CreatePrimInLayer(layer, '/Root')
    value = '/abs/x.png'
    if field == 'metadata':
        layer.customLayerData = {'label': value}
    elif field == 'attribute':
        Sdf.AttributeSpec(prim, 'label', Sdf.ValueTypeNames.String).default = value
    elif field == 'asset':
        Sdf.AttributeSpec(prim, 'file', Sdf.ValueTypeNames.Asset).default = Sdf.AssetPath(value)
    elif field == 'nested_asset':
        prim.customData = {'nested': {'file': Sdf.AssetPath(value)}}
    elif field == 'reference':
        prim.referenceList.prependedItems = [Sdf.Reference(value)]
    elif field == 'payload':
        prim.payloadList.prependedItems = [Sdf.Payload(value)]
    else:
        layer.subLayerPaths = [value]
    name = 'model.usd'
    assert layer.Export(str(tmp_path / name), args={'format': format})
    with pytest.raises(ValueError, match='Private path'):
        privacy(tmp_path, [name], external=[name])  # No opt-in.
    with pytest.raises(ValueError, match='Private path'):
        privacy(tmp_path, [name], upstream_path_metadata='retained')  # Authored.
    with pytest.raises(ValueError, match='Private path'):
        privacy(tmp_path, [name], external=[name], upstream_path_metadata='retained', modified=[name])
    if field in {'attribute', 'metadata'}:
        assert privacy(tmp_path, [name], external=[name], upstream_path_metadata='retained') == {
            'upstream_metadata_paths': {name: 1}}
    else:
        with pytest.raises(ValueError, match='Private path'):
            privacy(tmp_path, [name], external=[name], upstream_path_metadata='retained')


@pytest.mark.parametrize('suffix', ['usda', 'usdc'])
@pytest.mark.parametrize('identity', ['testartista', 'testrenderhosta'])
def test_retained_metadata_never_exempts_identity(tmp_path, monkeypatch, identity, suffix):
    pytest.importorskip('pxr')
    from pxr import Sdf
    from unienv_sim_assets.publish import checks

    monkeypatch.setattr(checks.getpass, 'getuser', lambda: 'testartista')
    monkeypatch.setattr(checks.socket, 'gethostname', lambda: 'testrenderhosta')
    layer = Sdf.Layer.CreateAnonymous()
    layer.customLayerData = {'label': f'/abs/{identity}/x.png'}
    name = f'model.{suffix}'
    assert layer.Export(str(tmp_path / name))
    with pytest.raises(ValueError, match='Private path'):
        privacy(tmp_path, [name], external=[name], upstream_path_metadata='retained')


def test_retained_metadata_does_not_exempt_comments_or_other_file_types(tmp_path):
    pytest.importorskip('pxr')
    name = write_usd(tmp_path, 'string label = "/abs/name" # /abs/name')
    (tmp_path / 'notes.txt').write_text('/abs/name')
    for path in (name, 'notes.txt'):
        with pytest.raises(ValueError, match='Private path'):
            privacy(tmp_path, [path], external=[path], upstream_path_metadata='retained')


@pytest.mark.parametrize('suffix', ['usda', 'usdc'])
def test_retained_metadata_accounts_for_escaped_backslashes(tmp_path, suffix):
    pytest.importorskip('pxr')
    from pxr import Sdf

    layer = Sdf.Layer.CreateAnonymous()
    layer.customLayerData = {'messages': r'input C:\project\source, record \note'}
    name = f'model.{suffix}'
    assert layer.Export(str(tmp_path / name))
    assert privacy(tmp_path, [name], external=[name], upstream_path_metadata='retained') == {
        'upstream_metadata_paths': {name: 2}}
