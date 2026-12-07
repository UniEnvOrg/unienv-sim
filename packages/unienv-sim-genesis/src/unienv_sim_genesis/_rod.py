"""Sweep an open centreline into a solid FEM beam, without custom entities."""
import math

import genesis as gs
import numpy as np
import torch
import trimesh
from scipy.spatial import cKDTree

from ._upstream import fem_beam_mesh


def _signed_volume(tets):
    a, b, c = (tets[..., i, :] - tets[..., 0, :] for i in (1, 2, 3))
    return (torch.cross(a, b, dim=-1) * c).sum(-1)


def _sections(rest, radius):
    adj = [[] for _ in rest.vertices]
    for a, b in rest.elements:
        adj[a].append(b)
        adj[b].append(a)
    ends = [i for i, links in enumerate(adj) if len(links) == 1]
    if len(ends) != 2 or any(len(links) > 2 for links in adj):
        raise ValueError("Genesis FEM rod sweep needs one open, unbranched centreline")
    order = [ends[0]]
    while len(order) < len(adj):
        following = [i for i in adj[order[-1]] if len(order) < 2 or i != order[-2]]
        if not following:
            raise ValueError("Genesis FEM rod sweep needs a connected centreline")
        order.append(following[0])
    p = rest.vertices[order]
    edge = np.diff(p, axis=0)
    edge /= np.linalg.norm(edge, axis=1, keepdims=True)
    t = np.vstack((edge[:1], edge[:-1] + edge[1:], edge[-1:]))
    length = np.linalg.norm(t, axis=1)
    if np.any(length < 1e-5):
        raise ValueError("Genesis FEM rod sweep cannot turn back through its own cross-section")
    t /= length[:, None]
    n = np.eye(3)[np.argmin(np.abs(t[0]))]
    rings = []
    half = radius * math.sqrt(math.pi) / 2  # preserve circular cross-sectional area
    for point, tangent in zip(p, t):
        n = n - (n @ tangent) * tangent
        if np.linalg.norm(n) < 1e-5:
            n = np.eye(3)[np.argmin(np.abs(tangent))]
            n = n - (n @ tangent) * tangent
        n /= np.linalg.norm(n)
        b = np.cross(tangent, n)
        rings.append(point + half * np.array([-n-b, n-b, n+b, -n+b]))
    return np.asarray(order), np.asarray(rings)


