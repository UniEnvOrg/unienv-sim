"""S1 consumes resolved canonical images without importing geometry."""

from hashlib import sha256
import json
from math import pi

import pytest

from unienv_sim.assets.ir import Box
from unienv_sim.scene import Choice, Uniform
from unienv_sim_collection.scenes import TableRecipe, hdri_lighting, tabletop_material
from unienv_sim_collection.scenes.table import _table_spec
from unienv_sim import Pose


@pytest.fixture
def media(tmp_path, monkeypatch):
    pytest.importorskip("unienv_sim_assets")
    monkeypatch.setenv("UNIENV_SIM_ASSETS_LOCAL", str(tmp_path))
    return tmp_path


def package(root, kind, slug, filename, **metadata):
    folder = root / kind / slug
    folder.mkdir(parents=True)
    hashes = {}
    for name in {filename, *metadata.get("maps", {}).values()}:
        (folder / name).write_bytes(name.encode())  # the loader verifies paths, not pixels
        hashes[name] = sha256((folder / name).read_bytes()).hexdigest()
    (folder / "manifest.json").write_text(json.dumps({"sources": {"*": filename}, "hashes": hashes}))
    (folder / "package.json").write_text(json.dumps(dict(id=f"{kind}/{slug}", kind=kind, version="0.1.0",
        licenses={"**": "CC0-1.0"}, metadata=metadata)))
    return f"local://{kind}/{slug}@0.1.0", folder / filename


def test_hdri_package_curated_yaw(media):
    ref, path = package(media, "hdri", "studio", "studio_1k.hdr", rotation_deg=-90.0)
    other, other_path = package(media, "hdri", "room", "room_1k.hdr", rotation_deg=45.0)
    (path.parent / "studio_2k.hdr").touch()  # Extra media is not the selected source.
    dome = hdri_lighting([ref], intensity=350).dome
    assert dome.texture == str(path) and dome.rotation == pytest.approx(-pi / 2)
    assert dome.visible and dome.intensity == 350
    with pytest.raises(ValueError, match="different default rotations"):
        hdri_lighting([ref, other], intensity=350)
    dome = hdri_lighting([ref, other], intensity=350, rotation=.25, background=False).dome
    assert isinstance(dome.texture, Choice) and dome.texture.options == (str(path), str(other_path))
    assert dome.rotation == .25 and not dome.visible
    assert isinstance(hdri_lighting([path], intensity=350).dome.rotation, Uniform)


def test_tabletop_texture_changes_only_material(media):
    ref, path = package(media, "texture", "wood", "wood.jpg", name="Wood sample")
    finish = tabletop_material(ref)
    spec = _table_spec("table", TableRecipe(material=finish), Pose())
    base = spec.asset.ir.links[0]
    assert isinstance(base.collisions[0].geometry, Box) and isinstance(base.visuals[0].geometry, Box)
    assert base.visuals[0].material == finish
    assert finish.base_color_texture == str(path) and finish.base_color == (1, 1, 1, 1)
    with pytest.raises(ValueError, match="Expected a hdri package"):
        hdri_lighting([ref], intensity=350)


def test_cloth_visual_uses_pinned_fabric_tile(media):
    from unienv_sim_collection.scenes import cloth_visual

    # Mirror material/woven_linen@0.1.0 locally without downloading the texture payloads.
    maps = {"base_color": "color.jpg", "normal": "normal.jpg", "orm": "orm.jpg"}
    ref, path = package(media, "material", "woven_linen", "color.jpg", maps=maps, physical_class="fabric", tile_size_m=.256)
    mat, tile = cloth_visual(ref)
    assert tile == .256
    assert mat.base_color_texture == str(path)
    assert mat.normal_texture == str(path.parent / "normal.jpg")
    assert mat.metallic_roughness_texture == mat.occlusion_texture == str(path.parent / "orm.jpg")
    other, _ = package(media, "material", "stone", "color.jpg", maps=maps, physical_class="stone", tile_size_m=.5)
    with pytest.raises(ValueError, match="physical class"):
        cloth_visual(other)
