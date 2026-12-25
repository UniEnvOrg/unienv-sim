"""Refit selected, already materialized SimReady trees into a separate review directory.

No resolution, downloads, in-place edits, package locks or publishing. The three
output files are overrides, not a verified package. See library/objects/simready.
"""

import argparse
import json
import re
import shutil
import sys
import time
import tomllib
from dataclasses import asdict, dataclass
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from pxr import Usd, UsdGeom, UsdPhysics, UsdShade
from unienv_sim.assets import collider_fit
from unienv_sim.assets._collider_measure import hull_mesh, ray_scene
from unienv_sim.assets.importers.usd import USDImporter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from library.objects.simready.build_collision import _collision_layer

FILES = ("asset.usda", "collision.usda", "package.toml")
# Match the generator's complete over, never arbitrary text inside it.
OVER = re.compile(r"""(?m)^(?P<i> +)over "hull_(?P<index>\d{2,})" \(
(?P=i)    prepend apiSchemas = \["MaterialBindingAPI"\]
(?P=i)\)
(?P=i)\{
(?P=i)    rel material:binding:physics = <(?P<material>/[\w/]+)>
(?P=i)\}""")


SCOPE = re.compile(r"""(?m)^(?P<i> +)def Scope "CollisionPieces" \(
(?P=i)    prepend references = @\./collision\.usda@</CollisionPieces>
(?P=i)\)
(?P=i)\{
(?P<bindings>[\s\S]*?)^(?P=i)\}$""")


def _bindings(text):
    scope = SCOPE.search(text)
    if scope is None or text.count('def Scope "CollisionPieces"') != 1:
        raise ValueError("Unrecognised hull binding scope")
    begin, end = scope.span("bindings")
    blocks = list(OVER.finditer(text))
    expected = "\n\n".join(m[0] for m in blocks) + ("\n" if blocks else "")
    if (
        len(blocks) != text.count('over "hull_')
        or scope["bindings"] != expected
        or any(
            m["index"] != f"{i:02d}" or m["i"] != scope["i"] + "    " for i, m in enumerate(blocks)
        )
    ):
        raise ValueError("Unrecognised hull binding overs")
    return text[:begin], blocks, text[end:]


def _rebind(text, materials):
    before, blocks, after = _bindings(text)
    if not blocks and all(m is None for m in materials):
        return text
    template = {m["material"]: m[0] for m in blocks}
    result = (
        before
        + "\n\n".join(
            re.sub('"hull_[0-9]+"', f'"hull_{i:02d}"', template[material])
            for i, material in enumerate(materials)
        )
        + "\n"
        + after
    )
    left, _, right = _bindings(result)
    if (left, right) != (before, after):
        raise ValueError("Asset changed outside generated bindings")
    return result


def _material(prim):
    binding, rel = UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial("physics")
    if binding:
        return str(binding.GetPath())
    if rel or prim.GetRelationship("material:binding:physics"):
        raise ValueError(f"Unresolved physics binding at {prim.GetPath()}")
    return None


def _stage(path):
    stage = Usd.Stage.Open(str(path))
    if stage.GetCompositionErrors() or UsdGeom.GetStageMetersPerUnit(stage) != 1:
        raise ValueError("Expected a complete materialized USD stage in metres")
    return stage


def _colliders(stage):
    prims = list(Usd.PrimRange.Stage(stage, Usd.TraverseInstanceProxies()))
    return [
        p
        for p in prims
        if p.HasAPI(UsdPhysics.CollisionAPI) and p.GetAttribute("physics:collisionEnabled").Get()
    ]


def _verify(stage, asset, materials):
    _, blocks, _ = _bindings(asset)
    colliders = _colliders(stage)
    if len(colliders) != len(materials) or not colliders:
        raise ValueError("Hull count differs from bindings")
    if blocks:
        if [b["material"] for b in blocks] != materials:
            raise ValueError("Physics binding overs differ from owners")
    elif any(materials):
        raise ValueError("Empty binding scope requires unbound hulls")
    for i, (prim, expected) in enumerate(zip(colliders, materials)):
        if (
            not prim.IsA(UsdGeom.Mesh)
            or prim.GetName() != f"hull_{i:02d}"
            or prim.GetParent().GetName() != "CollisionPieces"
            or _material(prim) != expected
        ):
            raise ValueError(f"Hull or material mismatch at {prim.GetPath()}")