class Beam:
    def __init__(self, spec, rest, folder, material, surface, scene, posed_points):
        order, rings = _sections(rest, spec.material.radius or .005)
        count = len(rings)
        faces = [(0, 2, 1), (0, 3, 2)]
        for base in range(0, 4 * (count - 1), 4):
            for i in range(4):
                a, b = base + i, base + (i + 1) % 4
                faces.extend(((a, b, b+4), (a, b+4, a+4)))
        end = 4 * (count - 1)
        faces.extend(((end, end+1, end+2), (end, end+2, end+3)))
        corners = rings.reshape(-1, 3)
        path = folder / f"rod-{len(list(folder.glob('rod-*.obj')))}.obj"
        trimesh.Trimesh(corners, faces, process=False).export(path, digits=14)
        self.native = scene.add_entity(gs.morphs.Mesh(file=str(path), convexify=False, decimate=False,
                                                        quality=False, collision=False), material, surface, name=spec.name)
        vertices, tets = fem_beam_mesh(self.native)
        self.tets = torch.as_tensor(tets, device=gs.device, dtype=torch.long)
        self.order = torch.as_tensor(order, device=gs.device)
        self.rest_sign = _signed_volume(torch.as_tensor(vertices, dtype=gs.tc_float, device=gs.device)[self.tets]).sign()
        dist, ids = cKDTree(vertices).query(corners)
        if np.max(dist) > 1e-6 or len(set(ids)) != len(corners):
            raise RuntimeError("Genesis FEM tetrahedralization did not preserve the rod sweep sections")
        rings_ids = ids.reshape(count, 4)[np.argsort(order)]
        self.ids = torch.as_tensor(rings_ids, device=gs.device)
        self.rest_vertices = vertices
        self.posed_points = posed_points
        # Piecewise linear displacement field. Cross-section corners are
        # explicitly tied to their own station (even on curved centrelines).
        start = rest.vertices[order[:-1]]
        edge = np.diff(rest.vertices[order], axis=0)
        # Chunk the nearest-segment search: the temporary does not grow as
        # the product of the number of vertices and centreline segments.
        block = max(1, 65536 // len(edge))
        seg = np.empty(len(vertices), dtype=np.intp)
        alpha = np.empty(len(vertices))
        denom = (edge * edge).sum(-1)
        for start_idx in range(0, len(vertices), block):
            rows = slice(start_idx, start_idx + block)
            delta = vertices[rows, None] - start
            u = np.clip((delta * edge).sum(-1) / denom, 0, 1)
            nearest = np.argmin(((delta - u[..., None] * edge)**2).sum(-1), axis=1)
            seg[rows] = nearest
            alpha[rows] = u[np.arange(len(nearest)), nearest]
        left = order[seg]
        right = order[seg + 1]
        left[rings_ids] = right[rings_ids] = np.arange(count)[:, None]
        self.left = torch.as_tensor(left, device=gs.device)
        self.right = torch.as_tensor(right, device=gs.device)
        self.alpha = torch.as_tensor(alpha[:, None], dtype=gs.tc_float, device=gs.device)

    def centreline(self, values):
        # Equal barycentric weights on the four coplanar section corners.
        return values[:, self.ids].mean(dim=-2)

    def lift_velocity(self, old, new):
        displacement = new - self.centreline(old)
        return old + torch.lerp(displacement[:, self.left], displacement[:, self.right], self.alpha)

    def lift(self, old, new):
        center = self.centreline(old)
        tangent_old = self._tangents(center)
        tangent_new = self._tangents(new)
        axis = torch.cross(tangent_old, tangent_new, dim=-1)
        cosine = (tangent_old * tangent_new).sum(-1, keepdim=True)
        if torch.any(cosine < -1 + 1e-5):
            self._refuse("cannot infer roll for a section reversed by 180 degrees")

        def at_station(ids):
            v = old - center[:, ids]
            a = axis[:, ids]
            cross = torch.cross(a, v, dim=-1)
            return new[:, ids] + v + cross + torch.cross(a, cross, dim=-1) / (1. + cosine[:, ids])

        lifted = torch.lerp(at_station(self.left), at_station(self.right), self.alpha)
        if torch.any(_signed_volume(lifted[:, self.tets]) * self.rest_sign <= 0):
            self._refuse("requested centreline would invert a beam tetrahedron")
        return lifted

    def _tangents(self, center):
        edge = torch.diff(center[:, self.order], dim=1)
        length = edge.norm(dim=-1, keepdim=True)
        if torch.any(length <= 1e-7):
            self._refuse("requested centreline has coincident stations")
        edge = edge / length
        t = torch.cat((edge[:, :1], edge[:, :-1] + edge[:, 1:], edge[:, -1:]), dim=1)
        norm = t.norm(dim=-1, keepdim=True)
        if torch.any(norm <= 1e-5):
            self._refuse("requested centreline doubles back at a station")
        return (t / norm)[:, self.order.argsort()]

    def _refuse(self, detail):
        from unienv_sim.errors import unsupported
        from unienv_sim.world.build_report import DEFORMABLE_RULES

        raise unsupported(DEFORMABLE_RULES, "deformable.unsupported", f"deformable/{self.native.name}",
                          f"Genesis rod {self.native.name!r}: {detail}", consumer="genesis:physics", role="physics")

    def record(self):
        return {"method": "section_barycentric", "native_vertex_ids": self.ids.cpu().tolist(),
                "weights": [.25] * 4, "native_vertices": self.native.n_vertices,
                "write": "interpolate section transforms with shortest-arc tangent alignment",
                "attachment": "clamp all four vertices of each attached cross-section"}

    def place(self, rows, poses):
        verts = self.posed_points(self.rest_vertices, poses)
        self.native.set_verts_pos(verts, envs_idx=rows)
