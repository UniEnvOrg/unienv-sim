"""Portable preview networks for ArtVIP and Warehouse materials. Never load an MDL module."""
from pathlib import Path
import tomllib

import numpy as np
from pxr import Sdf, Usd, UsdGeom, UsdShade

T = Sdf.ValueTypeNames
OMNI = {'OmniPBR.mdl', 'OmniPBR_ClearCoat.mdl', 'OmniPBR_Opacity.mdl', 'OmniGlass.mdl'}
PRESETS = tomllib.loads(Path(__file__).with_name('_bulk_mdl_presets.toml').read_text())


def _module(shader, root, assets):
    # The fetcher scrubbed info:mdl:sourceAsset before composing the stage.
    # Match by source layer and spec path, not by material or sub-ID names.
    for spec in shader.GetPrim().GetPrimStack():
        if spec.layer.realPath:
            layer = Path(spec.layer.realPath).resolve()
            if layer.is_relative_to(root):
                key = layer.relative_to(root).as_posix()
                name = assets.get(key, {}).get(str(spec.path))
                if name:
                    return name
    return None


def _omni(module, inputs, root):
    """Map authored constants and closure-local textures like the USD importer."""
    def texture(name):
        asset = inputs.get(name)
        if not asset or not asset.path:
            return None
        path = Path(asset.resolvedPath).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            raise ValueError(f'mdl-only: {name} outside source closure')
        return Sdf.AssetPath('./source/' + path.relative_to(root).as_posix())

    get = inputs.get
    if module == 'OmniGlass.mdl':
        return dict(diffuseColor=get('glass_color', (1., 1., 1.)), metallic=0., opacity=.1,
                    ior=get('glass_ior', 1.491), roughness=get('frosting_roughness', 0.)), {}
    base = texture('diffuse_texture')
    color = np.asarray((1., 1., 1.) if base else get('diffuse_color_constant', (.2, .2, .2)))
    emission = get('enable_emission', False)
    strength = get('emissive_intensity', 1.) if emission else 0.
    opacity = get('enable_opacity', False)
    values = dict(diffuseColor=np.clip(color * get('diffuse_tint', (1., 1., 1.)), 0., 1.),
                  metallic=get('metallic_constant', 0.), roughness=get('reflection_roughness_constant', .5),
                  opacity=get('opacity_constant', 1.) if opacity else 1.,
                  emissiveColor=np.clip(np.asarray(get('emissive_color', (1., 1., 1.))) * strength, 0., 1.))
    textures = dict(diffuseColor=base, normal=texture('normalmap_texture'),
                    emissiveColor=texture('emissive_texture') if emission else None,
                    opacity=texture('opacity_texture') if opacity else None)
    return values, {k: v for k, v in textures.items() if v}


def _author(material, values, textures):
    stage = material.GetPrim().GetStage()

    def node(name, kind):
        path = material.GetPath().AppendChild(name)
        if stage.GetPrimAtPath(path):
            raise ValueError(f'Preview node already exists: {path}')
        shader = UsdShade.Shader.Define(stage, path)
        shader.CreateIdAttr(kind)
        return shader

    preview = node('UniEnvPreview', 'UsdPreviewSurface')
    for key, value in values.items():
        if key in ('diffuseColor', 'emissiveColor'):
            preview.CreateInput(key, T.Color3f).Set(tuple(map(float, value)))
        else:
            preview.CreateInput(key, T.Float).Set(float(value))
    if textures:
        uv = node('UniEnvUV', 'UsdPrimvarReader_float2')
        uv.CreateInput('varname', T.Token).Set('st')
        st = uv.CreateOutput('result', T.Float2)
        for key, file in textures.items():
            tex = node('UniEnvTexture_' + key, 'UsdUVTexture')
            tex.CreateInput('file', T.Asset).Set(file)
            tex.CreateInput('st', T.Float2).ConnectToSource(st)
            if key == 'normal':
                tex.CreateInput('scale', T.Float4).Set((2., 2., 2., 1.))
                tex.CreateInput('bias', T.Float4).Set((-1., -1., -1., 0.))
                preview.CreateInput(key, T.Normal3f)
            elif key == 'opacity':
                tex.CreateInput('scale', T.Float4).Set((1., 1., 1., float(values[key])))
            else:
                tex.CreateInput('scale', T.Float4).Set((*map(float, values[key]), 1.))
            tex.CreateInput('sourceColorSpace', T.Token).Set('raw' if key in ('normal', 'opacity') else 'sRGB')
            output = tex.CreateOutput('a', T.Float) if key == 'opacity' else tex.CreateOutput('rgb', T.Float3)
            preview.GetInput(key).ConnectToSource(output)
    material.CreateSurfaceOutput().ConnectToSource(preview.CreateOutput('surface', T.Token))


