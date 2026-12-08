"""Blender keyframes and point caches written by the normal renderer placement."""

from hashlib import sha256
from urllib.parse import quote

from unienv_sim.world.graphics import GraphicsUnavailable

import numpy as np

from ._frame_sink import LIVE
from ._point_cache import PointCache
from .lighting import BakedWorldLighting, environment_sun_threshold, set_environment_shadows


class PlacedRow:
    """One linked copy of the renderer's bindings, parented at a display offset."""

    def __init__(self, renderer, env, offset, parent):
        self.renderer = renderer
        self.id = env
        self.offset = offset
        bpy, scene = renderer._bpy, renderer.native
        prefix = f'env_{env:03d}'
        self.collection = bpy.data.collections.new(prefix)
        self.collection['unienv_env'] = env
        parent.children.link(self.collection)
        self.root = bpy.data.objects.new(prefix, None)
        self.collection.objects.link(self.root)
        self.root.location = offset
        self.root['unienv_env'] = env
        self.objects = {}
        self.groups = {}
        self.lights = {}
        self.cameras = {}
        self.scene = scene

    def link(self, obj, path, *, unique_data=False):
        found = self.objects.get(obj)
        if found is not None:
            return found
        bpy = self.renderer._bpy
        groups, name = path[:-1], path[-1]
        parent = self.collection
        for i, part in enumerate(groups):
            key = groups[:i+1]
            if key not in self.groups:
                collection = self.groups[key] = bpy.data.collections.new(part)
                parent.children.link(collection)
            parent = self.groups[key]
        new = obj.copy()
        if unique_data:
            new.data = obj.data.copy()
        new.name = '/'.join((f'env_{self.id:03d}', *path))
        new['unienv_path'] = '/'.join(quote(part, safe='') for part in path)
        new['unienv_env'] = self.id
        new.parent = self.root
        new.matrix_parent_inverse.identity()
        new.rotation_mode = 'QUATERNION'
        parent.objects.link(new)
        self.objects[obj] = new
        return new

    def bindings(self):
        renderer = self.renderer
        for key, asset in renderer._assets.items():
            for ir_link, entries in zip(renderer._ir[key].links, asset.links):
                for i, (obj, _) in enumerate(entries):
                    self.link(obj, (*key.split('/'), ir_link.name, f'visual_{i:03d}'))
        for name, part in renderer._deformables.items():
            self.link(part.object, (name, 'surface'), unique_data=True)
        for name, part in renderer._particles.items():
            self.link(part.object, (name, 'particles'), unique_data=True)
        for name, entries in renderer._splats.items():
            for i, (obj, _) in enumerate(entries):
                self.link(obj, (name, 'splats', f'cloud_{i:03d}'))


class BakeSink:
    def __init__(self, directory, frames):
        self.directory = directory
        self.frames = frames
        self.frame = 1
        self.caches = {}
        self.row = None
        self._previous_rotations = {}
        self._particle_masks = {}
        self._world_lighting = None
        self._lit_rows = set()
        self._previous_world = None

    def bind_light(self, obj, name):
        self._lit_rows.add(self.row.id)
        if len(self._lit_rows) > 63:
            raise GraphicsUnavailable('Blender 5.3 supports at most 63 linked rows with direct lights; '
                                      'export smaller env subsets or use only a dome for larger grids')
        target = self.row.link(obj, ('lights', name), unique_data=True)
        target.light_linking.receiver_collection = self.row.collection
        target.light_linking.blocker_collection = self.row.collection

    def target(self, obj):
        return self.row.objects[obj]

    def visibility(self, obj, active):
        target = self.target(obj)
        hidden = not active
        if target.hide_render != hidden:
            target.hide_render = hidden
        if target.hide_viewport != hidden:
            target.hide_viewport = hidden
        for key in ('hide_render', 'hide_viewport'):
            target.keyframe_insert(key, frame=self.frame)

    def transform(self, obj, matrix):
        target = self.target(obj)
        loc, quat, scale = matrix.decompose()
        old = self._previous_rotations.get(target)
        if old is not None and old.dot(quat) < 0.:
            quat.negate()
        self._previous_rotations[target] = quat.copy()
        target.location, target.rotation_quaternion, target.scale = loc, quat, scale
        for key in ('location', 'rotation_quaternion', 'scale'):
            target.keyframe_insert(key, frame=self.frame)

    def _positions(self, target, vertices):
        if target not in self.caches:
            filename = sha256(target.name.encode()).hexdigest()[:24] + '.pc2'
            self.caches[target] = PointCache(self.directory / filename, len(vertices), self.frames)
        self.caches[target].append(vertices)

    def surface(self, obj, vertices):
        self._positions(self.target(obj), vertices)

    def particles(self, surface, positions, active):
        # PC2 stores only XYZ. A second points-only PC2 stores the selection
        # bit in its X coordinate for each stable particle index.
        from .particles import cached_particle_activity

        target = self.target(surface.object)
        if target not in self._particle_masks:
            self._particle_masks[target] = cached_particle_activity(self.row.renderer._bpy, target)
        self.visibility(surface.object, bool(np.any(active)))
        self.surface(surface.object, np.where(np.asarray(active)[:, None], positions, 0.))
        encoded = np.zeros((len(active), 3), dtype=np.float32)
        encoded[:, 0] = active
        self._positions(self._particle_masks[target], encoded)

    def light(self, obj, light, exposure):
        target = self.target(obj)
        LIVE.light(target, light, exposure)
        for key in ('energy', 'color', 'angle', 'size', 'size_y', 'spot_size', 'spot_blend', 'shadow_soft_size',
                    'use_shadow', 'use_shadow_jitter'):
            if hasattr(target.data, key):
                target.data.keyframe_insert(key, frame=self.frame)

    def world_lighting(self, renderer, rig, variant):
        if self._world_lighting is None:
            self._world_lighting = BakedWorldLighting(renderer.native, rig, renderer._environment)
        self._world_lighting.keyframe(rig, self.frame)
        authored = renderer.lighting(variant).selection.value.dome
        dome = rig.dome
        key = dome, rig.exposure_ev100
        if key == self._previous_world:
            return
        if (variant == 'eevee' and dome is not None and dome.texture is not None
                and authored is not None and authored.cast_shadows is True):
            threshold = environment_sun_threshold(dome.texture, dome.layout)
        else:
            threshold = None
        options = renderer.render_plan.requested_options.get(variant, {}).get('eevee', {})
        set_environment_shadows(renderer.native, variant, dome, authored, options, threshold=threshold,
                                exposure=rig.exposure_ev100)
        self._previous_world = key

    def close(self):
        for cache in self.caches.values():
            cache.close()

    def finish(self, bpy, directory, relative):
        for obj, cache in self.caches.items():
            name = cache.path.stem
            cache.finish(bpy, obj, None if directory is None else directory / name, f'{relative}/{name}')


class OverviewSink:
    """Draw a linked row with the usual placement math but no animation data."""

    def __init__(self, row):
        self.row = row

    def transform(self, obj, matrix):
        self.row.objects[obj].matrix_basis = matrix

    def visibility(self, obj, active):
        LIVE.visibility(self.row.objects[obj], active)

    def surface(self, obj, vertices):
        LIVE.surface(self.row.objects[obj], vertices)

    def particles(self, surface, positions, active):
        from .particles import ParticleSurface

        obj = self.row.objects[surface.object]
        LIVE.particles(ParticleSurface(obj.data, obj, obj.data.attributes[surface.active.name], surface.capacity),
                       positions, active)
