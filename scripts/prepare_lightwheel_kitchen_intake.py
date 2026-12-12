#!/usr/bin/env python3
"""Build an allowlisted NC intake from the official Lightwheel Kitchen v1.1 ZIP."""
import argparse
from hashlib import file_digest
from pathlib import Path
from shutil import copyfileobj
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ARCHIVE_SHA256 = '0da8b4d87ca9d682c039e0a92948cb736970d0e1e2849c4b907e11d34b474d1e'
ROOT = 'Collected_KichenRoom'
ASSETS = {
    'fixtures/lightwheel_kitchen/toaster003': ('Toaster003/Toaster003.usd', {
        'Toaster003/Toaster003.usd': 'b08d66168def455c974d8d1b806e4c39f5221588b7c91da53c8c0ef9f65435d2',
        'Toaster003/textures/T_Toaster003_BC001.png': '2925f10460bd3911b2efe5632d782935b0f010ca41280868f270c7d024a998ca',
    }),
    'fixtures/lightwheel_kitchen/range_hood015': ('RangeHood015/RangeHood015.usd', {
        'RangeHood015/RangeHood015.usd': 'acf43be175ab4d1c4e660807edecddc6da23bc8d4cd290590fe562919995b9d4',
        'RangeHood015/textures/T_RangeHood015_BC001.png': 'd798ca1f393c795d43476dc41b60e64442803d69a2007b09a0975da6d0fb895e',
    }),
    'fixtures/lightwheel_kitchen/door012': ('Door012/Door012.usd', {
        'Door012/Door012.usd': '90998e1824677d2db3b8231abd99547036f91e2cb62822a3ef18b57e2cac9fe4',
    }),
    'objects/lightwheel_kitchen/kitchen_disk001': ('Kitchen_Other/Kitchen_Disk001.usd', {
        'Kitchen_Other/Kitchen_Disk001.usd': '822e16fe883f869398c75bde326ba06485c428d113c7891553a00ba32d6d6915',
    }),
}


def _digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def _range_hood_preview(stage):
    from pxr import Gf, Sdf, UsdShade

    material = UsdShade.Material.Get(stage, '/root/Looks/MI_RangeHood015_001')
    source = UsdShade.Shader.Get(stage, material.GetPath().AppendChild(material.GetPrim().GetName()))
    if (not source or source.GetSourceAsset('mdl') != Sdf.AssetPath('OmniPBR.mdl')
            or source.GetInput('diffuse_texture').Get().path != './textures/T_RangeHood015_BC001.png'
            or source.GetInput('texture_scale').Get() != Gf.Vec2f(1., 1.)
            or source.GetInput('texture_translate').Get() != Gf.Vec2f(0., 0.)
            or source.GetInput('texture_rotate').Get() != 0.
            or source.GetInput('enable_opacity_texture').Get() or source.GetInput('enable_emission').Get()):
        raise ValueError('Range hood material differs from the audited OmniPBR graph')
    path = material.GetPath()
    preview = UsdShade.Shader.Define(stage, path.AppendChild('Preview'))
    preview.CreateIdAttr('UsdPreviewSurface')
    uv = UsdShade.Shader.Define(stage, path.AppendChild('UV'))
    uv.CreateIdAttr('UsdPrimvarReader_float2')
    uv.CreateInput('varname', Sdf.ValueTypeNames.Token).Set('st')
    uv_out = uv.CreateOutput('result', Sdf.ValueTypeNames.Float2)
    color = UsdShade.Shader.Define(stage, path.AppendChild('BaseColor'))
    color.CreateIdAttr('UsdUVTexture')
    color.CreateInput('file', Sdf.ValueTypeNames.Asset).Set(source.GetInput('diffuse_texture').Get())
    color.CreateInput('st', Sdf.ValueTypeNames.Float2).ConnectToSource(uv_out)
    color.CreateInput('sourceColorSpace', Sdf.ValueTypeNames.Token).Set('sRGB')
    rgb = color.CreateOutput('rgb', Sdf.ValueTypeNames.Float3)
    preview.CreateInput('diffuseColor', Sdf.ValueTypeNames.Color3f).ConnectToSource(rgb)
    # The upstream graph does not author either value. Use an explicit dry,
    # satin finish; its mixed control and body atlas is not a metallic mask.
    preview.CreateInput('metallic', Sdf.ValueTypeNames.Float).Set(0.)
    preview.CreateInput('roughness', Sdf.ValueTypeNames.Float).Set(.45)
    preview.CreateInput('opacity', Sdf.ValueTypeNames.Float).Set(source.GetInput('opacity_constant').Get())
    material.CreateSurfaceOutput().ConnectToSource(preview.CreateOutput('surface', Sdf.ValueTypeNames.Token))
    for output in material.GetOutputs():
        if output.GetBaseName().startswith('mdl:'):
            material.GetPrim().RemoveProperty(output.GetFullName())
    stage.RemovePrim(source.GetPath())


