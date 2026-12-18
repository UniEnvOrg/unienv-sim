"""Preserve an isolated USD body's render mesh without changing its loaded physics representation."""
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from pxr import Sdf, Tf, Usd, UsdGeom, UsdPhysics, UsdShade, UsdUtils

from ._usd_preimport import prepare_usd_import
from .ir import TriangleMesh, file_hash
from .render_realization import IMPLEMENTATION, METHOD

# Host-provided MDL standard libraries are implicit in the renderer version;
# external modules on this narrow route are only these audited implementations.
_MDL = {
    'OmniPBR.mdl': '6e6b3acbccd236e21a6c29964a431d2a53e77251cc6b8b1bc975eb1c62da1781',
    'OmniPBR_ClearCoat.mdl': 'd84c5ba482561c0eaea2e0c5b607358af549e36cd921773462f92dbc4f32cbc3',
    'OmniPBRBase.mdl': 'a8fd9fe174e91892e94d06da90ba453a124024c2ce2c033be9d82c9e2f76a3b7',
}
_CONNECTION_LIMIT = 512
_PHYSICS = {'PhysicsCollisionAPI', 'PhysicsMeshCollisionAPI', 'PhysxCollisionAPI',
            'PhysxSDFMeshCollisionAPI', 'PhysxConvexDecompositionCollisionAPI'}


class Ineligible(ValueError):
    """Not supported by the narrow native visual path."""


def require(value, reason):
    if not value:
        raise Ineligible(reason)


def _pin(path, manifest, deps):
    path = Path(path).resolve(strict=True)
    root = manifest.path.parent.resolve()
    require(path.is_relative_to(root), 'resource escapes the package')
    relative = path.relative_to(root).as_posix()
    if relative not in deps:
        expected = manifest.hashes.get(relative)
        require(expected and path.is_file() and file_hash(path) == expected, 'resource not verified by the package manifest')
        deps[relative] = expected
    return relative


def _layers(path, manifest, deps):
    # Inspect arcs before composition; never ask USD to open arbitrary remote or unresolved resources.
    seen, pending = set(), [Path(path).resolve(strict=True)]
    while pending:
        layer = pending.pop()
        rel = _pin(layer, manifest, deps)
        if rel in seen:
            continue
        seen.add(rel)
        require(len(seen) <= 256, 'too many source layers')
        # ExtractExternalReferences includes asset-valued shader attributes in
        # the references list. Inspect composition spec arcs separately so a
        # format plugin (e.g. a non-USD reference) cannot be loaded by USD.
        sdf = Sdf.Layer.FindOrOpen(str(layer))
        require(sdf and Path(sdf.realPath).resolve() == layer, 'source layer lookup changed')

        def arc_path(ref):
            candidate = Path(ref)
            require(not candidate.is_absolute() and not any(c in ref for c in ':\\[]<>?#'),
                    'unsupported USD dependency path')
            return layer.parent / candidate

        def require_usd(ref):
            if ref:
                require(arc_path(ref).suffix.lower() in ('.usd', '.usda', '.usdc'), 'non-USD composition arc')

        def validate_arc(spec_path):
            spec = sdf.GetObjectAtPath(spec_path)
            if isinstance(spec, Sdf.PrimSpec):
                for arc in (*spec.referenceList.GetAppliedItems(), *spec.payloadList.GetAppliedItems()):
                    require_usd(arc.assetPath)

        for sub in sdf.subLayerPaths:
            require_usd(sub)
        sdf.Traverse(Sdf.Path.absoluteRootPath, validate_arc)
        for refs in UsdUtils.ExtractExternalReferences(str(layer)):
            for ref in refs:
                full = arc_path(ref)
                _pin(full, manifest, deps)
                if full.suffix.lower() in ('.usd', '.usda', '.usdc'):
                    pending.append(full.resolve())


def _schema(prim):
    value = prim.GetMetadata('apiSchemas')
    return set(value.GetAppliedItems()) if value is not None else set()


