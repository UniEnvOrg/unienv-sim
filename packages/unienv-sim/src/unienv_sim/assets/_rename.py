"""Translate a supplied asset's identifiers before applying canonical overrides."""
from dataclasses import replace

from ._resources import replace_ir


def rename_ir(ir, joints, links):
    if not (joints or links):
        return ir

    def j(name):
        return joints.get(name, name)

    def b(name):
        return links.get(name, name)

    filt = ir.collision_filter
    return replace_ir(ir, scene_base=j(ir.scene_base), root=b(ir.root), links=tuple(replace(l, name=b(l.name)) for l in ir.links),
                      frozen_joints={j(name): q for name, q in ir.frozen_joints.items()},
                      keyframes={name: {j(joint): q for joint, q in row.items()} for name, row in ir.keyframes.items()},
                      joints=tuple(replace(x, name=j(x.name), parent=b(x.parent), child=b(x.child)) for x in ir.joints),
                      frames=tuple(replace(x, link=b(x.link)) for x in ir.frames),
                      actuators=tuple(replace(x, joint=j(x.joint)) for x in ir.actuators),
                      fixed_sum_drives=tuple(replace(x, terms=tuple((j(name), coef) for name, coef in x.terms))
                                             for x in ir.fixed_sum_drives),
                      couplings=tuple(replace(x, follower=j(x.follower), leader=j(x.leader)) for x in ir.couplings),
                      loop_closures=tuple(replace(x, link_a=b(x.link_a), link_b=b(x.link_b)) for x in ir.loop_closures),
                      tendons=tuple(replace(x, joints=tuple((j(name), coef) for name, coef in x.joints)) for x in ir.tendons),
                      collision_filter=replace(filt, groups={g: tuple(map(b, v)) for g, v in filt.groups.items()},
                                               exclude_pairs=tuple((b(a), b(c)) for a, c in filt.exclude_pairs)))