JOINT_NAMES = {
    'Door012.usd': {
        '/root/Door012_Handle/RevoluteJoint': 'HandleFront',
        '/root/Door012_Handle001/RevoluteJoint': 'HandleBack',
        '/root/Door012_Door/Door012_Door/RevoluteJoint': 'DoorHinge',
    },
    'Toaster003.usd': {
        '/root/Toaster003_Knob001/Toaster003_Knob001/RevoluteJoint': 'Dial',
        '/root/Toaster003_Lever001/Toaster003_Lever001/PrismaticJoint': 'Lever',
    },
    'RangeHood015.usd': {
        f'/root/RangeHood015_Button{i:03d}/PrismaticJoint': f'Button{i}' for i in range(1, 5)
    },
}


def _hood_metres(stage):
    from pxr import UsdGeom, UsdPhysics

    scale = UsdGeom.GetStageMetersPerUnit(stage)
    if scale != .01:
        raise ValueError('Unexpected range hood stage units')
    for prim in stage.TraverseAll():
        for attribute in prim.GetAuthoredAttributes():
            name = attribute.GetName()
            if name in {'points', 'extent'}:
                if attribute.GetNumTimeSamples():
                    raise ValueError('Unexpected range hood geometry samples')
                v = attribute.Get()
                attribute.Set(type(v)([point * scale for point in v]))
            elif (name.startswith('xformOp:translate') or name in {'physics:localPos0', 'physics:localPos1'}
                  or prim.IsA(UsdPhysics.PrismaticJoint) and name in {'physics:lowerLimit', 'physics:upperLimit'}):
                if attribute.GetNumTimeSamples():
                    raise ValueError('Unexpected range hood transform samples')
                attribute.Set(attribute.Get() * scale)
    UsdGeom.SetStageMetersPerUnit(stage, 1.)
    # Mount at scene placement time rather than retaining an implicit kinematic
    # world anchor on the hood's base. Internal button joints stay unchanged.
    root = stage.GetPrimAtPath('/root/RangeHood015_Body001_01')
    rigid = UsdPhysics.RigidBodyAPI(root)
    if not rigid or not rigid.GetKinematicEnabledAttr().Get():
        raise ValueError('Unexpected range hood base state')
    rigid.CreateKinematicEnabledAttr(False)