def _physics_field(name):
    return name.split(':', 1)[0].lower().startswith(('physics', 'physx', 'newton', 'mjc'))


def _material_graph(material, manifest, deps):
    root = material.GetPath()
    stack, nodes = [material.GetPrim()], {}
    edges = {}
    # The render reference does not import arbitrary nodes or a physical material.
    require(not _schema(material.GetPrim()) - {'SemanticsLabelsAPI:material'}, 'unsupported material schema')
    while stack:
        prim = stack.pop()
        if prim.GetPath() in nodes:
            continue
        require(prim.GetPath().HasPrefix(root), 'shader graph escapes material reference')
        require(prim.IsA(UsdShade.Material) or prim.IsA(UsdShade.Shader) or prim.IsA(UsdShade.NodeGraph),
                'unsupported shader graph node')
        data = nodes[prim.GetPath()] = []
        require(len(nodes) <= 96 and not prim.GetAuthoredRelationships()
                and (prim == material.GetPrim() or _schema(prim) <= {'NodeDefAPI'}), f'unsupported shader graph size, schema or relationship: {prim.GetPath()} {_schema(prim)}')
        shader = UsdShade.Shader(prim)
        if shader:
            implementation = shader.GetImplementationSource()
            require((implementation == 'id' and shader.GetIdAttr().Get() in
                     ('UsdPreviewSurface', 'UsdUVTexture', 'UsdTransform2d', 'UsdPrimvarReader_float2'))
                    or (implementation == 'sourceAsset' and shader.GetSourceAssetSubIdentifier('mdl') == 'OmniPBR'),
                    'unknown shader implementation')
        for attr in sorted(prim.GetAuthoredAttributes(), key=lambda a: a.GetName()):
            name = attr.GetName()
            shading = name.startswith(('inputs:', 'outputs:', 'info:'))
            nonvisual = name.startswith(('omni:simready:nonvisual:', 'pxr:usd:physics_', 'semantics:labels:')) or name == 'pbr_needs_sync'
            require((shading or nonvisual) and not attr.GetTimeSamples(),
                    f'animated or non-shader material attribute: {prim.GetPath()}.{name}')
            connections = attr.GetConnections()
            require(shading or not connections, 'nonvisual metadata has a shader connection')
            for prop in connections:
                target = prim.GetStage().GetAttributeAtPath(prop)
                require(prop.GetPrimPath().HasPrefix(root) and target, 'material connection has no bound local target')
                require(target.IsAuthored() and prop.name.startswith(('inputs:', 'outputs:')),
                        'material connection has no authored shading target')
                edges.setdefault(attr.GetPath(), []).append(prop)
                require(len(edges) < _CONNECTION_LIMIT and len(connections) == 1, 'ambiguous or excessive shader wiring')
                stack.append(target.GetPrim())
            value = attr.Get()
            if isinstance(value, Sdf.AssetPath):
                if value.path:
                    require(value.resolvedPath, 'material has an unresolved asset')
                    relative = _pin(value.resolvedPath, manifest, deps)
                    if Path(relative).suffix.lower() == '.mdl':
                        module = Path(value.resolvedPath)
                        require(name == 'info:mdl:sourceAsset' and module.name == 'OmniPBR.mdl', 'unreviewed MDL module')
                        for companion, digest in _MDL.items():
                            mdl = _pin(module.with_name(companion), manifest, deps)
                            require(deps[mdl] == digest, 'unknown MDL implementation or dependency')
                    else:
                        require(Path(relative).suffix.lower() in ('.png', '.jpg', '.jpeg'), 'unsupported material resource type')
                    value = relative
                else:
                    value = None
            require(str(attr.GetTypeName()) != 'asset[]', 'multi-asset material input is unsupported')
            data.append((name, str(value), [str(p.MakeRelativePath(root)) for p in connections]))
    visited, active = set(), set()

    def check(path):
        require(path not in active, 'cyclic shader connections')
        if path in visited:
            return
        active.add(path)
        for target in edges.get(path, ()):
            check(target)
        active.remove(path)
        visited.add(path)

    for path in edges:
        check(path)
    require(not ({prim.GetPath() for prim in Usd.PrimRange.AllPrims(material.GetPrim())} - nodes.keys()),
            'material reference contains disconnected or unsupported descendants')
    return sorted((str(path.MakeRelativePath(root)), attrs) for path, attrs in nodes.items())