def _group(meshes, materials, points, bindings):
    """Match by physics binding; only break ties with decisive geometric evidence."""
    groups = [[] for _ in meshes]
    previous = 0
    scenes = [ray_scene(mesh) for mesh in meshes] if len(meshes) > 1 else []
    for hull, binding in zip(points, bindings):
        candidates = [j for j, m in enumerate(materials) if m == binding]
        if not candidates:
            raise ValueError("No owner for physics binding")
        owner = candidates[0]
        if len(candidates) > 1:
            ranks = sorted(
                (
                    float(scenes[j].compute_distance(hull.astype("f"), nthreads=1).numpy().mean()),
                    j,
                )
                for j in candidates
            )
            if ranks[1][0] <= 1.2 * ranks[0][0]:
                raise ValueError("Ambiguous hull owner")
            owner = ranks[0][1]
        if owner < previous:
            raise ValueError("Piece order inconsistent with part order")
        groups[owner].append(hull)
        previous = owner
    if not all(groups):
        raise ValueError("An owner has no shipped hull")
    return groups


@dataclass
class Inputs:
    meshes: list
    materials: list
    groups: list
    body: collider_fit.MassProperties
    recipe: dict


def _load(src, asset, generated):
    import trimesh

    _bindings(asset)
    stage = _stage(src / "asset.usda")
    cache = UsdGeom.XformCache()
    nodes = list(Usd.PrimRange.Stage(stage, Usd.TraverseInstanceProxies()))
    (body,) = [
        p
        for p in nodes
        if p.HasAPI(UsdPhysics.RigidBodyAPI) and p.GetAttribute("physics:rigidBodyEnabled").Get()
    ]
    world = np.array(cache.GetLocalToWorldTransform(body))
    if not np.allclose(world[:3, :3].T @ world[:3, :3], np.eye(3), atol=1e-6):
        raise ValueError("Scaled body frame")

    def local(prim):
        transform = np.asarray(cache.GetLocalToWorldTransform(prim)) @ np.linalg.inv(world)
        transform[np.abs(transform) < 1e-15] = 0
        return transform

    (sublayer,) = stage.GetRootLayer().subLayerPaths
    path = (src / sublayer).resolve()
    if src not in path.parents:
        raise ValueError("Non-local source layer")
    links = USDImporter().load(path).ir.links
    sources = {
        shape.source.element_path: shape.geometry
        for link in links
        for shape in (link.visuals if len(link.visuals) == 1 else link.collisions)
    }
    meshes = []
    materials = []
    for prim in nodes:
        if (
            not prim.IsA(UsdGeom.Mesh)
            or str(prim.GetPath()).startswith("/RootNode/Grasp/")
            or UsdGeom.Imageable(prim).ComputeVisibility() == "invisible"
        ):
            continue
        model = sources.get(str(prim.GetPath()))
        if model is None:
            raise ValueError(f"No source mesh for {prim.GetPath()}")
        mesh = trimesh.Trimesh(model.vertices, model.faces, process=True, validate=True)
        mesh.apply_transform(local(prim).T)
        meshes.append(mesh)
        materials.append(_material(prim))
    colliders = _colliders(stage)
    bindings = list(map(_material, colliders))
    # Never invent friction. Legacy packages may have exactly one unbound owner.
    if None in materials and materials != [None]:
        raise ValueError("Default material requires one unbound owner")
    _verify(stage, asset, bindings)
    if any(not np.allclose(local(p), np.eye(4), rtol=0, atol=1e-12) for p in colliders):
        raise ValueError("Unexpected local hull transform")
    points = [np.array(p.GetAttribute("points").Get(), float) for p in colliders]
    groups = _group(meshes, materials, points, bindings)

    def field(key):
        (value,) = re.findall(r"physics:" + key + r" = ([^\n]+)", asset)
        return np.fromstring(value.strip("()"), sep=",")

    foot = generated.get("support_foot", "")
    if foot and not foot.startswith("balanced-v1:"):
        raise ValueError("Unknown support foot adjustment")
    mass = collider_fit.MassProperties(
        field("mass").item(),
        field("centerOfMass"),
        field("diagonalInertia"),
        field("principalAxes"),
        world[:3, :3].T,
        bool(foot),
        upright=not body.GetAttribute("physics:kinematicEnabled").Get()
        and not any(p.IsA(UsdPhysics.Joint) for p in nodes),
    )
    recipe = generated.get("params", generated.get("source_params", {}))
    return Inputs(meshes, materials, groups, mass, recipe)


