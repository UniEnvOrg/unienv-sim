#!/usr/bin/env python
"""Compare setup/data-block and depsgraph costs of two serial Blender batch layouts.

Run in the Blender host environment. This intentionally excludes rasterization,
which is a separate render per camera/row in either layout.
"""
from argparse import ArgumentParser
from statistics import median
from time import perf_counter


from _timing import emit_json_line

def main():
    p = ArgumentParser(description=__doc__)
    p.add_argument('--objects', type=int, default=32)
    p.add_argument('--repeats', type=int, default=6)
    args = p.parse_args()
    import bpy

    scene = bpy.context.scene
    layer = bpy.context.view_layer
    mesh = bpy.data.meshes.new('placement-mesh')
    mesh.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
    for rows in (1, 8, 64):
        for collections in (False, True):
            start = perf_counter()
            groups = []
            for row in range(rows if collections else 1):
                group = bpy.data.collections.new(f'placement-row-{row}')
                scene.collection.children.link(group)
                groups.append(group)
                for j in range(args.objects):
                    obj = bpy.data.objects.new(f'placement-object-{j}', mesh)
                    group.objects.link(obj)
                    obj.location = row / rows, j*2, 0.
                group.hide_render = group.hide_viewport = row != 0
            layer.update()
            build_ms = (perf_counter() - start)*1000
            samples = []
            previous = 0
            for _ in range(args.repeats):
                for row in range(rows):
                    start = perf_counter()
                    if collections and previous != row:
                        groups[previous].hide_render = groups[previous].hide_viewport = True
                        groups[row].hide_render = groups[row].hide_viewport = False
                    elif not collections:
                        for obj in groups[0].objects:
                            obj.location.x = row / rows
                    layer.update()
                    samples.append((perf_counter() - start)*1000)
                    previous = row
            emit_json_line(dict(rows=rows, mode='collections' if collections else 'repose',
                                  object_blocks=len(groups)*args.objects, build_ms=round(build_ms, 3),
                                  placement_update_ms=round(median(samples[rows:]), 4)))
            bpy.data.batch_remove(ids=[item for group in groups for item in (*group.objects, group)])


if __name__ == '__main__':
    main()
