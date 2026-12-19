"""Metric, explicitly tiled inline visual meshes. Coordinates are table-local."""

from math import ceil, cos, floor, hypot, pi, sin

import numpy as np

from unienv_sim import Pose
from unienv_sim.assets.ir import TriangleMesh, VisualGeom


def _clip(poly, axis, boundary, sign):
    """Intersect a convex polygon (UV, XYZ, normal) with one UV half space."""
    result = []
    last = poly[-1]
    for point in poly:
        a, b = last[axis] - boundary, point[axis] - boundary
        if a * b < 0:
            result.append(last + (point - last) * (a / (a - b)))
        if sign * b >= 0:
            result.append(point)
        last = point
    return result


class Mesh:
    """Batch parts by finish. Split at repeat seams for non-wrapping readers."""

    def __init__(self, name, material, tile, offset, vertical=False):
        self.name = name
        self.material = material
        self.tile = tile
        self.offset = np.mod(offset, 1.)
        self.vertical = vertical
        self.points, self.faces, self.normals, self.uv = [], [], [], []

    def visual(self):
        shape = TriangleMesh(tuple(self.points), tuple(self.faces), normals=tuple(self.normals), texcoords=tuple(self.uv))
        return VisualGeom(self.name, shape, Pose(), self.material)

    def patch(self, points, uv, normals):
        coords = np.asarray(uv) / self.tile
        if self.vertical:
            coords = coords[:, ::-1] * (-1, 1)
        coords += self.offset
        if np.prod(1 + np.ptp(coords, axis=0)) > 20_000:
            raise ValueError('Texture tile too small for the 20k triangle budget')
        # Avoid micro-slivers when opposite sides meet at exactly a repeat.
        coords = np.round(coords, 10)
        tiles = [np.column_stack((coords, points, np.broadcast_to(normals, (len(points), 3))))]
        for axis in (0, 1):
            for cut in range(floor(coords[:, axis].min()) + 1, ceil(coords[:, axis].max())):
                split = []
                for poly in tiles:
                    if min(p[axis] for p in poly) < cut < max(p[axis] for p in poly):
                        split.extend(_clip(poly, axis, cut, sign) for sign in (-1, 1))
                    else:
                        split.append(poly)
                tiles = split
        for poly in tiles:
            a = np.asarray(poly)
            base = len(self.points)
            self.points.extend(map(tuple, a[:, 2:5].tolist()))
            tex = list(map(tuple, np.clip(a[:, :2] - np.floor(a[:, :2].mean(0)), 0, 1).tolist()))
            ns = list(map(tuple, (a[:, 5:] / np.linalg.norm(a[:, 5:], axis=1, keepdims=True)).tolist()))
            for j in range(1, len(poly) - 1):
                self.faces.append((base, base + j, base + j + 1))
                self.uv.append((tex[0], tex[j], tex[j + 1]))
                self.normals.append((ns[0], ns[j], ns[j + 1]))

    def _panel(self, points, uv, normals, across, strips, end=False):
        """Cut a panel (even a bevel) along the same glue joints on every face."""
        if not strips:
            self.patch(points, uv, normals)
            return
        panel = np.column_stack((across, points, uv, np.broadcast_to(normals, (len(points), 3))))
        left, right = min(across), max(across)
        for lo, hi, surface, cut, phase in strips:
            if lo >= right or hi <= left:
                continue
            part = np.array(_clip(_clip(panel, 0, lo, 1), 0, hi, -1))
            # Vary phase across the grain. Along it, tile seams coincide on
            # neighbouring strips, avoiding T-junctions on the working face.
            mesh = cut if end else surface
            offset = mesh.tile * phase * np.array((1, 0) if end else (0, 1))
            mesh.patch(part[:, 1:4], part[:, 4:6] + offset, part[:, 6:])

    def block(self, center, size, radius=.0015, *, rot=None, edge=None, rounded=False,
              end_grain=None, strips=(), corner_radius=None, axis=None):
        """Eased prism with concentric sections. Longest axis follows grain."""
        # By default work with the thinnest dimension vertical.
        axis = int(np.argmin(size)) if axis is None else axis
        order = [(axis + i) % 3 for i in (1, 2, 0)]
        basis = (np.eye(3) if rot is None else rot)[:, order].T
        a, b, h = np.asarray(size)[order] / 2
        r = min(radius, .92 * h)
        side = edge or self
        along, across = (basis[0], basis[1]) if a >= b else (basis[1], -basis[0])
        corner = min(corner_radius or (4 if rounded else 1.5) * r, .95 * min(a, b))
        count = 5 if rounded else 1
        outline = []
        for i, (x, y) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
            for j in range((count + 1) if r else 1):
                theta = (i + j / count) * pi / 2
                outline.append(((a - corner) * x, (b - corner) * y, cos(theta), sin(theta)))
        ox, oy, nx, ny = np.asarray(outline).T
        # The end faces are convex. Preserve the same projection on each fan triangle.
        for sign in (-1, 1):
            x, y = ox + (corner - r) * nx, oy + (corner - r) * ny
            uv = np.column_stack((x, sign * y)) if a >= b else np.column_stack((y, -sign * x))
            points = np.column_stack((x, y, np.full_like(x, sign * h))) @ basis + center
            self._panel(points[::sign], uv[::sign], sign * basis[2], sign * uv[::sign, 1], strips)
        steps = 4 if rounded else 1
        angles = [i * pi / (2 * steps) for i in range(steps + 1)] if r else [0]
        previous = None
        for sign in (-1, 1):
            for angle in angles[::sign]:
                x = ox + (corner - r + r * cos(angle)) * nx
                y = oy + (corner - r + r * cos(angle)) * ny
                z = sign * (h - r + r * sin(angle))
                pts = np.column_stack((x, y, np.full_like(x, z))) @ basis + center
                normals = np.column_stack((nx * cos(angle), ny * cos(angle), np.full_like(x, sign * sin(angle)))) @ basis
                if previous is not None:
                    lower, ln, bottom, radial = previous
                    # Accumulate actual arc length, not projected height, over
                    # the round-over. The physical repeat stays constant.
                    rise = hypot(z - bottom, r * cos(angle) - radial)
                    v1 = v0 + rise
                    for j in range(len(pts)):
                        i = j - 1
                        tangent = pts[j] - pts[i]
                        quad = np.array((lower[i], lower[j], pts[j], pts[i]))
                        if rounded:
                            ns = (ln[i], ln[j], normals[j], normals[i])
                        else:
                            ns = np.cross(quad[1] - quad[0], quad[3] - quad[0])
                        cut = abs(tangent @ across) > abs(tangent @ along)
                        direction = across if cut else along
                        handed = 1 if tangent @ direction > 0 else -1
                        us = (quad - center) @ direction
                        uv = np.column_stack((us, np.array((v0, v0, v1, v1)) * handed))
                        surface = end_grain if cut and end_grain is not None else side
                        surface._panel(quad, uv, ns, (quad - center) @ across, strips, cut)
                    v0 = v1
                else:
                    v0 = 0.
                previous = pts, normals, z, r * cos(angle)

    def turned(self, center, profile, *, rot=None, segments=20, caps=True):
        """Revolve a sequence of (axial distance, radius), including shoulders."""
        basis = np.eye(3) if rot is None else rot.T
        angles = np.arange(segments) * (2 * pi / segments)
        radial = np.column_stack((np.cos(angles), np.sin(angles), np.zeros(segments))) @ basis
        for index, (z, radius) in enumerate(profile):
            ring = radial * radius + center + basis[2] * z
            if caps and index in (0, len(profile) - 1):
                sign = 1 if index else -1
                uv = np.column_stack((np.cos(angles), sign * np.sin(angles))) * radius
                self.patch(ring[::sign], uv[::sign], basis[2] * sign)
            if index:
                dz, dr = z - prev_z, radius - prev_r
                ns = (radial * dz - basis[2] * dr) / hypot(dz, dr)
                for i in range(segments):
                    j = (i + 1) % segments
                    arc = pi * (radius + prev_r) / segments
                    u, v = arc * i, arc * (i + 1)
                    self.patch((previous[i], previous[j], ring[j], ring[i]),
                               ((prev_z, -u), (prev_z, -v), (z, -v), (z, -u)), (ns[i], ns[j], ns[j], ns[i]))
            previous, prev_z, prev_r = ring, z, radius
