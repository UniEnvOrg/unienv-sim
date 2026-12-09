"""The Kit SDF witness keeps complete sampling with bounded native calls."""
import sys
from types import ModuleType, SimpleNamespace

import numpy as np
import pytest


def test_large_hull_sdf_queries_are_batched(monkeypatch):
    torch = pytest.importorskip('torch')
    from scipy.spatial import ConvexHull
    from scipy.stats import qmc
    from unienv_sim.assets._kit_sdf import triangle_hash
    from unienv_sim_isaaclab import _sdf

    # A sphere sampled on a Fibonacci spiral: every point is a hull vertex.
    i = np.arange(4201)
    z = 1 - (2*i + 1) / len(i)
    phi = np.pi * (3 - np.sqrt(5)) * i
    r = np.sqrt(1 - z**2)
    points = np.column_stack((r*np.cos(phi), r*np.sin(phi), z))
    hull = ConvexHull(points)
    assert len(hull.vertices) == len(points) > 4096
    monkeypatch.setattr(_sdf, 'VOLUME_SAMPLES', 128)
    monkeypatch.setattr(_sdf, 'VOLUME_TRIALS', 1)

    class View:
        count = 1
        queries = 0
        output = torch.empty((1, 4096, 4))

        def get_sdf_and_gradients(self, data):
            assert data.shape == (1, 4096, 3)
            self.queries += 1
            # Reuse the output, as the native view does.
            self.output[..., 3] = torch.linalg.vector_norm(data, dim=-1) - 1
            return self.output

    class Sim:
        device = 'cpu'
        view = View()

        def create_sdf_shape_view(self, path, count):
            assert path == '/locked' and count == 4096 and self.view.queries == 0
            return self.view

    sim = Sim()
    # Exercise observe() too: this is where a valid large mesh used to fail
    # before the first native query. Stub USD/API readback, not the sampler.
    tensors = ModuleType('omni.physics.tensors')
    tensors.create_simulation_view = lambda backend: sim
    physics = ModuleType('omni.physics')
    physics.tensors = tensors
    omni = ModuleType('omni')
    omni.physics = physics
    for module in (omni, physics, tensors):
        monkeypatch.setitem(sys.modules, module.__name__, module)

    def attr(value):
        return SimpleNamespace(Get=lambda: value)

    pxr = ModuleType('pxr')
    pxr.UsdGeom = SimpleNamespace(Mesh=lambda prim: SimpleNamespace(
        GetPointsAttr=lambda: attr(points), GetFaceVertexCountsAttr=lambda: attr(np.full(len(hull.simplices), 3)),
        GetFaceVertexIndicesAttr=lambda: attr(hull.simplices.ravel())))
    pxr.UsdPhysics = SimpleNamespace(MeshCollisionAPI=lambda prim: SimpleNamespace(GetApproximationAttr=lambda: None))
    pxr.PhysxSchema = SimpleNamespace(PhysxSDFMeshCollisionAPI=lambda prim: SimpleNamespace(
        GetSdfResolutionAttr=lambda: attr(_sdf.RESOLUTION), GetSdfNarrowBandThicknessAttr=lambda: attr(_sdf.BAND)))
    monkeypatch.setitem(sys.modules, 'pxr', pxr)
    monkeypatch.setattr(_sdf, '_check_sdf_cook', lambda *_: None)
    stage = SimpleNamespace(GetPrimAtPath=lambda path: path)
    digest = triangle_hash(points, hull.simplices)
    row = _sdf.observe(stage, {'/locked': (None, digest, None)})['/locked']
    assert row['triangles_sha256'] == digest
    assert row['surface_samples'] == len(points) + 4*len(hull.simplices)
    assert row['distance_samples'] == 48
    total = row['surface_samples'] + 48 + 2*len(hull.simplices)
    assert sim.view.queries == (total + 4095) // 4096 + 1
    assert row['inside_median_m'] < 0 < row['outside_median_m']

    # Compare the tiled half-space tests and paired volume estimate to a
    # small, untiled reference, including the last partially filled query.
    lo, hi = points.min(axis=0) - .002, points.max(axis=0) + .002
    q = lo + qmc.Sobol(d=3, scramble=True, seed=0).random_base2(7) * (hi - lo)
    ideal = (q @ hull.equations[:, :3].T + hull.equations[:, 3] <= 0).all(axis=1)
    measured = np.linalg.norm(q.astype(np.float32), axis=1) <= 1
    volume_error = (measured.sum() - ideal.sum()) * np.prod(hi - lo) / (len(q) * hull.volume)
    assert row['paired_volume_error_fractions'] == pytest.approx([volume_error])