def _bindings(mesh, manifest, deps):
    """Fingerprint exact face owners and all effective shading purposes, not just prim defaults."""
    api = UsdShade.MaterialBindingAPI(mesh)
    counts = UsdGeom.Mesh(mesh).GetFaceVertexCountsAttr().Get()
    require(counts is not None and len(counts) > 0, 'visual has no faces')
    n = len(counts)
    targets = [(mesh, ())]
    assigned = set()
    for sub in sorted(api.GetMaterialBindSubsets(), key=lambda sub: sub.GetPath()):
        ids = sub.GetIndicesAttr()
        values = ids.Get()
        require(values is not None and len(values) > 0, 'material subset has no faces')
        indices = tuple(values)
        require(not ids.GetTimeSamples() and sub.GetElementTypeAttr().Get() == 'face'
                and all(0 <= i < n for i in indices) and not assigned.intersection(indices)
                and len(set(indices)) == len(indices), 'invalid or overlapping material subsets')
        assigned.update(indices)
        targets.append((sub.GetPrim(), indices))
    require(set(mesh.GetAllChildren()) == {target for target, _ in targets[1:]}
            and not any(target.GetAllChildren() for target, _ in targets[1:]),
            'only material subsets may descend from the visual')
    records = []
    for target, faces in targets:
        graph = []
        for purpose in ('', 'full', 'preview'):
            material, relation = UsdShade.MaterialBindingAPI(target).ComputeBoundMaterial(purpose)
            require(material and relation, 'unbound visual material')
            require(relation.GetName() in ('material:binding', f'material:binding:{purpose}')
                    and not material.GetPath().HasPrefix(mesh.GetPath()), 'expected direct shading material ownership')
            if target != mesh and purpose == '':
                require(relation.GetPrim() == target, 'subset does not own its bound material')
            graph.append((purpose, _material_graph(material, manifest, deps)))
        records.append((str(target.GetPath().MakeRelativePath(mesh.GetPath())), faces, graph))
    return sha256(json.dumps(records, separators=(',', ':')).encode()).hexdigest()


@dataclass(frozen=True)
class NativeVisual:
    stage: object
    file: Path
    mesh: object
    matrix: object
    manifest: object
    proof: dict


def _source_mesh(source, link, ir):
    """Find the one pinned render mesh, not a replacement for the portable IR."""
    visuals = link.visuals
    require(visuals and all(v.source and v.source.element_path for v in visuals),
            'not an isolated single-mesh body')
    prims = tuple(source.GetPrimAtPath(v.source.element_path) for v in visuals)
    if len(prims) == 1 and prims[0] and prims[0].IsA(UsdGeom.Mesh):
        return prims[0]  # the original unsplit native path

    provenance = ir.provenance
    require(provenance and provenance.importer == 'usd'
            and provenance.importer_version.isdigit() and int(provenance.importer_version) >= 14
            and all(p and p.IsA(UsdGeom.Subset) for p in prims)
            and len(set(prims)) == len(visuals)
            and all(isinstance(v.geometry, TriangleMesh) and v.origin == visuals[0].origin for v in visuals),
            'not a portable single-mesh subset group')
    mesh = prims[0].GetParent()
    require(mesh.IsA(UsdGeom.Mesh) and all(p.GetParent() == mesh for p in prims),
            'portable subsets do not all belong to one mesh')
    api = UsdShade.MaterialBindingAPI(mesh)
    require(api.GetMaterialBindSubsetsFamilyType() in (UsdGeom.Tokens.partition, UsdGeom.Tokens.nonOverlapping)
            and set(prims) == {s.GetPrim() for s in api.GetMaterialBindSubsets()},
            'portable parts do not match the complete material subset family')
    geom = UsdGeom.Mesh(mesh)
    counts = geom.GetFaceVertexCountsAttr().Get()
    require(geom.GetSubdivisionSchemeAttr().Get() == UsdGeom.Tokens.none
            and not geom.GetHoleIndicesAttr().Get() and counts and all(n >= 3 for n in counts),
            'native subset grouping requires a polygon mesh without holes')
    used = set()
    for part, prim in zip(visuals, prims):
        subset = UsdGeom.Subset(prim)
        attr = subset.GetIndicesAttr()
        ids = attr.Get()
        require(subset.GetElementTypeAttr().Get() == UsdGeom.Tokens.face and not attr.GetTimeSamples()
                and ids and all(0 <= i < len(counts) for i in ids) and len(set(ids)) == len(ids)
                and not used.intersection(ids) and len(part.geometry.faces) == sum(counts[i] - 2 for i in ids),
                'portable subset group has invalid, overlapping or incomplete face membership')
        used.update(ids)
    require(len(used) == len(counts), 'portable subsets do not exhaust the source mesh faces')
    return mesh


