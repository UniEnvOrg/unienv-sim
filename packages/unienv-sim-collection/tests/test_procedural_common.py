"""Frame, units and reproducibility contracts shared by the object generators."""
from itertools import product

import numpy as np
import pytest

from unienv_sim.assets import TriangleMesh
from unienv_sim_collection.objects.procedural import CATEGORIES, Recipe, generate, recipe_rng
from unienv_sim_collection.objects.procedural._common import (
    box_inertial, composite_inertial, convex_hull, mesh_inertial,
)


def test_streams():
    assert CATEGORIES == ("sponge", "cup", "bowl")
    for index in (0, 4, 23):
        for stream, category in enumerate(CATEGORIES):
            rng = recipe_rng(8642, category, index)
            np.testing.assert_array_equal(rng.bytes(32), np.random.default_rng([8642, stream, index]).bytes(32))
    with pytest.raises(ValueError, match="category"):
        generate("mug", 1, 0)
    with pytest.raises(ValueError, match="generator_version"):
        Recipe.from_dict({"category": "cup", "generator_version": "future"})
    for bad in (-1, 1.5, True):
        with pytest.raises(ValueError, match="index"):
            recipe_rng(4, "cup", bad)
        with pytest.raises(ValueError, match="count"):
            generate("sponge", bad, 7)


def test_signed_tetrahedron_inertia():
    # Unit simplex with density 6: covariance has diagonal 3/80 and off-diagonal -1/80.
    tetra = TriangleMesh(((0., 0., 0.), (1., 0., 0.), (0., 1., 0.), (0., 0., 1.)),
                         ((0, 2, 1), (0, 1, 3), (0, 3, 2), (1, 2, 3)))
    props = mesh_inertial(tetra, 6.)
    assert props.mass == pytest.approx(1.)
    assert props.com == pytest.approx((.25,) * 3)
    assert props.inertia == pytest.approx((6/80,) * 3 + (1/80,) * 3)
    with pytest.raises(ValueError, match="winding"):
        mesh_inertial(TriangleMesh(tetra.vertices, tuple(f[::-1] for f in tetra.faces)), 6.)


def test_composite_box():
    halves = [box_inertial((1., 3., 4.), 5., (x, 6., -1.)) for x in (2.5, 3.5)]
    combined = composite_inertial(halves)
    assert combined.mass == 120.
    assert combined.com == pytest.approx((3., 6., -1.))
    assert combined.inertia == pytest.approx((250., 200., 130., 0., 0., 0.))


def test_hull_reorders_and_omits_interior_points():
    pytest.importorskip("scipy")
    points = list(product((2., 4.), (4.5, 7.5), (-3., 1.)))
    hull = convex_hull(points)
    assert hull == convex_hull([(3., 6., -1.), *points, *points[::-1]])
    assert len(hull.vertices) == 8 and len(hull.faces) == 12
    props = mesh_inertial(hull, 5.)
    assert props.mass == pytest.approx(120.)
    assert props.com == pytest.approx((3., 6., -1.))
    assert props.inertia == pytest.approx((250., 200., 130., 0., 0., 0.))
    with pytest.raises(ValueError, match="non-degenerate"):
        convex_hull(points[:4])


@pytest.mark.parametrize("cylinder", [False, True])
def test_canonical_planar_fans(cylinder):
    pytest.importorskip("scipy")
    if cylinder:
        points = [(r*np.cos(a), r*np.sin(a), z) for r, a, z in
                  product((.043, .046), (0., .1, .2), (0., .027))]
    else:
        points = list(product((-.02, .02), (-.04, .04), (0., .05)))
    hull = convex_hull(points)
    for repeat in range(12):
        assert convex_hull(np.random.default_rng(repeat).permutation(points)) == hull
    # Both caps must be fans rooted at their lowest vertex, not arbitrary
    # triangulations that happen to be stable in this version of Qhull.
    verts = np.asarray(hull.vertices)
    edges = []
    for face in hull.faces:
        if np.ptp(verts[list(face), 2]) == 0:
            assert face[0] == np.flatnonzero(verts[:, 2] == verts[face[0], 2])[0]
        edges.extend(zip(face, face[1:] + face[:1]))
    assert sorted(edges) == sorted((b, a) for a, b in edges)
    assert mesh_inertial(hull, 1.).mass > 0


def test_cup_wall_patch_has_no_interior_fan_vertices():
    pytest.importorskip("scipy")
    # Cup 6, seed 713, wall patch 1. The sector ends include interior
    # points that independently rounding Cartesian coordinates made extreme.
    profile = [(.04608701396069283, .03114310561286992), (.0478051798824838, .04152414081715989),
               (.04845592951004596, .046714658419304875), (.048967790248719216, .05190517602144986),
               (.04957484505939908, .06228621122573984), (.04217037811368037, .03189615041895237),
               (.043854654315225276, .04207228366396853), (.04449233669865335, .04715855577630034),
               (.0449938275153877, .052243898669294735), (.045588477695166205, .0624126551874374),
               (.04901394183254777, .06373700335147615), (.04758166137728265, .06434361930861562),
               (.04619409123239511, .06378171366185374)]
    points = [(r*np.cos(a), r*np.sin(a), z) for r, z in profile for a in (-np.pi/16, 0., np.pi/16)]
    hull = convex_hull(points)
    edges = [(a, b) for face in hull.faces for a, b in zip(face, face[1:] + face[:1])]
    assert len(edges) == len(set(edges))
    assert set(edges) == {(b, a) for a, b in edges}
    for a, b, c in np.asarray(hull.vertices)[np.asarray(hull.faces)]:
        assert np.max((points - a) @ np.cross(b - a, c - a)) < 1e-15


def test_quantization_after_meshing():
    from unienv_sim import Pose
    from unienv_sim.assets import AssetIR, Frame, Link, VisualGeom
    from unienv_sim_collection.objects.procedural._common import quantize_ir

    def ir(epsilon):
        mesh = TriangleMesh(((epsilon, 0., 0.), (1., 0., 0.), (0., 1., 0.)), ((0, 1, 2),),
                            normals=(((epsilon, 0., 1.),) * 3,), texcoords=(((epsilon, .9),) * 3,))
        body = box_inertial((1., 2., 3.), 1. + epsilon, (epsilon / 1000, 0., 0.))
        link = Link('base', body, (VisualGeom('test', mesh),))
        frame = Frame('top', 'base', Pose((epsilon, 0., 1.), (1., 0., epsilon, 0.)))
        return quantize_ir(AssetIR('test', 'base', (link,), frames=(frame,)))

    assert ir(1e-15).content_hash() == ir(-1e-15).content_hash()


def test_symmetric_inertia_residues_scale_with_the_solid():
    from unienv_sim_collection.objects.procedural import ProceduralInfo
    from unienv_sim_collection.objects.procedural._common import quantize_info

    info = ProceduralInfo('cup', 'cup', .125, (3e-15, 0., .045), (4e-5, 4e-5, 2e-5, -3e-15, 2e-12, 0.),
                          ((-.04, -.04, 0.), (.04, .04, .09)), 17)
    result = quantize_info(info)
    assert result.com == (0., 0., .045)
    assert result.inertia[3:] == (0., 2e-12, 0.)
