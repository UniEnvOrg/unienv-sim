"""Blender asset import and canonical mapping, including generated GLB caching."""
from pathlib import Path
import re

from ._mesh_cache import Part as _MeshPart


def mesh_parts(self, key, ir, path, target, handle, authored, visual_names, fingerprint, cache):
    bpy, scene = self._bpy, self._scene
    if fingerprint is not None and (hit := cache.restore(bpy, fingerprint)) is not None:
        meshes, parts = hit
        result = []
        for part in parts:
            obj = bpy.data.objects.new('UniEnv Mesh', meshes[part.mesh])
            obj.rotation_mode = 'QUATERNION'
            scene.collection.objects.link(obj)
            obj['unienv_link'], obj['unienv_visual'] = part.link, part.visual
            original = self._Matrix(part.matrix)
            obj.matrix_world = original
            result.append((obj, original, part.link, part.visual))
        return result
    before = {o.as_pointer() for o in scene.objects}
    usd = target == 'usd'
    with bpy.context.temp_override(scene=scene, view_layer=scene.view_layers[0]):
        if usd:
            status = bpy.ops.wm.usd_import(filepath=str(path), import_cameras=False, import_lights=False,
                                           import_curves=False, import_skeletons=False, import_proxy=False,
                                           import_guide=False, merge_parent_xform=False, set_frame_range=False)
        else:
            status = bpy.ops.import_scene.gltf(filepath=str(path), import_pack_images=True)
        if 'FINISHED' not in status:
            raise RuntimeError(f'{key}: Blender did not import {path}')
        scene.view_layers[0].update()
    checked = handle.consistency_passed
    result = []
    for obj in scene.objects:
        if obj.as_pointer() in before:
            continue
        if obj.type == 'LIGHT':
            # A render-role asset may not override the scene's lighting plan.
            obj.hide_render = True
        if obj.type != 'MESH':
            continue
        link, visual = usd_labels(obj, ir) if usd else (obj.get('unienv_link'), obj.get('unienv_visual'))
        if link is None and visual is None and authored:
            link, visual = authored_labels(obj, visual_names, handle.body_map, checked,
                                           key=key, usd_labels=self._usd_labels if usd else None)
        result.append((obj, obj.matrix_world.copy(), link, visual))
    if (fingerprint is not None and result
            and all(link in visual_names and visual in visual_names[link] for _, _, link, visual in result)):
        cache.remember(bpy, fingerprint, (_MeshPart(obj.data.name, tuple(map(tuple, matrix)), link, visual)
                              for obj, matrix, link, visual in result), (obj.data for obj, *_ in result))
    return result


def apply_gltf_occlusion(material):
    """Wire the Blender glTF importer's export-only AO input into the diffuse color."""
    tree = material.node_tree
    if tree is None:
        return False
    ao = next((node.inputs.get('Occlusion') for node in tree.nodes
               if node.type == 'GROUP' and node.node_tree is not None
               and node.node_tree.name == 'glTF Material Output'), None)
    if ao is None or not ao.is_linked:
        return False
    output = next((node for node in tree.nodes if node.type == 'OUTPUT_MATERIAL' and node.is_active_output), None)
    if output is None or not output.inputs['Surface'].is_linked:
        return False
    shader = output.inputs['Surface'].links[0].from_node
    # The native glTF unlit / legacy specular-glossiness extensions can use
    # different shader roots. Do not change their shader graph.
    if shader.type != 'BSDF_PRINCIPLED':
        return False
    base = shader.inputs['Base Color']
    if not any(node.label == 'UniEnv glTF occlusion' for node in tree.nodes):
        multiply = tree.nodes.new('ShaderNodeMixRGB')
        multiply.label = 'UniEnv glTF occlusion'
        multiply.blend_type = 'MULTIPLY'
        multiply.inputs[0].default_value = 1.
        if base.is_linked:
            tree.links.new(base.links[0].from_socket, multiply.inputs[1])
        else:
            multiply.inputs[1].default_value = base.default_value
        tree.links.new(ao.links[0].from_socket, multiply.inputs[2])
        tree.links.new(multiply.outputs[0], base)
    return True


def import_splat(self, spec):
    bpy, scene = self._bpy, self._scene
    path = Path(spec.file).expanduser()
    before = {obj.as_pointer() for obj in scene.objects}
    with bpy.context.temp_override(scene=scene, view_layer=scene.view_layers[0]):
        if path.suffix.lower() == '.ply':
            status = bpy.ops.wm.ply_import(filepath=str(path), forward_axis='Y', up_axis='Z')
        elif path.suffix.lower() == '.spz':
            status = bpy.ops.wm.spz_import(filepath=str(path))
        else:
            raise ValueError(f'{spec.name}: Blender splats require a 3DGS .ply or .spz file')
        scene.view_layers[0].update()
    imported = [obj for obj in scene.objects if obj.as_pointer() not in before]
    if ('FINISHED' not in status or not imported or
            any(obj.type != 'POINTCLOUD' or obj.data.type != 'GAUSSIAN_SPLAT' for obj in imported)):
        raise ValueError(f'{spec.name}: {path} did not import as native Blender Gaussian splats')
    return [(obj, obj.matrix_world.copy()) for obj in imported]


def usd_labels(obj, ir):
    # Render-role USD exports use L<link>_name/V<visual>_<part>_name.
    # Numeric canonical indexes survive Blender's shortening and suffixing.
    link = re.match(r'L(\d+)_', obj.parent.name) if obj.parent else None
    vis = re.match(r'V(\d+)_\d+_', obj.name)
    if link and vis:
        try:
            link_ir = ir.links[int(link.group(1))]
            return link_ir.name, link_ir.visuals[int(vis.group(1))].name
        except IndexError:
            pass
    return None, None


def authored_labels(obj, visuals, aliases, checked, *, key, usd_labels):
    def names(node):
        # Blender resolves data-block name collisions across assets with a .NNN suffix.
        return (node.name, re.sub(r'\.\d{3,}$', '', node.name))

    ancestor = obj
    link = None
    while ancestor is not None and link is None:
        link = next((aliases.get(name, name) for name in names(ancestor)
                     if aliases.get(name, name) in visuals), None)
        ancestor = ancestor.parent
    if link is None and checked and len(visuals) == 1:
        # The stock glTF importer represents a named, checked rigid scene as
        # one link; any number of mesh parts can implement its one visual.
        link = next(iter(visuals))
    if link is None:
        return None, None
    matches = visuals[link]
    visual = None
    for name in names(obj):
        if usd_labels is not None:
            visual = usd_labels.resolve(key, link, name, matches)
        elif name in matches:
            visual = name
        if visual is not None:
            break
    if visual is None and len(matches) == 1:
        visual = next(iter(matches))
    return link, visual
