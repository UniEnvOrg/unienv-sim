"""UsdLux-style rig mapped to Blender's radiometric lights and World."""
from math import isclose, pi, radians

import numpy as np

from unienv_sim import DiskLight, DistantLight, PointLight, RectLight, SpotLight
from unienv_sim.world.light_texture import latlong_directions, linear_texture, sample_texture
from unienv_sim.world.lighting import candela, radiance_gain, saturation_luminance


def _background_node(tree, item, exposure, image, *, animate=False, camera_sky=False):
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
        if item.rotation or animate:
            vec = tree.nodes.new('ShaderNodeTexCoord')
            rotation = tree.nodes.new('ShaderNodeVectorRotate')
            rotation.rotation_type = 'Z_AXIS'
            rotation.inputs['Angle'].default_value = -item.rotation
            tree.links.new(vec.outputs['Generated'], rotation.inputs['Vector'])
            direction = rotation.outputs['Vector']
            if camera_sky:
                # Cycles maps U = .5 - azimuth / 2pi; the live camera sky
                # samples U = .5 + azimuth / 2pi. Negate world Y after the
                # authored Z rotation. Leave the native lighting rays alone.
                flip = tree.nodes.new('ShaderNodeVectorMath')
                flip.operation = 'MULTIPLY'
                flip.inputs[1].default_value = (1., -1., 1.)
                tree.links.new(direction, flip.inputs[0])
                direction = flip.outputs['Vector']
            tree.links.new(direction, env.inputs['Vector'])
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
    tree = world.node_tree
    tree.nodes.clear()
    out = tree.nodes.new('ShaderNodeOutputWorld')
    dome = _background_node(tree, rig.dome, rig.exposure_ev100, image)
    tree.links.new(dome.outputs[0], out.inputs['Surface'])


def environment_sun_threshold(path, layout):
    rgb = linear_texture(path, layout)
    peak = float(np.max(rgb))
    # Only extract a sun from a directional HDR highlight, not a bright but
    # almost uniform environment. World applies the clamp to the shaded radiance.
    if peak <= 2 * max(1., float(np.mean(np.max(rgb, axis=-1)))):
        return 0.
    return .5 * peak


def set_environment_shadows(scene, variant, dome, authored, eevee_options, *, threshold, exposure):
    """Use Cycles visibility or EEVEE screen-space visibility for textured light."""
    textured = dome is not None and dome.texture is not None
    shadows = bool(textured and dome.cast_shadows)
    if variant == 'cycles':
        scene.world.cycles.use_shadows = not textured or shadows
        return
    # Keep native EEVEE defaults unless an authored dome asks for occlusion.
    # Bright HDR texels also become a native shadow-casting sun where applicable.
    if textured and authored is not None and authored.cast_shadows is True:
        eevee = dict(use_raytracing=True, ray_tracing_method='SCREEN',
                     use_fast_gi=True, fast_gi_method='AMBIENT_OCCLUSION_ONLY')
    else:
        eevee = dict(use_raytracing=False, ray_tracing_method='SCREEN',
                     use_fast_gi=True, fast_gi_method='GLOBAL_ILLUMINATION')
    eevee.update({key: eevee_options[key] for key in eevee.keys() & eevee_options.keys()})
    for key, value in eevee.items():
        setattr(scene.eevee, key, value)
    scene.world.use_sun_shadow = shadows
    scene.world.sun_threshold = (10. if threshold is None else
                                 threshold * radiance_gain(dome.intensity, exposure) * max(dome.color or (1.,)))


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


def set_light(native, light, exposure, *, validate=True):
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
    if validate:
        set_rna(native, f"Light {light.name!r}", **fields)
    else:
        for field, value in fields.items():
            setattr(native, field, value)


class BakedWorldLighting:
    """Use Blender's camera-ray switch for the live renderer's separate sky."""

    def __init__(self, scene, rig, image):
        self.scene = scene
        tree = scene.world.node_tree
        tree.nodes.clear()
        self.sources = []
        for i, item in enumerate((rig.dome, rig.background)):
            node = _background_node(tree, item, rig.exposure_ev100, image, animate=True, camera_sky=i == 1)
            color = node.inputs['Color']
            tint = color.links[0].from_node.inputs[2] if color.is_linked else color
            rotation = None
            if color.is_linked:
                tex = color.links[0].from_node.inputs[1].links[0].from_node
                direction = tex.inputs['Vector'].links[0].from_node
                if i == 1:
                    direction = direction.inputs[0].links[0].from_node
                rotation = direction.inputs['Angle']
            self.sources.append((node.inputs['Strength'], tint, rotation))
        out = tree.nodes.new('ShaderNodeOutputWorld')
        path = tree.nodes.new('ShaderNodeLightPath')
        mix = tree.nodes.new('ShaderNodeMixShader')
        tree.links.new(path.outputs['Is Camera Ray'], mix.inputs[0])
        for i, source in enumerate(self.sources, 1):
            tree.links.new(source[0].node.outputs[0], mix.inputs[i])
        tree.links.new(mix.outputs[0], out.inputs['Surface'])
        scene.render.film_transparent = rig.background is None

    def keyframe(self, rig, frame):
        for (strength, tint, rotation), item in zip(self.sources, (rig.dome, rig.background)):
            strength.default_value = 0. if item is None else radiance_gain(item.intensity, rig.exposure_ev100)
            tint.default_value = (*((1., 1., 1.) if item is None or item.color is None else item.color), 1.)
            for socket in (strength, tint):
                socket.keyframe_insert('default_value', frame=frame)
            if rotation is not None:
                rotation.default_value = -item.rotation
                rotation.keyframe_insert('default_value', frame=frame)
