"""Offline SimReady UDIM intake. Run on a complete, pinned, screened local USD tree.

Build in a separate empty package directory; the caller materializes the remaining
unmodified layers from the source pins and locks the generated files as intake data.
No source file is overwritten. Requires usd-core, NumPy, OpenCV and Pillow.
"""

import math
import os
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import NamedTuple

import cv2
import numpy as np
from PIL import Image
from pxr import Sdf, Usd, UsdGeom, UsdShade, UsdUtils, Vt


class Hold(ValueError):
    """Unsupported or incomplete source; do not publish its partial output."""


class Layout(NamedTuple):
    ids: tuple[int, ...]
    cols: int
    rows: int
    tile: int
    pad: int
    scale: float

    @property
    def cell(self):
        return self.tile + 2 * self.pad

    @property
    def size(self):
        return self.cols * self.cell, self.rows * self.cell


def layout(ids, resolution):
    ids = tuple(sorted(set(ids)))
    if not ids or ids[0] < 1001 or ids[-1] > 9999 or resolution < 1:
        raise Hold("udim: invalid layout")
    cols = math.ceil(math.sqrt(len(ids)))
    rows = math.ceil(len(ids) / cols)
    limit = 8192 // cols
    tile = min(resolution, limit)
    while tile > 0:
        pad = max(1, round(tile / 512))
        if tile + 2 * pad <= limit:
            return Layout(ids, cols, rows, tile, pad, tile / resolution)
        tile -= 1
    raise Hold("udim: atlas overflow")


def _face_tiles(uv, counts):
    uv = np.asarray(uv, dtype=np.float64)
    counts = np.asarray(counts, dtype=np.int64)
    if (
        not counts.size
        or np.any(counts < 3)
        or uv.shape != (counts.sum(), 2)
        or not np.isfinite(uv).all()
    ):
        raise Hold("udim: invalid topology or UVs")
    starts = counts.cumsum() - counts
    xy = np.floor(np.add.reduceat(uv, starts, axis=0) / counts[:, None])
    delta = uv - np.repeat(xy, counts, axis=0)
    outside = ((delta < -1e-6) | (delta > 1 + 1e-6)).any(axis=1)
    return xy, delta, np.logical_or.reduceat(outside, starts)


