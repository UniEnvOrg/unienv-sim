"""Intake exclusions are link-wide, but the witnesses must be individual solids."""
from dataclasses import replace

import pytest

from unienv_sim import Asset, Pose
from unienv_sim.assets.ir import AssetIR, Box, CollisionFilter, CollisionGeom, Joint, Link
from unienv_sim_assets.overlap import apply_home_overlap_filters, home_overlap_pairs


def box(name, offset=0., **kwargs):
    return CollisionGeom(name, Box((1., 1., 1.)), Pose((offset, 0., 0.)), **kwargs)


def siblings(distance=.5, *, pieces=None):
    return AssetIR('tool', 'base', (
        Link('base', collisions=(box('frame'),)),
        Link('right', collisions=(box('jaw'),)),
        Link('left', collisions=pieces or (box('block'),)),
    ), (
        Joint('pivot', 'continuous', 'base', 'right', Pose((distance, 0., 0.))),
        Joint('hinge', 'continuous', 'base', 'left'),
    ))


def test_siblings_and_idempotent_application():
    ir = siblings()
    edited, pairs = apply_home_overlap_filters(ir)
    assert pairs == [('left', 'right')]
    assert edited.collision_filter.exclude_pairs == tuple(pairs)
    assert not ir.collision_filter.exclude_pairs
    assert apply_home_overlap_filters(edited) == (edited, [])


def test_touch_and_radius_threshold():
    assert home_overlap_pairs(siblings(1.)) == []
    assert home_overlap_pairs(siblings(1. - 1e-7)) == []
    assert home_overlap_pairs(siblings(1. - 3e-7)) == [('left', 'right')]
    assert home_overlap_pairs(siblings(.5), min_radius=.25) == []
    with pytest.raises(ValueError, match='min_radius'):
        home_overlap_pairs(siblings(), min_radius=-1.)


def test_adjacent_pair_ignored_even_when_parent_child_collision_enabled():
    ir = replace(siblings(2.), collision_filter=CollisionFilter(parent_child_collisions=True))
    assert not home_overlap_pairs(ir)  # frame and block coincide


def test_decomposition_never_fills_the_gap_and_respects_piece_groups():
    ends = (box('negative', -2.), box('positive', 2.))
    assert not home_overlap_pairs(siblings(0., pieces=ends))
    ir = siblings(0., pieces=(*ends, box('middle', .4, groups=('red',))))
    assert home_overlap_pairs(ir) == [('left', 'right')]
    filt = CollisionFilter(groups={'blue': ('right',)}, group_exclusions=(('blue', 'red'),))
    assert not home_overlap_pairs(replace(ir, collision_filter=filt))


def test_excludes_are_preserved_and_order_independent():
    filt = CollisionFilter(exclude_pairs=(('right', 'left'),))
    assert not home_overlap_pairs(replace(siblings(), collision_filter=filt))
    filt = CollisionFilter(exclude_pairs=(('right', 'base'),))
    result, _ = apply_home_overlap_filters(replace(siblings(), collision_filter=filt))
    assert result.collision_filter.exclude_pairs == (('right', 'base'), ('left', 'right'))


def test_usd_wrapper_round_trip(tmp_path):
    pytest.importorskip('pxr')
    from pxr import Gf, Usd, UsdGeom, UsdPhysics

    source = tmp_path / 'source.usda'
    stage = Usd.Stage.CreateNew(str(source))
    UsdGeom.SetStageMetersPerUnit(stage, 1.)
    UsdGeom.SetStageUpAxis(stage, 'Z')
    root = UsdGeom.Xform.Define(stage, '/Model').GetPrim()
    stage.SetDefaultPrim(root)
    UsdPhysics.ArticulationRootAPI.Apply(root)
    for name in ('base', 'left', 'right'):
        body = UsdGeom.Xform.Define(stage, f'/Model/{name}').GetPrim()
        UsdPhysics.RigidBodyAPI.Apply(body)
        mass = UsdPhysics.MassAPI.Apply(body)
        mass.CreateMassAttr(1.)
        mass.CreateDiagonalInertiaAttr(Gf.Vec3f(1.))
        UsdPhysics.CollisionAPI.Apply(UsdGeom.Cube.Define(stage, f'/Model/{name}/shape').GetPrim())
        if name != 'base':
            joint = UsdPhysics.RevoluteJoint.Define(stage, f'/Model/{name}_joint')
            joint.CreateBody0Rel().SetTargets(['/Model/base'])
            joint.CreateBody1Rel().SetTargets([body.GetPath()])
    stage.GetRootLayer().Save()
    ir = Asset.load(source).intrinsic_ir
    pairs = home_overlap_pairs(ir)
    assert pairs == [('left', 'right')]
    wrapper = tmp_path / 'wrapper.usda'
    overlay = Usd.Stage.CreateNew(str(wrapper))
    overlay.GetRootLayer().subLayerPaths = ['./source.usda']
    overlay.SetDefaultPrim(overlay.GetPrimAtPath('/Model'))
    UsdGeom.SetStageMetersPerUnit(overlay, 1.)
    UsdGeom.SetStageUpAxis(overlay, 'Z')
    for a, b in pairs:
        api = UsdPhysics.FilteredPairsAPI.Apply(overlay.OverridePrim(f'/Model/{a}'))
        api.CreateFilteredPairsRel().AddTarget(f'/Model/{b}')
    overlay.GetRootLayer().Save()
    result = Asset.load(wrapper).intrinsic_ir
    assert ('left', 'right') in result.collision_filter.exclude_pairs
    assert not home_overlap_pairs(result)


def test_intersecting_bounds_are_not_solid_overlap():
    from unienv_sim.assets.ir import TriangleMesh

    # Unit simplex vs a box entering its bounding cube from the opposite corner.
    tetra = TriangleMesh(((0., 0., 0.), (1., 0., 0.), (0., 1., 0.), (0., 0., 1.)),
                         ((0, 2, 1), (0, 1, 3), (0, 3, 2), (1, 2, 3)))
    ir = siblings(0., pieces=(CollisionGeom('piece', tetra),))
    jaw = replace(ir.joints[0], origin=Pose((1., 1., 1.)))
    assert not home_overlap_pairs(replace(ir, joints=(jaw, ir.joints[1])))
    assert home_overlap_pairs(ir) == [('left', 'right')]


def test_oblique_planar_piece_has_no_volume():
    from unienv_sim.assets.ir import TriangleMesh

    sheet = TriangleMesh(((0., 0., 0.), (1., 0., 1.), (1., 1., 1.), (0., 1., 0.)),
                         ((0, 1, 2), (0, 2, 3)))
    piece = CollisionGeom('panel', sheet)
    assert not home_overlap_pairs(siblings(0., pieces=(piece,)))
    assert home_overlap_pairs(siblings(0., pieces=(piece, box('solid')))) == [('left', 'right')]