def _inspect(candidate):
    prepare_usd_import()
    path, manifest, ir = candidate
    deps = {}
    relative = _pin(path, manifest, deps)
    _layers(path, manifest, deps)
    source = Usd.Stage.Open(str(path))
    require(source and source.GetDefaultPrim() and not source.HasAuthoredTimeCodeRange()
            and UsdGeom.GetStageMetersPerUnit(source) == 1. and UsdGeom.GetStageUpAxis(source) == 'Z',
            'expected a static Z-up metre USD source')
    for layer in source.GetUsedLayers():
        if layer != source.GetSessionLayer():
            require(layer.realPath, 'unexpected anonymous or unresolved USD dependency')
            _pin(layer.realPath, manifest, deps)
    link, = ir.links
    bodies = []
    for prim in source.Traverse(Usd.TraverseInstanceProxies()):
        require(not prim.IsA(UsdPhysics.Joint) and not prim.HasAPI(UsdPhysics.ArticulationRootAPI), 'articulated source')
        if prim.HasAPI(UsdPhysics.RigidBodyAPI):
            bodies.append(prim)
    require(len(bodies) == 1 and link.source, 'not an isolated single-mesh body')
    body, = bodies
    mesh = _source_mesh(source, link, ir)
    require(body.GetPath() == Sdf.Path(link.source.element_path) and body.GetPath().HasPrefix(source.GetDefaultPrim().GetPath())
            and mesh and mesh.GetParent() == body and mesh.IsA(UsdGeom.Mesh)
            and not (body.IsInstanceProxy() or mesh.IsInstance() or mesh.IsInstanceProxy()), 'visual ownership differs from the canonical link')
    for prim in (mesh, *mesh.GetAllChildren()):
        require(not any(p.GetTimeSamples() for p in prim.GetAuthoredAttributes()), 'animated visual geometry')
        require(all(r.GetName() in ('material:binding', 'material:binding:full', 'material:binding:preview')
                    for r in prim.GetAuthoredRelationships()), 'non-shading relationship on visual')
        require(_schema(prim) <= {'MaterialBindingAPI'} | (_PHYSICS if prim == mesh else set()), 'unrecognized schema on visual')
    c = UsdPhysics.CollisionAPI(mesh)
    if c:
        enabled = c.GetCollisionEnabledAttr()
        require(enabled.HasAuthoredValueOpinion() and enabled.Get() is False, 'render mesh can collide in source')
    cursor = mesh
    while cursor and not cursor.IsPseudoRoot():
        xf = UsdGeom.Xformable(cursor)
        if xf:
            require(not xf.TransformMightBeTimeVarying() and not xf.GetResetXformStack(), 'non-constant visual transform stack')
        cursor = cursor.GetParent()
    require(UsdGeom.Imageable(mesh).ComputeVisibility() != UsdGeom.Tokens.invisible
            and UsdGeom.Imageable(mesh).ComputePurpose() == UsdGeom.Tokens.default_, 'hidden or purpose-specific source mesh')
    matrix = UsdGeom.XformCache().GetLocalToWorldTransform(body)
    a = np.asarray(matrix)
    rotation = a[:3, :3]
    require(np.isfinite(a).all() and np.array_equal(a[:, 3], [0., 0., 0., 1.])
            and np.allclose(rotation.T @ rotation, np.eye(3), rtol=0., atol=1e-10)
            and np.linalg.det(rotation) > 0 and not np.array_equal(a, np.eye(4)), 'source body pose is not a nonidentity rigid transform')
    require(not UsdGeom.PrimvarsAPI(body).FindPrimvarsWithInheritance(), 'unrepresentable inherited geometry primvars')
    graph = _bindings(mesh, manifest, deps)
    proof = dict(method=METHOD, implementation=IMPLEMENTATION, source=relative, link=link.name,
                 source_body=str(body.GetPath()), source_mesh=str(mesh.GetPath()),
                 source_to_link_row_major=a.tolist(), dependencies=dict(sorted(deps.items())), binding_graph_sha256=graph)
    return NativeVisual(source, path, mesh, matrix, manifest, proof)


