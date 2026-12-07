"""UsdLux-style rig mapped to Blender's radiometric lights and World."""
from math import isclose, pi, radians

import numpy as np

from unienv_sim import DiskLight, DistantLight, PointLight, RectLight, SpotLight
from unienv_sim.world.light_texture import latlong_directions, linear_texture, sample_texture
from unienv_sim.world.lighting import candela, radiance_gain, saturation_luminance


def _background_node(tree, item, exposure, image):
    node = tree.nodes.new('ShaderNodeBackground')
    if item is None:
        node.inputs['Strength'].default_value = 0.
        return node
    node.inputs['Strength'].default_value = radiance_gain(item.intensity, exposure)
    tint = (*((1., 1., 1.) if item.color is None else item.color), 1.)
    if item.texture is None:
        node.inputs['Color'].default_value = tint
    else:
        env = tree.nodes.new('ShaderNodeTexEnvironment')
        env.image = image(item.texture, item.layout)
        env.projection = 'EQUIRECTANGULAR'
        if item.rotation:
            vec = tree.nodes.new('ShaderNodeTexCoord')
            rotation = tree.nodes.new('ShaderNodeVectorRotate')
            rotation.rotation_type = 'Z_AXIS'
            rotation.inputs['Angle'].default_value = -item.rotation
            tree.links.new(vec.outputs['Generated'], rotation.inputs['Vector'])
            tree.links.new(rotation.outputs['Vector'], env.inputs['Vector'])
        mul = tree.nodes.new('ShaderNodeMixRGB')
        mul.blend_type = 'MULTIPLY'
        mul.inputs[0].default_value = 1.
        mul.inputs[2].default_value = tint
        tree.links.new(env.outputs['Color'], mul.inputs[1])
        tree.links.new(mul.outputs[0], node.inputs['Color'])
    return node


def load_environment(bpy, path, layout):
    # Core decoder handles scene-linear EXR/HDR, sRGB LDR and baked gradients
    # consistently. Blender's pixel API uses a bottom-left raster origin.
    path = str(path)
    if layout == 'latlong' and not path.lower().endswith('.npy'):
        # Native image buffers carry the source colorspace and sampling metadata.
        return bpy.data.images.load(path, check_existing=False)
    rgb = linear_texture(path, layout)
    if layout == 'cubemap':
        h = rgb.shape[1] // 2
        rgb = sample_texture(rgb, latlong_directions(h, 2*h), layout=layout)
    h, w, _ = rgb.shape
    image = bpy.data.images.new('UniEnv Environment', width=w, height=h, float_buffer=True)
    rgba = np.ones((h, w, 4), np.float32)
    rgba[..., :3] = rgb[::-1]
    image.pixels.foreach_set(rgba.ravel())
    image.update()
    image.pack()
    return image


def make_world_nodes(world, rig, image):
    world.use_nodes = True
    tree = world.node_tree
    tree.nodes.clear()
    out = tree.nodes.new('ShaderNodeOutputWorld')
    dome = _background_node(tree, rig.dome, rig.exposure_ev100, image)
    tree.links.new(dome.outputs[0], out.inputs['Surface'])


def set_rna(owner, label, **fields):
    """RNA setters clamp silently. Require the value Blender would actually use."""
    for field, value in fields.items():
        setattr(owner, field, value)
        actual = getattr(owner, field)
        if isinstance(value, (tuple, list)):
            matches = np.allclose(tuple(actual), value, rtol=2e-6, atol=1e-12)
        elif isinstance(value, str):
            matches = actual == value
        else:
            matches = isclose(actual, value, rel_tol=2e-6, abs_tol=1e-12)
        if not matches:
            raise ValueError(f"{label}: Blender cannot represent {field}={value!r} (RNA returned {actual!r})")


def set_light(native, light, exposure):
    fields = dict(color=light.color, use_shadow=light.cast_shadows)
    # Work in exposure-normalized linear units, not lamp electrical watts.
    scale = 1. / saturation_luminance(exposure)
    if isinstance(light, DistantLight):
        fields.update(energy=light.illuminance * scale, angle=radians(light.angle))
    elif isinstance(light, SpotLight):
        fields.update(spot_size=radians(2 * light.cone_angle), spot_blend=light.cone_softness,
                      shadow_soft_size=light.radius)
        # Blender's on-axis spot normalization is the point-source 4*pi;
        # the core specifies total flux integrated over the authored cone.
        fields['energy'] = 4*pi*candela(light)*scale
    elif isinstance(light, PointLight):
        fields.update(energy=light.power * scale, shadow_soft_size=light.radius)
    elif isinstance(light, RectLight):
        fields.update(shape='RECTANGLE', size=light.size[0], size_y=light.size[1], energy=light.power * scale)
    elif isinstance(light, DiskLight):
        fields.update(shape='DISK', size=2*light.radius, energy=light.power * scale)
    # Cycles ignores this EEVEE setting. EEVEE can sample the authored emitter
    # extent across render samples instead of casting only a hard center shadow.
    native.use_shadow_jitter = light.cast_shadows
    set_rna(native, f"Light {light.name!r}", **fields)