def _recipe(text, result):
    old = tomllib.loads(text)
    major, minor, patch = old["version"].split(".")
    text = text.replace(
        f'version = "{old["version"]}"',
        f'version = "{major}.{minor}.{int(patch) + 1}"',
        1,
    )
    prefix, physics = text.split("[attribution.physics]\n")
    physics, tail = physics.split("[attribution.physics.generated]\n")
    generated_text, section, suffix = tail.partition("\n[")
    # Preserve the original inline table, not a JSON round-trip or this
    # trial's options: a later refit must be able to repeat rung C.
    generated_text = re.sub(r"^params = ", "source_params = ", generated_text, flags=re.MULTILINE)
    tail = re.sub(
        r"^(tool|version|rung|coacd_version|options|missing_mm|excess_mm|gap_mm|pieces|residual) = .+(?:\n|$)",
        "",
        generated_text,
        flags=re.MULTILINE,
    )
    tail += section + suffix
    physics = re.sub(
        r"^collision = .+$",
        'collision = "Convex pieces fitted per owner to the original body-frame visual; physics bindings preserved."',
        physics,
        flags=re.MULTILINE,
    )
    chosen = result.chosen
    q = result.quality
    options = json.dumps(chosen.options, sort_keys=True, separators=(",", ":"))
    generated = {
        "tool": "UniEnv collider_fit",
        "version": "1",
        "rung": result.rung,
        "coacd_version": version("coacd"),
        "options": options,
        "missing_mm": q.missing,
        "excess_mm": q.excess,
        "gap_mm": q.gap,
        "pieces": q.pieces,
    }
    if chosen.status != "target":
        generated["residual"] = f"{chosen.status}: worst surface error {q.worst:.3f} mm"
    lines = "".join(f"{k} = {json.dumps(v)}\n" for k, v in generated.items())
    updated = (
        prefix
        + "[attribution.physics]\n"
        + physics
        + "[attribution.physics.generated]\n"
        + lines
        + tail
    )
    parsed = tomllib.loads(updated)
    if parsed.pop("version") == old.pop("version"):
        raise ValueError("Unrecognised package version")
    source = old["attribution"]["physics"]["generated"]
    if parsed["attribution"]["physics"]["generated"].get("source_params") != source.get(
        "params", source.get("source_params")
    ):
        raise ValueError("Could not preserve the source recipe")
    for spec in (old, parsed):
        physics = spec["attribution"]["physics"]
        del physics["collision"], physics["generated"]
    if parsed != old:
        raise ValueError("Metadata changed outside physics attribution")
    return updated


def _side_layers(src):
    # UV-remapped recipes compose a sibling layer rather than the raw visual.
    return [src / name for name in ("udim.usdc", "uv2.usdc") if (src / name).is_file()]


def _write(src, dest, inputs, result, asset, recipe):
    materials = [m for m, group in zip(inputs.materials, result.pieces) for _ in group]
    updated = _rebind(asset, materials)
    if dest.parent.is_symlink() or dest.is_symlink():
        raise ValueError("Expected an ordinary output directory")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=dest.parent) as folder:
        tmp = Path(folder)
        (tmp / "asset.usda").write_bytes(updated.encode())
        (tmp / "package.toml").write_text(_recipe(recipe, result))
        hulls = [hull_mesh(points)[0] for group in result.pieces for points in group]
        layer = _collision_layer(src.name, hulls)
        if not layer.GetRootLayer().Export(str(tmp / "collision.usda")):
            raise ValueError("USD export failed")
        shutil.copytree(src / "simready_usd", tmp / "simready_usd")
        for layer in _side_layers(src):
            shutil.copyfile(layer, tmp / layer.name)
        _verify(_stage(tmp / "asset.usda"), updated, materials)
        dest.mkdir(exist_ok=True)
        for name in FILES:
            (tmp / name).replace(dest / name)


def _sheet(dest, inputs, result):
    import trimesh
    from PIL import Image, ImageDraw

    mesh = trimesh.util.concatenate(inputs.meshes)
    view = np.array([1.0, -2.0, 1.4])
    view /= np.linalg.norm(view)
    right = np.cross([0, 0, 1], view)
    right /= np.linalg.norm(right)
    up = np.cross(view, right)
    y, x = np.mgrid[-160:160, -160:160]
    origins = mesh.bounds.mean(0) + mesh.scale * (
        view + (x[..., None] * right - y[..., None] * up) / 290
    )
    rays = np.concatenate([origins, np.broadcast_to(-view, origins.shape)], axis=-1).astype("f")
    sheet = Image.new("RGB", (960, 350), "white")
    draw = ImageDraw.Draw(sheet)
    for i, (label, groups) in enumerate(
        [
            ("Visual", None),
            ("Shipped", inputs.groups),
            (result.rung + " " + result.chosen.status, result.pieces),
        ]
    ):
        model = (
            mesh
            if groups is None
            else trimesh.util.concatenate([hull_mesh(p)[0] for group in groups for p in group])
        )
        hits = ray_scene(model).cast_rays(rays, nthreads=1)
        shade = np.clip(
            hits["primitive_normals"].numpy() @ (0.6 * view + 0.5 * up - 0.35 * right),
            0,
            1,
        )
        rgb = (0.3 + 0.7 * shade[..., None]) * np.array([81, 161, 203])
        rgb[~np.isfinite(hits["t_hit"].numpy())] = 245
        sheet.paste(Image.fromarray(rgb.astype("uint8")), (320 * i, 30))
        draw.text((320 * i + 8, 6), label, fill="black", font_size=16)
    sheet.save(dest)


