"""Canonical active particle slots to native Blender Geometry Nodes surfaces."""
from dataclasses import dataclass

import numpy as np


@dataclass
class ParticleSurface:
    mesh: object
    object: object
    active: object
    capacity: int

    def place(self, positions, active):
        active = np.asarray(active)
        if positions.shape != (self.capacity, 3) or active.shape != (self.capacity,) or active.dtype != np.bool_:
            raise ValueError(f"{self.object.name}: expected {self.capacity} canonical particle slots and boolean mask")
        if not np.isfinite(positions[active]).all():
            raise ValueError(f"{self.object.name}: active particle positions must be finite")
        self.object.hide_render = not active.any()
        if self.object.hide_render:
            return
        # Inactive entries can contain arbitrary sentinel coordinates. Geometry
        # Nodes applies the boolean attribute before instancing or voxelization.
        co = np.where(active[:, None], positions, 0).astype(np.float32, copy=False)
        self.mesh.vertices.foreach_set('co', co.ravel())
        self.active.data.foreach_set('value', active)
        self.mesh.update()


def make_particle_surface(bpy, obj, material, capacity, radius, liquid, *, smooth):
    mesh = obj.data
    mesh.vertices.add(capacity)
    active = mesh.attributes.new('unienv_particle_active', 'BOOLEAN', 'POINT')
    group = bpy.data.node_groups.new('UniEnv Particle Surface', 'GeometryNodeTree')
    group.interface.new_socket(name='Geometry', in_out='INPUT', socket_type='NodeSocketGeometry')
    group.interface.new_socket(name='Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')
    obj.modifiers.new('UniEnv Particle Surface', 'NODES').node_group = group
    new, link = group.nodes.new, group.links.new
    source, sink = new('NodeGroupInput'), new('NodeGroupOutput')
    selection = new('GeometryNodeInputNamedAttribute')
    selection.data_type = 'BOOLEAN'
    selection.inputs['Name'].default_value = active.name
    points = new('GeometryNodeMeshToPoints')
    link(source.outputs['Geometry'], points.inputs['Mesh'])
    link(selection.outputs['Attribute'], points.inputs['Selection'])
    if liquid:
        volume = new('GeometryNodePointsToVolume')
        # Voxel Amount adapts to the active bounding box and caps grid extent;
        # a single outlier cannot make an unbounded fine-grid allocation.
        volume.inputs['Resolution Mode'].default_value = 'Amount'
        volume.inputs['Voxel Amount'].default_value = 96.
        volume.inputs['Radius'].default_value = 1.7 * radius
        volume.inputs['Density'].default_value = 1.
        link(points.outputs['Points'], volume.inputs['Points'])
        surface = new('GeometryNodeVolumeToMesh')
        surface.inputs['Threshold'].default_value = .1
        link(volume.outputs['Volume'], surface.inputs['Volume'])
        geometry = surface.outputs['Mesh']
    else:
        primitive = new('GeometryNodeMeshIcoSphere')
        primitive.inputs['Radius'].default_value = radius
        primitive.inputs['Subdivisions'].default_value = 2
        instances = new('GeometryNodeInstanceOnPoints')
        link(points.outputs['Points'], instances.inputs['Points'])
        link(primitive.outputs['Mesh'], instances.inputs['Instance'])
        realize = new('GeometryNodeRealizeInstances')
        link(instances.outputs['Instances'], realize.inputs['Geometry'])
        geometry = realize.outputs['Geometry']
    # Evaluate on the reconstructed geometry, after the bake's point samples
    # and particle selection are read. The output has no authored sharp faces.
    shade = new('GeometryNodeSetShadeSmooth')
    shade.domain = 'FACE'
    shade.inputs['Shade Smooth'].default_value = smooth
    link(geometry, shade.inputs['Geometry'])
    tint = new('GeometryNodeSetMaterial')
    tint.inputs['Material'].default_value = material
    link(shade.outputs['Geometry'], tint.inputs['Geometry'])
    link(tint.outputs['Geometry'], sink.inputs['Geometry'])
    mesh.update()
    return ParticleSurface(mesh, obj, active, capacity)


def cached_particle_activity(bpy, target):
    """Read the per-frame active flag by index from a companion baked mesh."""
    mesh = bpy.data.meshes.new('UniEnv Particle Selection')
    mesh.vertices.add(len(target.data.vertices))
    mask = bpy.data.objects.new(target.name + '/activity', mesh)
    mask['unienv_path'] = target['unienv_path'] + '/activity'
    mask['unienv_env'] = target['unienv_env']
    target.users_collection[0].objects.link(mask)
    mask.parent = target.parent
    # A loose vertex mesh is not drawn by either supported render engine.
    mask.display_type = 'WIRE'
    modifier = next(mod for mod in target.modifiers if mod.type == 'NODES')
    group = modifier.node_group = modifier.node_group.copy()
    new, link = group.nodes.new, group.links.new
    info = new('GeometryNodeObjectInfo')
    info.inputs['Object'].default_value = mask
    sample = new('GeometryNodeSampleIndex')
    sample.data_type = 'FLOAT_VECTOR'
    link(info.outputs['Geometry'], sample.inputs['Geometry'])
    link(new('GeometryNodeInputIndex').outputs['Index'], sample.inputs['Index'])
    link(new('GeometryNodeInputPosition').outputs['Position'], sample.inputs['Value'])
    xyz = new('ShaderNodeSeparateXYZ')
    link(sample.outputs['Value'], xyz.inputs[0])
    greater = new('ShaderNodeMath')
    greater.operation = 'GREATER_THAN'
    greater.inputs[1].default_value = .5
    link(xyz.outputs['X'], greater.inputs[0])
    points = next(n for n in group.nodes if n.bl_idname == 'GeometryNodeMeshToPoints')
    link(greater.outputs[0], points.inputs['Selection'])
    return mask
