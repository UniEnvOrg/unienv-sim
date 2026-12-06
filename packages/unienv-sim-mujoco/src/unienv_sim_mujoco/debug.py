"""Masked debug records for the native camera pass."""

import numpy as np

from unienv_sim.viz.api import Viz


class DebugViz(Viz):
    def __init__(self, world):
        self.world = world
        self.records = []

    @property
    def enabled(self):
        pipeline = self.world.render_pipeline
        return pipeline is not None and any(
            pipeline.renderers.get(routes.get("rgb_debug", (None,))[0]) is self.world
            for routes in pipeline._routes.values()
        )

    def _add(self, kind, params, mask, persistent, name):
        if self.enabled:
            self.records.append((dict(kind=kind, **params), set(self.world._ids(mask)), persistent, name))

    def arrow(self, start, end, *, color=(1, 0, 0, 1), width=.005, mask=None, persistent=False, name=None):
        self._add("arrow", dict(start=start, end=end, color=color, width=width), mask, persistent, name)

    def frame(self, pose, *, scale=.1, mask=None, persistent=False, name=None):
        self._add("frame", dict(pose=pose, scale=scale), mask, persistent, name)

    def points(self, positions, *, color=(0, 1, 0, 1), size=.005, mask=None, persistent=False, name=None):
        self._add("points", dict(positions=positions, color=color, size=size), mask, persistent, name)

    def lines(self, segments, *, color=(1, 1, 0, 1), width=.003, mask=None, persistent=False, name=None):
        self._add("lines", dict(segments=segments, color=color, width=width), mask, persistent, name)

    def sphere(self, center, radius, *, color=(0, 0, 1, .5), mask=None, persistent=False, name=None):
        self._add("sphere", dict(center=center, radius=radius, color=color), mask, persistent, name)

    def mesh(self, vertices, faces, *, color=(.7, .7, .7, 1), mask=None, persistent=False, name=None):
        if self.enabled:
            triangles = np.asarray(faces, np.intp)
            edges = np.concatenate((triangles[:, [0, 1]], triangles[:, [1, 2]], triangles[:, [2, 0]]))
            segments = np.asarray(vertices)[np.unique(np.sort(edges, axis=1), axis=0)]
            self.lines(segments, color=color, mask=mask, persistent=persistent, name=name)

    def text(self, position, text, *, color=(1, 1, 1, 1), mask=None, persistent=False, name=None):
        self._add("text", dict(position=position, text=text, color=color), mask, persistent, name)

    def clear(self, name=None):
        if name is None:
            self.records.clear()
        else:
            self.records = [record for record in self.records if record[3] != name]

    def for_row(self, row):
        return (record for record, rows, _, _ in self.records if row in rows)

    def consume(self, rows):
        if rows:
            for _, selected, persistent, _ in self.records:
                if not persistent:
                    selected.difference_update(rows)
            self.records = [record for record in self.records if record[1]]
