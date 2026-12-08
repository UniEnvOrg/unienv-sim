"""Compositor pass routing and EXR decoding."""
import numpy as np

from . import _native_options
from .cryptomatte import object_hash
from .lighting import set_rna

_ENGINE = {'cycles': 'CYCLES', 'eevee': 'BLENDER_EEVEE'}


def add_rgb_compositor(self, variant, name, stops):
    # Persistent subgroups are isolated from the per-pass routing tree.
    group = self._bpy.data.node_groups.new(name, 'CompositorNodeTree')
    group.interface.new_socket(name='Image', in_out='INPUT', socket_type='NodeSocketColor')
    group.interface.new_socket(name='Image', in_out='OUTPUT', socket_type='NodeSocketColor')
    start = group.nodes.new('NodeGroupInput')
    end = group.nodes.new('NodeGroupOutput')
    exposure = group.nodes.new('CompositorNodeExposure')
    set_rna(exposure.inputs['Exposure'], name, default_value=stops)
    group.links.new(start.outputs['Image'], exposure.inputs['Image'])
    group.links.new(exposure.outputs['Image'], end.inputs['Image'])
    self._rgb_compositors[variant].append(group)
    return group


def _passes(self, variant, outputs):
    s = self._scene
    _native_options.bind_view(self, s, variant)
    if s.render.engine != _ENGINE[variant]:
        s.render.engine = _ENGINE[variant]
    s.render.compositor_device = ('CPU' if variant == 'cycles' and s.cycles.device == 'CPU' else 'GPU')
    key = variant, frozenset(outputs)
    if self._pass_key == key:
        return
    # EEVEE persistence can retain a degraded render session. Keep the
    # native cache for Cycles only, including when the same scene switches engines.
    s.render.use_persistent_data = variant == 'cycles'
    q = s.view_layers[0]
    seg = any(k.startswith('seg_') for k in outputs)
    q.use_pass_z = 'depth' in outputs
    q.use_pass_normal = 'normals' in outputs
    q.use_pass_cryptomatte_object = seg
    q.pass_cryptomatte_depth = 2
    tree = self._tree
    tree.nodes.clear()
    r = tree.nodes.new('CompositorNodeRLayers')
    r.scene, r.layer = s, q.name
    q.update_render_passes()
    out = tree.nodes.new('CompositorNodeOutputFile')
    out.format.file_format = 'OPEN_EXR_MULTILAYER'
    out.format.color_depth = '32'
    out.format.exr_codec = 'NONE'
    out.directory = str(self._scratch)
    out.file_name = 'frame'
    out.save_as_render = False
    out.file_output_items.clear()
    passes = [('rgb', 'Image', 'RGBA'), ('depth', 'Depth', 'FLOAT'), ('normals', 'Normal', 'VECTOR')]
    for output, name, typ in passes + ([('seg', 'CryptoObject00', 'RGBA')] if seg else []):
        if output in outputs or output == 'seg':
            out.file_output_items.new(socket_type=typ, name=output)
            socket = r.outputs[name]
            if output == 'rgb':
                for subgroup in self._rgb_compositors[variant]:
                    node = tree.nodes.new('CompositorNodeGroup')
                    node.node_tree = subgroup
                    tree.links.new(socket, node.inputs['Image'])
                    socket = node.outputs['Image']
            tree.links.new(socket, out.inputs[-2])
    self._pass_key = key


def segmentation_pass(part, output, dest, luts, ids_by_object, segmentation):
    raw = part.channels['seg.r'].pixels.view(np.uint32)
    if output not in luts:
        level = output[4:]
        mapping = {0: 0}
        for name, values in ids_by_object.items():
            key = object_hash(name)
            if level == 'class':
                label = segmentation.lookups['link', 'class'][values['link']] if segmentation is not None else 0
            else:
                label = values[level]
            if key in mapping and mapping[key] != label:
                raise RuntimeError(f'Cryptomatte object hash collision for {name!r}')
            mapping[key] = label
        keys = np.asarray(sorted(mapping), dtype=np.uint32)
        luts[output] = keys, np.array([mapping[k] for k in keys], dtype=np.int32)
    keys, lookup = luts[output]
    idx = keys.searchsorted(raw).clip(0, len(keys)-1)
    coverage = part.channels['seg.g'].pixels
    dest[:] = np.where((keys[idx] == raw) & (coverage >= .5), lookup[idx], 0)


def decode_frame(self, file, camera, variant, outputs, buffers, i, rotation, rig):
    with self._exr.File(str(file), separate_channels=True) as ex:
        for part in ex.parts:
            name = part.header['name']
            channels = part.channels
            if name == 'rgb':
                self._rgb(channels, camera, rotation, rig, buffers['rgb'][i], variant)
            elif name == 'depth':
                z = channels['depth.V'].pixels
                buffers['depth'][i] = np.where((z >= camera.near) & (z <= camera.far), z, np.inf)
            elif name == 'normals':
                n = np.stack([channels[f'normals.{c}'].pixels for c in 'XYZ'], axis=-1)
                n = n @ rotation
                n[~np.any(n, axis=-1)] = np.nan
                buffers['normals'][i] = n
            elif name == 'seg':
                for output in outputs:
                    if output.startswith('seg_'):
                        segmentation_pass(part, output, buffers[output][i], self._luts, self._ids_by_object, self.segmentation)