def _input_key(src):
    """Only resume outputs of this recipe, fitter implementation and CoACD version."""
    module = Path(collider_fit.__file__)
    files = [module, *sorted(module.parent.glob("_collider_*.py")), Path(__file__)]
    files.extend(src / name for name in FILES)
    files.extend(_side_layers(src))
    key = sha256(version("coacd").encode())
    for path in files:
        key.update(path.name.encode())
        key.update(sha256(path.read_bytes()).digest())
    return key.hexdigest()


def refit(src, out, *, seconds=600, sheet=False):
    src = src.resolve()
    out = out.resolve()
    if not np.isfinite(seconds) or seconds <= 0:
        raise ValueError("Time limit must be finite and positive")
    if (
        src == out
        or src in out.parents
        or out in src.parents
        or out == ROOT / "library"
        or ROOT / "library" in out.parents
    ):
        raise ValueError("Use a separate output directory outside the library")
    out.mkdir(exist_ok=True, parents=True)
    start = time.monotonic()
    name = src.name
    record = out / f"{name}.json"
    image = out / f"{name}.png"
    if record.with_suffix(".tmp").is_symlink() or image.is_symlink():
        raise ValueError("Refusing to overwrite a symlink")
    key = _input_key(src)
    if record.exists():
        saved = json.loads(record.read_text())
        if saved["input"] != key or saved.get("seconds_per_attempt", 600) != seconds:
            raise ValueError("Changed recipe, fitter or time limit; use a new output directory")
        if "folder" in saved:
            folder = (out / saved["folder"]).resolve()
            if not folder.is_relative_to(out) or any(not (folder / f).is_file() for f in FILES):
                raise ValueError("Incomplete refit; use a new output directory")
        if not sheet or image.exists():
            return saved
    asset = (src / "asset.usda").read_bytes().decode()
    recipe = (src / "package.toml").read_bytes().decode()
    source = tomllib.loads(recipe)
    if source["id"] != f"objects/simready/{name}":
        raise ValueError("Unexpected package id")
    data = {"id": source["id"], "input": key, "seconds_per_attempt": seconds}
    try:
        physics = source.get("attribution", {}).get("physics", {})
        if "collision" not in physics or "generated" not in physics:
            raise ValueError("Missing generated physics attribution")
        inputs = _load(src, asset, physics["generated"])
        inputs.body.upright &= (
            source.get("kind") == "object" and source.get("frame", {}).get("up") == "+z"
        )
        if inputs.materials == [None]:
            data["default_material"] = True
        parts = [collider_fit.Part(mesh, inputs.recipe) for mesh in inputs.meshes]
        result = collider_fit.fit(
            parts, shipped=inputs.groups, mass_properties=inputs.body, seconds=seconds
        )
        data.update(
            rung=result.rung,
            status=result.chosen.status,
            trials=[asdict(t) for t in result.trials],
        )
        if result.rung != "A":
            category = "review" if result.chosen.status == "improved, above limit" else "pass"
            _write(src, out / category / name, inputs, result, asset, recipe)
            data["folder"] = f"{category}/{name}"
        if sheet:
            _sheet(image, inputs, result)
    except ValueError as error:
        data.update(status="skipped", reason=str(error))
    data["seconds"] = time.monotonic() - start
    temp = record.with_suffix(".tmp")
    temp.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")
    temp.replace(record)
    return json.loads(record.read_text())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ids", nargs="+")
    parser.add_argument(
        "--source",
        type=Path,
        required=True,
        help="Materialized SimReady package parent",
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--sheet", action="store_true")
    parser.add_argument("--seconds", type=float, default=600, help="Seconds per generation attempt")
    args = parser.parse_args()
    out = args.output.resolve()
    root = args.source.resolve()
    if root == out or root in out.parents:
        parser.error("Output must be outside source")
    for package in args.ids:
        name = package.removeprefix("objects/simready/")
        if not re.fullmatch("[a-z0-9_]+", name):
            parser.error(f"Invalid SimReady id: {package}")
        info = refit(root / name, out, seconds=args.seconds, sheet=args.sheet)
        print(
            name,
            info["status"],
            info.get("reason", info.get("rung")),
            round(info["seconds"], 2),
            flush=True,
        )


if __name__ == "__main__":
    main()