def _bound_materials(stage):
    # Compute the effective binding (including ancestors, collections and
    # binding strength), not simply the targets of authored relationships.
    api = UsdShade.MaterialBindingAPI
    purposes = set(api.GetMaterialPurposes())
    geometry = []
    for prim in stage.Traverse(Usd.TraverseInstanceProxies()):
        if prim.IsA(UsdGeom.Gprim) or prim.IsA(UsdGeom.Subset):
            geometry.append(prim)
        # The standard list misses application-specific purposes like physics.
        for rel in prim.GetAuthoredRelationships():
            name = rel.GetName()
            if name.startswith('material:binding:'):
                suffix = name.split(':')[2:]
                if suffix[0] != 'collection':
                    purposes.add(suffix[0])
                elif len(suffix) == 3:  # collection:<purpose>:<bindingName>
                    purposes.add(suffix[1])
    return {m.GetPath() for purpose in purposes
            for m in api.ComputeBoundMaterials(geometry, materialPurpose=purpose)[0] if m}


def block_mdl(stage, root, assets):
    """Preserve existing universal previews, synthesize only missing ones."""
    blocked, origins, unused = [], {}, []
    bound = None
    materials = [UsdShade.Material(p) for p in stage.Traverse() if p.IsA(UsdShade.Material)]
    for material in materials:
        outputs = [out.GetAttr() for out in material.GetOutputs()
                   if out.GetBaseName().startswith('mdl:') and out.GetAttr().GetConnections()]
        if not outputs:
            continue
        shader, _, _ = material.ComputeSurfaceSource()
        if not shader or shader.GetIdAttr().Get() != 'UsdPreviewSurface':
            path = str(material.GetPath())
            mdl = material.ComputeSurfaceSource('mdl')[0]
            module = _module(mdl, root, assets) if mdl and not shader else None
            inputs = {i.GetBaseName(): value for i in mdl.GetInputs() if (value := i.Get()) is not None} if mdl else {}
            if isinstance(module, dict):
                values, textures = _omni('OmniPBR.mdl', {**module, **inputs}, root)
                origin = 'omnipbr-wrapper'
            elif module == 'OmniGlass.mdl' or (module in OMNI and inputs):
                values, textures = _omni(module, inputs, root)
                origin = 'omnipbr-inputs' if inputs else 'omniglass-defaults'
            elif module and module.endswith('.mdl') and module[:-4] in PRESETS:
                values, textures = PRESETS[module[:-4]], {}
                origin = 'preset:' + module[:-4]
            else:
                if bound is None:
                    bound = _bound_materials(stage)
                if material.GetPath() in bound:
                    raise ValueError(f'mdl-only: {path} ({module})')
                unused.append(path)
                continue
            _author(material, values, textures)
            origins[path.removeprefix('/')] = origin
        for attr in outputs:
            # An empty list, not ClearConnections (which reveals the sublayer).
            attr.SetConnections([])
            blocked.append(str(attr.GetPath()))
    # Do not deactivate anything until all bindings have been resolved.
    for path in unused:
        stage.OverridePrim(path).SetActive(False)
    return blocked, origins, unused
