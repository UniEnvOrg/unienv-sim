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
    consistency = getattr(handle, 'consistency', None)
    checked = getattr(handle, 'consistency_passed', False) or (consistency is not None and consistency.ok)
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
            link, visual = authored_labels(obj, visual_names, handle.body_map, checked)
        result.append((obj, obj.matrix_world.copy(), link, visual))
    if (fingerprint is not None and result
            and all(link in visual_names and visual in visual_names[link] for _, _, link, visual in result)):
        cache.remember(bpy, fingerprint, (_MeshPart(obj.data.name, tuple(map(tuple, matrix)), link, visual)
                              for obj, matrix, link, visual in result), (obj.data for obj, *_ in result))
    return result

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

def authored_labels(obj, visuals, aliases, checked):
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
    visual = next((name for name in names(obj) if name in matches), None)
    if visual is None and len(matches) == 1:
        visual = next(iter(matches))
    return link, visual