def native_visual(handle):
    """Return a validated plan or leave the existing portable realization selected."""
    get = getattr(handle, 'canonical_rebased_usd', None)
    if get and (candidate := get()) is not None:
        try:
            plan = _inspect(candidate)
            # Namespace references and bindings are tested in a scratch stage before live authoring.
            probe = Usd.Stage.CreateInMemory()
            owner = UsdGeom.Xform.Define(probe, '/World/Owner').GetPrim()
            UsdPhysics.RigidBodyAPI.Apply(owner)
            attach_native_visual(probe, plan, owner)
            return plan
        except (Ineligible, OSError, Tf.ErrorException):
            pass
    return None


def attach_native_visual(stage, plan, owner):
    """Author only under the existing rigid parent; do not re-pose it or expose any new body/collider."""
    require(owner.HasAPI(UsdPhysics.RigidBodyAPI), 'render destination is not the existing rigid link')
    p = owner.GetPath().AppendChild('NativeVisualAlignment')
    require(not stage.GetPrimAtPath(p), 'render alignment already exists')
    parent = UsdGeom.Xform.Define(stage, p)
    parent.AddTransformOp(opSuffix='sourceToCanonical').Set(plan.matrix)
    visual = stage.DefinePrim(p.AppendChild('Visual_0'))
    source = plan.mesh
    require(visual.GetReferences().AddReference(str(plan.file), source.GetPath()), 'cannot reference source mesh')
    for prim in Usd.PrimRange(visual, Usd.TraverseInstanceProxies()):
        for name in _schema(prim) - {'MaterialBindingAPI'}:
            require(name in _PHYSICS and prim.RemoveAppliedSchema(name), 'unsupported physics schema on render child')
        for attr in prim.GetAuthoredAttributes():
            if _physics_field(attr.GetName()):
                attr.Block()
                require(attr.Get() is None, 'physics value survived on render child')
        require(_schema(prim) <= {'MaterialBindingAPI'}, 'physics schema survived on render child')
    copy_material_binding(stage, str(plan.file), source, visual)
    for sub in UsdShade.MaterialBindingAPI(source).GetMaterialBindSubsets():
        target = visual.GetChild(sub.GetPrim().GetName())
        require(target, 'missing material subset in render reference')
        copy_material_binding(stage, str(plan.file), sub.GetPrim(), target)
    return read_attachment(stage, plan, str(owner.GetPath()))


