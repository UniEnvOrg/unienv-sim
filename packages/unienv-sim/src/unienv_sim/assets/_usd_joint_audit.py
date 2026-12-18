"""Check source USD joint ownership independently of the portable importer."""

from ._usd_preimport import prepare_usd_import


def compare_source_joint_owners(audit, asset):
    path = asset._canonical_path
    ir = audit.ir
    if (path is None or ir.provenance is None or ir.provenance.source_format != 'usd'
            or asset.composition is not None):
        return
    prepare_usd_import()
    from pxr import Usd, UsdPhysics as P

    stage = Usd.Stage.Open(str(path))
    prims = list(stage.Traverse(Usd.TraverseInstanceProxies()))
    bodies = {p.GetPath() for p in prims if p.HasAPI(P.RigidBodyAPI)}
    links = {link.name: link.source.element_path for link in ir.links if link.source}
    edges = {j.source.element_path: (j.name, links.get(j.parent), links.get(j.child))
             for j in ir.joints if j.source}
    edges.update({j.source.element_path: (j.name, links.get(j.link_a), links.get(j.link_b))
                  for j in ir.loop_closures if j.source})

    def endpoint(rel):
        targets = rel.GetForwardedTargets()
        if len(targets) == 1:
            return next((str(q) for q in reversed(targets[0].GetPrefixes()) if q in bodies), None)
        return None

    for prim in prims:
        if not prim.IsA(P.Joint):
            continue
        api = P.Joint(prim)
        if not api.GetJointEnabledAttr().Get():
            continue
        path = str(prim.GetPath())
        expected = [endpoint(rel) for rel in (api.GetBody0Rel(), api.GetBody1Rel())]
        # World and non-rigid static anchors need not have a portable link.
        if not any(expected):
            continue
        name, *actual = edges.get(path, (path, None, None))
        if (expected[1] is None and not api.GetBody1Rel().GetTargets()
                and not api.GetExcludeFromArticulationAttr().Get()):
            expected.reverse()  # A world-as-body1 tree edge is normalized to world first.
        matches = all(e is None or e == v for e, v in zip(expected, actual, strict=True))
        audit.item('source_joint_ownership', name, 'passed' if matches else 'failed',
                   detail='USD relationship targets must bind to source rigid bodies, not their geometry',
                   expected=expected, actual=actual)