def remap(uv, counts, grid):
    """Remap flattened face corners, including shared vertices on integer edges."""
    xy, delta, crossing = _face_tiles(uv, counts)
    seams = crossing.sum()
    if seams:
        raise Hold(f"udim: seam-crossing ({seams} faces)")
    if (xy < 0).any() or (xy[:, 0] >= 10).any():
        raise Hold("udim: invalid UV tile")
    ids = 1001 + xy[:, 0] + 10 * xy[:, 1]
    absent, freq = np.unique(ids[~np.isin(ids, grid.ids)], return_counts=True)
    if len(absent):
        raise Hold(
            f"udim: missing tile {int(absent[0])} (all channels, {freq[0]} faces)"
        )
    index = np.searchsorted(grid.ids, ids)
    cells = np.column_stack((index % grid.cols, index // grid.cols))
    start = cells * grid.cell + grid.pad
    return (
        np.repeat(start, counts, axis=0) + delta.clip(0.0, 1.0) * grid.tile
    ) / grid.size


def pack(paths, grid, fallback):
    """Build one channel in OpenCV storage order. Source UV rows start at bottom."""
    # Some SimReady albedo channels contain a mix of RGB and RGBA tiles.
    alpha = False
    for path in sorted(set(paths.values())):
        with Image.open(path) as im:
            alpha |= "A" in im.getbands() or "transparency" in im.info
    atlas = None
    for tid, path in sorted(paths.items()):
        data = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
        if data is None or data.dtype not in (np.uint8, np.uint16):
            raise Hold(f"udim: unsupported PNG: {path.name}")
        if alpha and data.ndim == 3 and data.shape[2] == 3:
            data = cv2.cvtColor(data, cv2.COLOR_BGR2BGRA)
        if atlas is None:
            atlas = np.empty((*grid.size[::-1], *data.shape[2:]), dtype=data.dtype)
            fill = np.rint(np.clip(fallback, 0.0, 1.0) * np.iinfo(data.dtype).max)
            atlas[:] = (
                fill[0] if data.ndim == 2 else fill[[2, 1, 0, 3][: data.shape[2]]]
            )
        if atlas.dtype != data.dtype or atlas.shape[2:] != data.shape[2:]:
            raise Hold("udim: inconsistent PNG channels or bit depth")
        if data.shape[:2] != (grid.tile, grid.tile):
            data = cv2.resize(
                data, (grid.tile, grid.tile), interpolation=cv2.INTER_LANCZOS4
            )
        row, col = divmod(grid.ids.index(tid), grid.cols)
        y = (grid.rows - row - 1) * grid.cell
        x = col * grid.cell
        atlas[y : y + grid.cell, x : x + grid.cell] = cv2.copyMakeBorder(
            data, grid.pad, grid.pad, grid.pad, grid.pad, cv2.BORDER_REPLICATE
        )
    if atlas is None:
        raise Hold("udim: empty channel")
    return atlas


def _fallback(path):
    name = path.name.lower()
    if "_nor" in name:
        return (0.5, 0.5, 1.0, 1.0)
    if "_orm" in name:
        return (1.0, 0.5, 0.0, 1.0)
    if "_emi" in name:
        return (0.0, 0.0, 0.0, 1.0)
    return (0.5, 0.5, 0.5, 1.0)


def _tiles(path):
    if path.name.count("<UDIM>") != 1 or path.suffix.lower() != ".png":
        raise Hold(f"udim: unsupported pattern {path.name}")
    pattern = re.compile(re.escape(path.name).replace("<UDIM>", r"([1-9]\d{3})"))
    tiles = {
        int(m[1]): p
        for p in sorted(path.parent.iterdir())
        if (m := pattern.fullmatch(p.name))
    }
    if not tiles or any(p.is_symlink() or not p.is_file() for p in tiles.values()):
        raise Hold(f"udim: missing or invalid tiles {path.name}")
    return tiles


def _inputs(material, root, default_uv=None):
    """Collect both Preview and MDL asset fields, keyed by the authored layer site."""
    sites, readers, fallbacks = {}, set(), {}
    for p in Usd.PrimRange(material, Usd.TraverseInstanceProxies()):
        if not p.IsA(UsdShade.Shader):
            continue
        shader = UsdShade.Shader(p)
        sid = shader.GetIdAttr().Get()
        if sid == "UsdPrimvarReader_float2":
            readers.add(shader.GetInput("varname").Get())
        if sid == "UsdTransform2d":
            for field, default in [
                ("scale", (1, 1)),
                ("rotation", 0),
                ("translation", (0, 0)),
            ]:
                arg = shader.GetInput(field)
                if arg and (
                    arg.HasConnectedSource() or not np.array_equal(arg.Get(), default)
                ):
                    raise Hold("udim: transformed UVs")
        for inp in shader.GetInputs():
            if inp.GetTypeName() != Sdf.ValueTypeNames.Asset:
                continue
            asset = inp.Get()
            if not asset or not asset.path:
                continue
            attr = inp.GetAttr()
            if attr.ValueMightBeTimeVarying() or inp.HasConnectedSource():
                raise Hold("udim: nonstatic texture")
            spec = next(s for s in attr.GetPropertyStack() if s.HasDefaultValue())
            layer = Path(spec.layer.realPath)
            path = (layer.parent / asset.path).resolve()
            if not path.is_relative_to(root) or not layer.is_relative_to(root):
                raise Hold("udim: outside source tree")
            sites[layer, spec.path] = path
            if (
                sid == "UsdUVTexture"
                and (fb := shader.GetInput("fallback"))
                and fb.Get() is not None
            ):
                fallbacks[path] = tuple(fb.Get())
    if not readers and default_uv:
        readers.add(default_uv)
    if len(readers) != 1 or not all(readers):
        raise Hold("udim: expected one named UV set")
    return sites, readers.pop(), fallbacks


def _materials(stage, root, default_uv=None):
    materials = {}
    for p in stage.Traverse(Usd.TraverseInstanceProxies()):
        if not p.IsA(UsdShade.Material):
            continue
        if not any(
            "<UDIM>" in a.Get().path
            for s in Usd.PrimRange(p, Usd.TraverseInstanceProxies())
            if s.IsA(UsdShade.Shader)
            for a in UsdShade.Shader(s).GetInputs()
            if a.GetTypeName() == Sdf.ValueTypeNames.Asset and a.Get()
        ):
            continue
        sites, uv, fallbacks = _inputs(p, root, default_uv)
        channels = {
            path: _tiles(path)
            for path in sorted(set(sites.values()))
            if "<UDIM>" in path.name
        }
        ids = set().union(*channels.values())
        # A plain image input in the same material repeats in each UDIM cell.
        for path in sorted(set(sites.values()) - channels.keys()):
            channels[path] = dict.fromkeys(ids, path)
        dimensions = []
        for path in sorted(
            {file for tiles in channels.values() for file in tiles.values()}
        ):
            with Image.open(path) as im:
                if im.format != "PNG":
                    raise Hold("udim: non-PNG input")
                dimensions.extend(im.size)
        grid = layout(ids, max(dimensions))
        materials[p.GetPath()] = (grid, uv, sites, channels, fallbacks)
    if not materials:
        raise Hold("udim: no UDIM materials")
    return materials


def _groups(prim, counts, materials):
    api = UsdShade.MaterialBindingAPI(prim)
    seen = np.zeros(len(counts), bool)
    groups = []
    for subset in api.GetMaterialBindSubsets():
        faces = np.asarray(subset.GetIndicesAttr().Get(), dtype=np.int64)
        if (
            np.any(faces < 0)
            or np.any(faces >= len(counts))
            or seen[faces].any()
            or len(np.unique(faces)) != len(faces)
        ):
            raise Hold("udim: invalid material subsets")
        seen[faces] = True
        groups.append((UsdShade.MaterialBindingAPI(subset), faces))
    groups.append((api, np.flatnonzero(~seen)))
    for binding, faces in groups:
        material = binding.ComputeBoundMaterial()[0]
        if material and len(faces) and (info := materials.get(material.GetPath())):
            yield info[:2], faces


def _clip_triangle(uv):
    """Cut in UV space, carrying barycentrics in the original fan triangle."""
    if (uv < -1e-6).any() or (uv > (10 + 1e-6, 900 + 1e-6)).any():
        raise Hold("udim: invalid UV tile")
    pieces = [list(zip(uv, np.eye(3)))]
    for axis in (0, 1):
        for line in range(
            math.floor(uv[:, axis].min()) + 1, math.ceil(uv[:, axis].max())
        ):
            split = []
            for poly in pieces:
                if (
                    not min(p[axis] for p, _ in poly)
                    < line
                    < max(p[axis] for p, _ in poly)
                ):
                    split.append(poly)
                    continue
                low, high = [], []
                a, wa = poly[-1]
                for b, wb in poly:
                    da, db = a[axis] - line, b[axis] - line
                    if da * db < 0:
                        t = da / (da - db)
                        point = (1 - t) * a + t * b
                        point[axis] = line
                        hit = point, (1 - t) * wa + t * wb
                        low.append(hit)
                        high.append(hit)
                    if db <= 0:
                        low.append((b, wb))
                    if db >= 0:
                        high.append((b, wb))
                    a, wa = b, wb
                split.extend((low, high))
            pieces = split
    return pieces


def _split(mesh, dest, counts, cuts, data):
    """Keep intact faces in order; append clipped polygons with parent-face and corner maps."""
    indices = np.asarray(mesh.GetFaceVertexIndicesAttr().Get())
    points = mesh.GetPointsAttr().Get()
    if (
        indices.size != counts.sum()
        or (indices < 0).any()
        or (indices >= len(points)).any()
    ):
        raise Hold("udim: invalid mesh indices")
    if any(a.GetNumTimeSamples() for a in mesh.GetPrim().GetAttributes()):
        raise Hold("udim: animated seam mesh")
    touched = np.zeros(len(counts), bool)
    touched[list(cuts)] = True
    mask = np.repeat(touched, counts)
    holes = np.asarray(mesh.GetHoleIndicesAttr().Get(), dtype=np.int64)
    if ((holes < 0) | (holes >= len(counts))).any():
        raise Hold("udim: invalid hole indices")
    if touched[holes].any() or any(
        np.isin(indices[mask], attr.Get()).any()
        for attr in (mesh.GetCornerIndicesAttr(), mesh.GetCreaseIndicesAttr())
    ):
        raise Hold("udim: hole, corner or crease on seam")

    # A point may be shared by clipped polygons even when their face-varying
    # values differ. Cache by source vertex weights, not by world position.
    starts = counts.cumsum() - counts
    parents, sizes, corners, weights, new_indices = [], [], [], [], []
    added, new_points = {}, []
    for face, uv in sorted(cuts.items()):
        for j in range(1, len(uv) - 1):
            tri = np.array([0, j, j + 1])
            source = starts[face] + tri
            for poly in _clip_triangle(uv[tri]):
                parents.append(face)
                sizes.append(len(poly))
                for _, w in poly:
                    key = tuple(
                        sorted(
                            (v, round(a, 14)) for v, a in zip(indices[source], w) if a
                        )
                    )
                    if len(key) == 1:
                        index = key[0][0]
                    else:
                        if key not in added:
                            added[key] = len(points) + len(added)
                            new_points.append(len(weights))
                        index = added[key]
                    new_indices.append(index)
                    corners.append(source)
                    weights.append(w)
    parents = np.r_[np.flatnonzero(~touched), parents]
    counts = np.r_[counts[~touched], sizes]
    corners, weights = np.asarray(corners), np.asarray(weights)

    def interpolate(values, mode, normal=False, size=1):
        if mode == "faceVarying":
            n, keep, src, w = len(indices), ~mask, corners, weights
        elif mode in ("vertex", "varying"):
            n, keep = len(points), slice(None)
            src, w = indices[corners[new_points]], weights[new_points]
        else:
            raise Hold("udim: unsupported seam interpolation")
        if len(values) != n * size or values.dtype.kind != "f":
            raise Hold("udim: unsupported seam primvar")
        grouped = values.reshape(n, size, -1)
        blend = np.einsum("ij,ijkl->ikl", w, grouped[src])
        if normal:
            new = np.count_nonzero(w, axis=1) > 1
            length = np.linalg.norm(blend[new], axis=-1, keepdims=True)
            if not np.all(length > 0):
                raise Hold("udim: undefined seam normal")
            blend[new] /= length
        result = np.concatenate((grouped[keep], blend.astype(values.dtype)))
        return result.reshape((-1, *values.shape[1:]))

    def transfer(value, mode, normal=False, size=1):
        if mode == "uniform":
            if len(value) != len(touched) * size:
                raise Hold("udim: inconsistent uniform count")
            return type(value)(
                [value[int(f) * size + j] for f in parents for j in range(size)]
            )
        a = interpolate(np.asarray(value), mode, normal, size)
        return type(value).FromNumpy(np.ascontiguousarray(a))

    out = UsdGeom.Mesh(dest.GetPrim())
    out.CreateFaceVertexCountsAttr(Vt.IntArray.FromNumpy(counts.astype(np.int32)))
    out.CreateFaceVertexIndicesAttr(
        Vt.IntArray.FromNumpy(np.r_[indices[~mask], new_indices].astype(np.int32))
    )
    out.CreatePointsAttr(transfer(points, "vertex"))
    if len(holes):
        out.CreateHoleIndicesAttr(
            Vt.IntArray.FromNumpy(
                np.flatnonzero(np.isin(parents, holes)).astype(np.int32)
            )
        )
    for attr, mode in [
        (mesh.GetNormalsAttr(), mesh.GetNormalsInterpolation()),
        (mesh.GetVelocitiesAttr(), "vertex"),
        (mesh.GetAccelerationsAttr(), "vertex"),
    ]:
        if attr.HasValue() and mode != "constant":
            values = transfer(attr.Get(), mode, attr.GetName() == "normals")
            dest.GetPrim().CreateAttribute(
                attr.GetName(), attr.GetTypeName(), custom=False
            ).Set(values)
    for pv in UsdGeom.PrimvarsAPI(mesh).GetPrimvarsWithValues():
        name, mode = pv.GetPrimvarName(), pv.GetInterpolation()
        if name in data or mode == "constant":
            continue
        if not pv.GetTypeName().isArray or pv.GetUnauthoredValuesIndex() >= 0:
            raise Hold("udim: unsupported seam primvar")
        normal = pv.GetTypeName().role == Sdf.ValueRoleNames.Normal
        values = transfer(pv.ComputeFlattened(), mode, normal, pv.GetElementSize())
        field = dest.CreatePrimvar(name, pv.GetTypeName(), mode)
        field.BlockIndices()
        field.Set(values)
    for name, (pv, values) in data.items():
        data[name] = pv, interpolate(values, "faceVarying")
    for subset in UsdGeom.Subset.GetAllGeomSubsets(mesh):
        attr = subset.GetIndicesAttr()
        if subset.GetElementTypeAttr().Get() != "face" or attr.GetNumTimeSamples():
            raise Hold("udim: unsupported seam subset")
        original = np.asarray(attr.Get(), dtype=np.int64)
        if ((original < 0) | (original >= len(touched))).any():
            raise Hold("udim: invalid seam subset")
        faces = np.flatnonzero(np.isin(parents, original))
        prim = dest.GetPrim().GetStage().OverridePrim(subset.GetPath())
        UsdGeom.Subset(prim).CreateIndicesAttr(
            Vt.IntArray.FromNumpy(faces.astype(np.int32))
        )
    return counts, parents, len(sizes)


def _overrides(stage, materials, wrapper):
    """Override UVs, splitting only faces that actually cross tile boundaries."""
    count = split = new_faces = 0
    for p in stage.Traverse(Usd.TraverseInstanceProxies()):
        if not p.IsA(UsdGeom.Mesh):
            continue
        mesh = UsdGeom.Mesh(p)
        counts = np.asarray(mesh.GetFaceVertexCountsAttr().Get())
        data, cuts, groups = {}, {}, []
        for (grid, name), faces in _groups(p, counts, materials):
            if name not in data:
                pv = UsdGeom.PrimvarsAPI(p).FindPrimvarWithInheritance(name)
                if not pv or pv.ValueMightBeTimeVarying():
                    raise Hold("udim: missing or animated primvar")
                uv = np.asarray(pv.ComputeFlattened())
                if pv.GetInterpolation() in ("vertex", "varying"):
                    uv = uv[np.asarray(mesh.GetFaceVertexIndicesAttr().Get())]
                elif pv.GetInterpolation() != "faceVarying":
                    raise Hold("udim: unsupported interpolation")
                if uv.shape != (counts.sum(), 2):
                    raise Hold("udim: inconsistent UV count")
                data[name] = pv, uv.copy()
            values = data[name][1]
            select = np.zeros(len(counts), bool)
            select[faces] = True
            corners = np.repeat(select, counts)
            groups.append((grid, name, select))
            _, _, crossing = _face_tiles(values[corners], counts[select])
            if crossing.any():
                starts = counts.cumsum() - counts
                for face in np.flatnonzero(select)[crossing]:
                    cuts[face] = values[
                        starts[face] : starts[face] + counts[face]
                    ].astype(float)

        if not data:
            continue
        for path in p.GetPath().GetPrefixes():
            if stage.GetPrimAtPath(path).IsInstance():
                wrapper.OverridePrim(path).SetInstanceable(False)
        dest = UsdGeom.PrimvarsAPI(wrapper.OverridePrim(p.GetPath()))
        if cuts:
            counts, parents, added = _split(mesh, dest, counts, cuts, data)
            split += len(cuts)
            new_faces += added
        for grid, name, select in groups:
            if cuts:
                select = select[parents]
            corners = np.repeat(select, counts)
            values = data[name][1]
            values[corners] = remap(values[corners], counts[select], grid)
        for name, (pv, values) in data.items():
            out = dest.CreatePrimvar(name, pv.GetTypeName(), "faceVarying")
            out.BlockIndices()
            arrays = {
                np.dtype(t): cls
                for t, cls in ((np.float32, Vt.Vec2fArray), (np.float64, Vt.Vec2dArray))
            }
            if values.dtype not in arrays:
                raise Hold("udim: unsupported UV precision")
            out.Set(arrays[values.dtype].FromNumpy(np.ascontiguousarray(values)))
        count += 1
    if not count:
        raise Hold("udim: no bound meshes")
    return count, split, new_faces


def _encode(args):
    target, tiles, grid, fallback = args
    pixels = pack(tiles, grid, fallback)
    if not cv2.imwrite(str(target), pixels, [cv2.IMWRITE_PNG_COMPRESSION, 9]):
        raise OSError(f"Could not encode {target.name}")


def _write_maps(materials, dest, workers):
    maps = dest / "textures/udim_atlas"
    maps.mkdir(parents=True)
    files, changes, tasks = {}, {}, {}
    for mat, (grid, _, sites, channels, fallbacks) in sorted(materials.items()):
        targets = {}
        for index, (path, tiles) in enumerate(channels.items()):
            fallback = fallbacks.get(path, _fallback(path))
            key = (grid, tuple(sorted(tiles.items())), fallback)
            if key not in files:
                channel = (
                    re.sub(r"[^a-zA-Z0-9_]", "", path.stem.replace("<UDIM>", ""))
                    .strip("_")
                    .split("_")[-1]
                )
                target = maps / f"{mat.name}_{index}_{channel}.png"
                if target in tasks:
                    raise Hold("udim: atlas path collision")
                tasks[target] = (target, tiles, grid, fallback)
                files[key] = target
            targets[path] = files[key]
        for (layer, prop), path in sites.items():
            site = changes.setdefault(layer, {})
            if site.setdefault(prop, targets[path]) != targets[path]:
                raise Hold("udim: inconsistent instance material")
    # Only independent channels run concurrently. No USD object crosses threads.
    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(_encode, tasks.values()))
    return changes


def build(source, entry, dest, *, workers=1, default_uv=None):
    """Create the derivatives for a screened source, leaving all other layers pinned.

    The caller supplies the package-relative USD entry point and a new, empty
    derivative directory. Include udim.usdc as the strongest visual sublayer
    (it in turn includes the original entry), plus `modified` as intake files.
    """
    if not 1 <= workers <= 4:
        raise ValueError("Use one to four atlas workers")
    source, dest = Path(source).resolve(), Path(dest).resolve()
    if (
        dest.is_relative_to(source)
        or dest.exists()
        or Path(entry).is_absolute()
        or ".." in Path(entry).parts
        or not (source / entry).resolve().is_relative_to(source)
    ):
        raise ValueError(
            "Need a package-relative entry and a fresh destination outside source"
        )
    stage = Usd.Stage.Open(str(source / entry))
    if stage.GetCompositionErrors() or not stage.GetDefaultPrim():
        raise Hold("udim: incomplete USD composition")
    materials = _materials(stage, source, default_uv)
    wrapper = Usd.Stage.CreateInMemory()
    wrapper.SetDefaultPrim(wrapper.OverridePrim(stage.GetDefaultPrim().GetPath()))
    UsdGeom.SetStageUpAxis(wrapper, UsdGeom.GetStageUpAxis(stage))
    UsdGeom.SetStageMetersPerUnit(wrapper, UsdGeom.GetStageMetersPerUnit(stage))
    count, split, new_faces = _overrides(stage, materials, wrapper)
    changes = _write_maps(materials, dest, workers)
    modified = []
    for original, edits in sorted(changes.items()):
        # A shader override alone would leave literal <UDIM> references in
        # the package's transitive closure. Rewrite the authored layer sites.
        path = dest / original.relative_to(source)
        path.parent.mkdir(parents=True, exist_ok=True)
        layer = Sdf.Layer.CreateAnonymous()
        layer.TransferContent(Sdf.Layer.FindOrOpen(str(original)))
        for key, target in edits.items():
            layer.GetAttributeAtPath(key).default = Sdf.AssetPath(
                os.path.relpath(target, path.parent)
            )
        if not layer.Export(str(path)):
            raise OSError(f"Could not export {path.name}")
        if any(
            "<UDIM>" in ref
            for refs in UsdUtils.ExtractExternalReferences(str(path))
            for ref in refs
        ):
            raise Hold("udim: unresolved texture in modified layer")
        modified.append(f"{path.name} modified: UDIM paths → atlas")
    layer = wrapper.GetRootLayer()
    # Set the final relative path on an uncomposed layer (the external files
    # have not yet been materialized beside these derivatives).
    final = Sdf.Layer.CreateAnonymous()
    final.TransferContent(layer)
    final.subLayerPaths = ["./" + Path(entry).as_posix()]
    if not final.Export(str(dest / "udim.usdc")):
        raise OSError("Could not export UDIM wrapper")
    for grid in sorted({m[0] for m in materials.values()}):
        w, h = grid.size
        unit = "tile" if len(grid.ids) == 1 else "tiles"
        text = f"UDIM textures ({len(grid.ids)} {unit}) packed into a single {w}×{h} atlas per channel, UVs remapped"
        if grid.scale < 1:
            text += f"; tiles downscaled ×{grid.scale:g}"
        modified.append(text)
    if split:
        unit = "face" if split == 1 else "faces"
        modified.append(
            f"UDIM: {split} {unit} crossing tile boundaries split along the tile edges ({new_faces} new faces)"
        )
    return {
        "entry": "udim.usdc",
        "meshes": count,
        "attribution": ". ".join(modified) + ".",
        "modified": sorted(
            p.relative_to(dest).as_posix() for p in dest.rglob("*") if p.is_file()
        ),
    }
