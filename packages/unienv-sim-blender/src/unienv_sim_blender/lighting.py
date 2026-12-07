"""UsdLux-style rig mapped to Blender's radiometric lights and World."""
from math import pi, radians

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


def set_light(native, light, exposure):
    native.color = light.color
    native.use_shadow = light.cast_shadows
    # Work in exposure-normalized linear units, not lamp electrical watts.
    scale = 1. / saturation_luminance(exposure)
    if isinstance(light, DistantLight):
        native.energy = light.illuminance * scale
        native.angle = radians(light.angle)
    elif isinstance(light, SpotLight):
        native.spot_size = radians(2 * light.cone_angle)
        native.spot_blend = light.cone_softness
        native.shadow_soft_size = light.radius
        # Blender's on-axis spot normalization is the point-source 4*pi;
        # the core specifies total flux integrated over the authored cone.
        native.energy = 4*pi*candela(light)*scale
    elif isinstance(light, PointLight):
        native.energy = light.power * scale
        native.shadow_soft_size = light.radius
    elif isinstance(light, RectLight):
        native.shape = 'RECTANGLE'
        native.size, native.size_y = light.size
        native.energy = light.power * scale
    elif isinstance(light, DiskLight):
        native.shape = 'DISK'
        native.size = 2*light.radius
        native.energy = light.power * scale
