"""Stage canonical XYZ samples into Blender's native Geometry Nodes bakes."""

from struct import pack

import numpy as np

CACHE_MODIFIER = 'UniEnv packed geometry'


class PointCache:
    def __init__(self, path, count, frames):
        self.path = path
        self.count = count
        self.frames = frames
        self.stream = path.open('wb')
        self.stream.write(pack('<12siiffi', b'POINTCACHE2\0', 1, count, 1., 1., frames))

    def append(self, vertices):
        xyz = np.ascontiguousarray(vertices, dtype='<f4')
        if xyz.shape != (self.count, 3) or not np.isfinite(xyz).all():
            raise ValueError('Geometry bake requires a fixed number of finite XYZ positions')
        self.stream.write(memoryview(xyz).cast('B'))

    def close(self):
        self.stream.close()

    def finish(self, bpy, obj, directory, relative):
        self.close()
        # Blender's bake operator evaluates the entire scene on each frame.
        # Use an isolated, animation-free staging object so the cost is linear
        # in the number of exported surfaces. PC2 is solely a temporary input.
        scene = bpy.data.scenes.new('UniEnv geometry bake staging')
        scratch = bpy.data.objects.new('UniEnv bake input', obj.data)
        scene.collection.objects.link(scratch)
        scene.frame_start, scene.frame_end = 1, self.frames
        src = scratch.modifiers.new('Temporary sample input', 'MESH_CACHE')
        src.cache_format = 'PC2'
        src.frame_start = 1.
        src.interpolation = 'NONE'
        src.filepath = str(self.path)
        geom = scratch.modifiers.new(CACHE_MODIFIER, 'NODES')
        geom.node_group = _bake_group(bpy)
        bake = geom.bakes[0]
        bake.bake_mode = 'ANIMATION'
        bake.use_custom_simulation_frame_range = True
        bake.frame_start, bake.frame_end = 1, self.frames
        bake.bake_target = 'PACKED' if directory is None else 'DISK'
        if directory is not None:
            bake.use_custom_path = True
            bake.directory = geom.bake_directory = str(directory)
        try:
            with bpy.context.temp_override(scene=scene, view_layer=scene.view_layers[0], active_object=scratch, object=scratch):
                result = bpy.ops.object.geometry_node_bake_single(session_uid=scratch.session_uid,
                                                                 modifier_name=geom.name, bake_id=bake.bake_id)
                if 'FINISHED' not in result:
                    raise RuntimeError(f'Blender could not bake {obj.name}: {result}')
                if directory is not None:
                    bake.directory = geom.bake_directory = '//' + relative
                # The native copy operator carries the packed Bake data with
                # the modifier. Run on the intended source and destination only.
                with bpy.context.temp_override(selected_objects=[scratch, obj], selected_editable_objects=[scratch, obj]):
                    copied = bpy.ops.object.modifier_copy_to_selected(modifier=geom.name)
                    if 'FINISHED' not in copied or CACHE_MODIFIER not in obj.modifiers:
                        raise RuntimeError(f'Blender could not install the bake on {obj.name}: {copied}')
            obj.modifiers.move(len(obj.modifiers) - 1, 0)
        finally:
            bpy.data.objects.remove(scratch, do_unlink=True)
            bpy.data.scenes.remove(scene)


def _bake_group(bpy):
    group = bpy.data.node_groups.new('UniEnv baked geometry', 'GeometryNodeTree')
    group.use_fake_user = True
    for side in ('INPUT', 'OUTPUT'):
        group.interface.new_socket(name='Geometry', socket_type='NodeSocketGeometry', in_out=side)
    inp = group.nodes.new('NodeGroupInput')
    bake = group.nodes.new('GeometryNodeBake')
    bake.bake_items.new('GEOMETRY', 'Geometry')
    out = group.nodes.new('NodeGroupOutput')
    group.links.new(inp.outputs['Geometry'], bake.inputs['Geometry'])
    group.links.new(bake.outputs['Geometry'], out.inputs['Geometry'])
    return group
