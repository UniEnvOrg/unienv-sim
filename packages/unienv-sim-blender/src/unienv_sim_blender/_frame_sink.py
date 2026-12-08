"""Apply renderer placement to Blender RNA, or direct it to another frame sink."""

import numpy as np


class RenderSink:
    def visibility(self, obj, active):
        if obj.hide_render == active:
            obj.hide_render = not active

    def transform(self, obj, matrix):
        obj.matrix_world = matrix

    def surface(self, obj, vertices):
        mesh = obj.data
        mesh.vertices.foreach_set('co', np.ascontiguousarray(vertices, dtype=np.float32).ravel())
        mesh.update()

    def particles(self, surface, positions, active):
        surface.place(positions, active)

    def light(self, obj, light, exposure):
        from .lighting import set_light

        set_light(obj.data, light, exposure, validate=False)


LIVE = RenderSink()