def read_attachment(stage, plan, rigid_path):
    """Prove the actual composed USD under the runtime actor, independent of its runtime pose."""
    owner = stage.GetPrimAtPath(rigid_path)
    parent = owner.GetChild('NativeVisualAlignment') if owner else None
    visual = parent.GetChild('Visual_0') if parent else None
    require(owner and owner.HasAPI(UsdPhysics.RigidBodyAPI) and parent and visual and visual.IsA(UsdGeom.Mesh)
            and parent.GetAllChildren() == [visual] and not _schema(parent)
            and not parent.GetAuthoredRelationships(), 'missing or ambiguous loaded alignment ownership')
    xform = UsdGeom.Xformable(parent)
    ops = xform.GetOrderedXformOps()
    require(len(ops) == 1 and ops[0].GetOpName() == 'xformOp:transform:sourceToCanonical'
            and not xform.GetResetXformStack() and ops[0].Get() == plan.matrix,
            'loaded mesh lacks the exact single source-to-link transform')
    references = visual.GetMetadata('references')
    refs = references.GetAppliedItems() if references is not None else ()
    require(len(refs) == 1 and refs[0].assetPath == str(plan.file) and refs[0].primPath == plan.mesh.GetPath()
            and refs[0].layerOffset == Sdf.LayerOffset(), 'loaded mesh does not reference the verified source')
    visual_xf, source_xf = UsdGeom.Xformable(visual), UsdGeom.Xformable(plan.mesh)
    require(not visual_xf.GetResetXformStack() and source_xf.GetLocalTransformation() == visual_xf.GetLocalTransformation(), 'the mesh-local transform changed during attachment')
    for prim in Usd.PrimRange(visual, Usd.TraverseInstanceProxies()):
        require(_schema(prim) <= {'MaterialBindingAPI'}
                and all(not _physics_field(attr.GetName()) or attr.Get() is None for attr in prim.GetAuthoredAttributes()),
                'physics survived on the loaded visual payload')
    source_props = {a.GetName(): a for a in plan.mesh.GetAuthoredAttributes() if not _physics_field(a.GetName())}
    load_props = {a.GetName(): a for a in visual.GetAuthoredAttributes() if not _physics_field(a.GetName())}
    require(load_props.keys() == source_props.keys()
            and all(load_props[name].Get() == attr.Get() and load_props[name].GetTypeName() == attr.GetTypeName()
                    for name, attr in source_props.items()), 'composed geometry differs from its verified source')
    deps = {}
    require(_bindings(visual, plan.manifest, deps) == plan.proof['binding_graph_sha256']
            and all(plan.proof['dependencies'].get(k) == v for k, v in deps.items()), 'attached shader or subset proof differs')
    return {**plan.proof, 'rigid_prim': rigid_path, 'visual_prim': str(visual.GetPath())}



def copy_material_binding(stage, file, source, target):
    # References to a Gprim don't include ancestor bindings or binding targets
    # outside that Gprim. Resolve on the *source* stage, then reference the
    # material under a stage-local library and rebind the composed visual.
    source_binding = UsdShade.MaterialBindingAPI(source)
    for purpose in (UsdShade.Tokens.allPurpose, UsdShade.Tokens.full, UsdShade.Tokens.preview):
        material, relation = source_binding.ComputeBoundMaterial(materialPurpose=purpose)
        if not material or not relation:
            continue
        # Don't promote a fallback all-purpose binding to full or preview.
        rel = relation.GetName().split(":")
        declared = (rel[3] if len(rel) == 5 else "") if "collection" in rel else (rel[2] if len(rel) == 3 else "")
        if declared != purpose:
            continue
        if material.GetPath().HasPrefix(source.GetPath()):
            path = target.GetPath().AppendPath(material.GetPath().MakeRelativePath(source.GetPath()))
            native = UsdShade.Material.Get(stage, path)
        else:
            name = sha256(f"{file}\0{material.GetPath()}".encode()).hexdigest()[:24]
            path = Sdf.Path(f"/World/UniEnvRenderMaterials/M_{name}")
            native = UsdShade.Material.Get(stage, path)
            if not native:
                UsdGeom.Scope.Define(stage, path.GetParentPath())
                native = UsdShade.Material.Define(stage, path)
                native.GetPrim().GetReferences().AddReference(file, material.GetPath())
        if native:
            UsdShade.MaterialBindingAPI.Apply(target).Bind(native, materialPurpose=purpose)
