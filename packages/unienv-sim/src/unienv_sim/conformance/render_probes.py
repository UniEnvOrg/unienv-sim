"""Numerical projection and masked surface assertions shared by kit and nightly."""

import numpy as np

from unienv_sim.state import fields as f

from .scenes import host


def check_box_projection(camera, frames, labels, name, xyz, *, bounds_atol, depth_atol):
    """Check the front depth and optional link-ID footprint of the projection box."""
    k = camera.intrinsics
    x, y, z = xyz
    front = z - .09  # optical-axis depth, not range from the camera center
    u, v = round(k.fx * x / front + k.cx), round(k.fy * y / front + k.cy)
    if "seg_link" in frames:
        seg = frames["seg_link"][0]
        label = seg[v, u]
        assert labels[label] == f"{name}/box", (u, v, label)
        yy, xx = np.nonzero(seg == label)
        corners = [(k.fx * (x + dx) / (z + dz) + k.cx, k.fy * (y + dy) / (z + dz) + k.cy)
                   for dx in (-.04, .04) for dy in (-.07, .07) for dz in (-.09, .09)]
        np.testing.assert_allclose((xx.min(), yy.min()), np.min(corners, axis=0), atol=bounds_atol)
        np.testing.assert_allclose((xx.max(), yy.max()), np.max(corners, axis=0), atol=bounds_atol)
    evidence = {"expected_depth_m": float(front), "pixel": [u, v]}
    if "depth" in frames:
        width, height = camera.resolution
        depth = frames["depth"]
        assert depth.shape == (1, height, width), depth.shape
        observed = float(depth[0, v, u])
        np.testing.assert_allclose(observed, front, rtol=0., atol=depth_atol)
        evidence["depth_m"] = observed
    return evidence


def offset_cloth(world, entity, mask, dx):
    """Move only the selected cloth vertices in world X."""
    positions = host(world.state(mask)[entity][f.VERTEX_POS]).copy()
    positions[..., 0] += dx
    world.write_state({entity: {f.VERTEX_POS: positions}}, mask=mask)


def check_cloth_pixel(pipe, camera, frame, entity, *, row, pixel, depth, atol, background):
    """A moved cloth ID and metric depth appear at the new pixel, not the old one."""
    x, y = pixel
    old_x, old_y = background
    ids = host(frame["seg_visual"])
    assert ids[row, old_y, old_x] == 0, "renderer retained the pre-sync surface"
    assert pipe.segmentation_labels(camera, "visual")[ids[row, y, x]] == f"{entity}/surface/surface"
    observed = float(host(frame["depth"])[row, y, x])
    np.testing.assert_allclose(observed, depth, rtol=0., atol=atol)
    return observed


def check_mjcf_color_cards(tmp_path, route, *, native):
    """Under unit diffuse gain an sRGB texture matches a linear color factor."""
    from PIL import Image
    from unienv_sim import Asset, CameraSpec, DistantLight, Intrinsics, Lighting, ObjectSpec, Pose, SceneSpec, make_world
    from unienv_sim.world.light_texture import srgb_to_linear
    from .scenes import initialize

    levels = (32, 64, 128, 192)
    assets, geoms = [], []
    for col, value in enumerate(levels):
        Image.new('RGB', (8, 8), (value,)*3).save(tmp_path / f'{value}.png')
        assets.append(f'<texture name="t{col}" type="2d" file="{value}.png"/>')
        linear = srgb_to_linear(value / 255.)
        for row, source in enumerate((f'texture="t{col}"', f'rgba="{linear} {linear} {linear} 1"')):
            name = f'm{row}_{col}'
            assets.append(f'<material name="{name}" {source} specular="0" metallic="0" roughness="1"/>')
            geoms.append(f'<geom type="box" size=".43 .43 .01" pos="{col-1.5} {.5-row} -.01" material="{name}"/>')
    path = tmp_path / 'cards.xml'
    path.write_text('<mujoco><asset>' + ''.join(assets) + '</asset><worldbody><body name="cards">'
                    + ''.join(geoms) + '</body></worldbody></mujoco>')
    cards = Asset.load({'*': path}) if native else str(path)
    camera = CameraSpec('cam', (128, 64), Intrinsics(128., 128., 64., 32.), pose=Pose((0, 0, 4), (0, 1, 0, 0)),
                        outputs={'rgb': route})
    sun = DistantLight('sun', illuminance=np.pi * 1.2 * 2**9, angle=0., cast_shadows=False)
    scene = SceneSpec(.02, objects=[ObjectSpec('cards', cards, fixed=True)], cameras=[camera],
                      lighting=Lighting(dome=None, lights=[sun]))
    world = make_world(scene, physics=route.split('.')[0])
    try:
        for _ in range(2):  # full reload must not decode a second time
            initialize(world)
            rgb = host(world.render_pipeline.render(['cam'])['cam']['rgb'])[0]
            medians = np.array([[np.median(rgb[y-4:y+4, x-4:x+4], axis=(0, 1)) for x in (16, 48, 80, 112)]
                                for y in (16, 48)])
            # 8-bit linear quantization can round the darkest factor down
            # to 3 (sRGB 28) or up to 4 (34), depending on the renderer.
            np.testing.assert_allclose(medians, np.broadcast_to(np.array(levels)[:, None], medians.shape), atol=4)
    finally:
        world.close()


def cloth_tile(tmp_path):
    """Asymmetric swatch and PBR maps to check repeat mode, UV axes and tint."""
    from PIL import Image
    from unienv_sim.assets import PBRMaterial

    image = Image.new("RGB", (64, 64))
    for i, color in enumerate(((240, 30, 30), (30, 240, 30), (30, 30, 240), (240, 240, 30))):
        x, y = (i % 2) * 32, (i // 2) * 32
        image.paste(color, (x, y, x + 32, y + 32))
    image.save(tmp_path / "tile.png")
    Image.new("RGB", image.size, (128, 128, 255)).save(tmp_path / "normal.png")
    Image.new("RGB", image.size, (255, 180, 0)).save(tmp_path / "orm.png")
    orm = str(tmp_path / "orm.png")
    return PBRMaterial(base_color_texture=str(tmp_path / "tile.png"), normal_texture=str(tmp_path / "normal.png"),
                       metallic=1., metallic_roughness_texture=orm, occlusion_texture=orm)


def check_cloth_tile(frame):
    """Overhead test camera, 56 cm cloth centered .9 m away, four 14 cm repeats per axis."""
    pixels = host(frame["rgb"])[0, 76:414:47, 156:494:47].astype(float)
    assert pixels.min(axis=-1).max() < 100 and pixels.max(axis=-1).min() > 110
    # Red/green on the upper half, blue/yellow on the lower half of every tile.
    active = pixels > .65 * pixels.max(axis=-1, keepdims=True)
    expected = np.array([[[1, 0, 0], [0, 1, 0]], [[0, 0, 1], [1, 1, 0]]])
    np.testing.assert_array_equal(active, np.tile(expected, (4, 4, 1)))