def _normalize(path, *, convert_mdl, expected):
    from pxr import Sdf, Usd, UsdPhysics, UsdShade, UsdUtils

    stage = Usd.Stage.Open(str(path))
    if not stage or stage.GetCompositionErrors() or {layer.realPath for layer in stage.GetUsedLayers()
                                                       if layer.realPath} != {str(path)}:
        raise ValueError('Lightwheel asset does not compose as a standalone audited stage')
    layer = stage.GetRootLayer()
    # These layers store source-side camera and editor preferences, not model data.
    layer.customLayerData = {}
    layer.comment = ''
    layer.documentation = ''
    for prim in stage.TraverseAll():
        prim.ClearCustomData()
        for attribute in prim.GetAuthoredAttributes():
            name = attribute.GetName()
            if name.startswith('omni:scripting:'):
                raise ValueError('Unexpected script hook in Lightwheel stage')
            if name.startswith('physxCookedData:'):
                prim.RemoveProperty(name)
        for schema in prim.GetAppliedSchemas():
            if schema.startswith('PhysxCookedDataAPI:'):
                prim.RemoveAppliedSchema(schema)
    # Runtime adapters address native joints by name, not by their full prim
    # path. These pinned stages reuse 'RevoluteJoint'/'PrismaticJoint' names.
    # Move joints outside mesh subtrees as well, so a per-mesh visual reference
    # cannot bring a second copy of the joint into a physics stage.
    joints = JOINT_NAMES.get(path.name, {})
    if joints:
        UsdPhysics.ArticulationRootAPI.Apply(stage.GetDefaultPrim())
        group = stage.DefinePrim('/root/UniEnvJoints', 'Scope').GetPath()
        for old, name in joints.items():
            prim = stage.GetPrimAtPath(old)
            editor = Usd.NamespaceEditor(stage)
            if (not prim.IsA(UsdPhysics.Joint) or not editor.MovePrimAtPath(old, group.AppendChild(name))
                    or not editor.CanApplyEdits() or not editor.ApplyEdits()):
                raise ValueError(f'Lightwheel joint relocation failed: {old}')
    if convert_mdl:
        _range_hood_preview(stage)
        _hood_metres(stage)
    for prim in stage.TraverseAll():
        if prim.IsA(UsdShade.Shader) and 'mdl' in UsdShade.NodeDefAPI(prim).GetSourceTypes():
            raise ValueError('MDL still authored in Lightwheel stage')
    if not layer.Save():
        raise ValueError('Could not save portable Lightwheel stage')
    layers, assets, missing = UsdUtils.ComputeAllDependencies(Sdf.AssetPath(str(path)))
    resolved = {Path(layer.realPath) for layer in layers} | {Path(p) for p in assets}
    if missing or resolved != expected:
        raise ValueError('Lightwheel package does not match its audited dependency closure')


def prepare(archive, out):
    if out.exists() or out.is_symlink():
        raise FileExistsError('Intake output must not exist')
    if _digest(archive) != ARCHIVE_SHA256:
        raise ValueError('Official Lightwheel Kitchen v1.1 ZIP checksum mismatch')
    out.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(archive) as zip_, TemporaryDirectory(dir=out.parent) as work:
        for id_, (model, members) in ASSETS.items():
            folder = Path(work).resolve() / id_ / 'source'
            source_parent = Path(model).parent
            copied = set()
            for member, expected in members.items():
                path = folder / Path(member).relative_to(source_parent)
                path.parent.mkdir(parents=True, exist_ok=True)
                with zip_.open(f'{ROOT}/{member}') as source, path.open('xb') as target:
                    copyfileobj(source, target, length=1 << 20)
                if _digest(path) != expected:
                    raise ValueError(f'Audited Lightwheel member checksum mismatch: {member}')
                copied.add(path)
            _normalize(folder / Path(model).name, convert_mdl=id_.endswith('/range_hood015'), expected=copied)
            print(f'{id_}: {len(copied)} pinned closure files', flush=True)
        if out.exists() or out.is_symlink():
            raise FileExistsError('Intake output must not exist')
        Path(work).rename(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path, help='official v1.1 release ZIP; never unpacked in bulk')
    parser.add_argument('out', type=Path, help='new intake directory')
    args = parser.parse_args()
    try:
        prepare(args.archive, args.out)
    except (OSError, RuntimeError, ValueError) as exc:
        parser.exit(1, f'{exc}\n')


if __name__ == '__main__':
    main()
