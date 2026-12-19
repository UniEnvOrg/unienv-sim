"""Build package-local physics layers from materialized NVIDIA USD dependencies.

Run from the checkout with the asset importer, usd-core, SciPy, trimesh and
CoACD installed. The authored USD trees must come from the revision-pinned
pilot packages; this script never fetches, copies or flattens render assets.
"""

import argparse
import json
import re
import tomllib
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path

import numpy as np
import trimesh
from pxr import Gf, Sdf, Usd, UsdGeom, UsdPhysics, UsdShade, Vt
from scipy.spatial import ConvexHull
from scipy.spatial.transform import Rotation
from unienv_sim.assets import support_foot
from unienv_sim.assets.convert import AssetError
from unienv_sim.assets.importers.usd import USDImporter

ASSETS = {
    "box_cardboard_a01": ("sm_box_cardboard_a01_01.usd", 1.0),
    "dishware_bowl_a01": ("sm_dishware_bowl_a01_01.usda", 0.260),
    "dishware_mug_a01": ("sm_dishware_mug_a01_01.usda", 0.1),
}
COACD_VERSION = "1.0.14"
COACD = {
    "threshold": 0.07,
    "max_convex_hull": 28,
    "preprocess_mode": "off",
    "resolution": 3000,
    "decimate": True,
    "max_ch_vertex": 48,
    "seed": 20261209,
}
BOX_VERTICES = 30


def _simplified_hull(points):
    # Greedily add the source vertex furthest outside the current hull. The
    # first six support points fix the original AABB; no fit changes the datum.
    selected = sorted(set(np.argmax(points, axis=0)) | set(np.argmin(points, axis=0)))
    while len(selected) < BOX_VERTICES:
        planes = ConvexHull(points[selected]).equations
        d = np.max(points @ planes[:, :3].T + planes[:, 3], axis=1)
        i = int(np.argmax(d))
        if d[i] < 1e-9:
            break
        selected.append(i)
    return trimesh.Trimesh(vertices=points[selected], faces=[]).convex_hull


def _pieces(fit, name, surface):
    if fit == "hull":
        return [_simplified_hull(surface.vertices)]
    import coacd

    if version("coacd") != COACD_VERSION:
        raise ValueError(
            f"Expected coacd {COACD_VERSION}; record any tool/version change before regenerating"
        )
    coacd.set_log_level("warn")
    fitted = coacd.run_coacd(
        coacd.Mesh(
            np.asarray(surface.vertices), np.asarray(surface.faces, dtype=np.int32)
        ),
        **COACD,
    )
    pieces = [
        trimesh.Trimesh(np.asarray(v, dtype=np.float32), f, process=False)
        for v, f in fitted
    ]
    if not pieces or any(
        not p.is_volume or len(p.vertices) > COACD["max_ch_vertex"] for p in pieces
    ):
        raise ValueError(
            f"{name}: CoACD returned a degenerate piece or exceeded the vertex budget"
        )
    # Canonical piece order (body-local centres in SI), not the search order.
    return sorted(pieces, key=lambda p: tuple(p.center_mass))


def _generated_diagonal_inertia(moments):
    """Encode a generated physical diagonal in USD's float3 representation."""
    moments = np.asarray(moments, dtype=np.float64)
    i, j, k = np.argsort(moments)
    if (not np.isfinite(moments).all() or moments[i] <= 0
            or moments[k] - moments[j] > moments[i]):
        raise Skip("mass_review", "generated principal moments do not form a physical inertia")

    with np.errstate(over="ignore", under="ignore"):
        rounded = moments.astype(np.float32)
    if not np.isfinite(rounded).all() or rounded[i] <= 0:
        raise Skip("mass_review", "generated principal moments are out of range for USD float3")

    # Thin solids can have a triangle margin smaller than a float32 ULP.
    # If independent rounding crosses the boundary, round only the largest
    # moment down to the closest representable value <= the rounded pair sum.
    # Compare after widening: a float32 sum could hide the violation.
    a, b, c = map(float, rounded[[i, j, k]])
    if c - b > a:
        limit = np.float32(a + b)
        # Compare by subtraction here too, including at very disparate scales.
        if float(limit) - b > a:
            limit = np.nextafter(limit, np.float32(0))
        rounded[k] = limit
    return Gf.Vec3f(*map(float, rounded))


def _shell_inertia(surface, mass):
    """Integrate uniform area density exactly over the triangles, about their COM."""
    areas = surface.area_faces
    if not (np.isfinite(areas).all() and areas.sum() > 0):
        raise Skip("mass_review", "invalid shell area")
    center = np.average(surface.triangles_center, weights=areas, axis=0)
    triangles = surface.triangles - center
    # On a uniform triangle E[b_i b_j] = (1 + delta_ij) / 12 for
    # barycentric coordinates b. Convert the second moment to inertia.
    sums = triangles.sum(axis=1)
    second = np.einsum("n,nij,nik->jk", areas, triangles, triangles)
    second += np.einsum("n,nj,nk->jk", areas, sums, sums)
    second *= mass / (12 * areas.sum())
    return center, np.eye(3) * np.trace(second) - second


def _mass(model, raw_mesh, surface, target_mass, *, inertia="volume", about=None):
    identity = Gf.Quatf(1, Gf.Vec3f(0))
    if model == "authored":
        # The scan is a closed box with no authored material thickness. Use
        # the upstream collider mass model instead of integrating a solid block.
        original = UsdPhysics.MassAPI(raw_mesh)
        mass = original.GetMassAttr().Get()
        required = (
            original.GetMassAttr(),
            original.GetDiagonalInertiaAttr(),
            original.GetCenterOfMassAttr(),
        )
        if not mass or any(not attr.HasAuthoredValueOpinion() for attr in required):
            raise Skip(
                "mass_review", "source collision mesh lacks explicit mass/COM/inertia"
            )
        return (
            target_mass,
            original.GetCenterOfMassAttr().Get(),
            original.GetDiagonalInertiaAttr().Get() * (target_mass / mass),
            original.GetPrincipalAxesAttr().Get(),
        )
    if inertia == "shell":
        center, tensor = _shell_inertia(surface, target_mass)
    elif inertia == "volume":
        properties = surface.mass_properties
        center = properties.center_mass
        tensor = properties.inertia * (target_mass / properties.mass)
    else:
        raise Skip("mass_review", f"unknown inertia model {inertia}")
    if about is not None:
        # Mass-only revisions must preserve the authored COM.
        offset = center - np.asarray(about)
        tensor += target_mass * (np.eye(3) * (offset @ offset) - np.outer(offset, offset))
        center = about
    if model == "axisymmetric-volume":
        in_plane = 0.5 * (tensor[0, 0] + tensor[1, 1])
        return (
            target_mass,
            Gf.Vec3f(0, 0, center[2]),
            _generated_diagonal_inertia((in_plane, in_plane, tensor[2, 2])),
            identity,
        )
    return _principal_mass(target_mass, center, tensor)


def _principal_mass(target_mass, center, tensor):
    diagonal, axes = np.linalg.eigh(tensor)
    for i in range(3):
        if axes[np.argmax(np.abs(axes[:, i])), i] < 0:
            axes[:, i] *= -1
    if np.linalg.det(axes) < 0:
        axes[:, 2] *= -1
    x, y, z, w = Rotation.from_matrix(axes).as_quat(canonical=True)
    return (
        target_mass,
        Gf.Vec3f(*center),
        _generated_diagonal_inertia(diagonal),
        Gf.Quatf(w, Gf.Vec3f(x, y, z)),
    )


def _collision_layer(name, pieces):
    stage = Usd.Stage.CreateInMemory()
    root = UsdGeom.Scope.Define(stage, "/CollisionPieces")
    root.MakeInvisible()
    stage.SetDefaultPrim(root.GetPrim())
    for i, hull in enumerate(pieces):
        mesh = UsdGeom.Mesh.Define(stage, f"/CollisionPieces/hull_{i:02d}")
        mesh.CreatePointsAttr(
            Vt.Vec3fArray.FromNumpy(np.asarray(hull.vertices, dtype=np.float32))
        )
        mesh.CreateFaceVertexCountsAttr(Vt.IntArray([3] * len(hull.faces)))
        mesh.CreateFaceVertexIndicesAttr(
            Vt.IntArray.FromNumpy(np.asarray(hull.faces, dtype=np.int32).ravel())
        )
        mesh.CreateExtentAttr(
            Vt.Vec3fArray.FromNumpy(np.asarray(hull.bounds, dtype=np.float32))
        )
        mesh.CreateSubdivisionSchemeAttr(UsdGeom.Tokens.none)
        UsdPhysics.CollisionAPI.Apply(mesh.GetPrim()).CreateCollisionEnabledAttr(True)
        UsdPhysics.MeshCollisionAPI.Apply(mesh.GetPrim()).CreateApproximationAttr(
            "convexHull"
        )
    stage.GetRootLayer().documentation = (
        f"UniEnv collision pieces derived from NVIDIA SimReady {name}."
    )
    return stage


class Skip(ValueError):
    def __init__(self, reason, detail, *, support_foot=None):
        super().__init__(detail)
        self.reason = reason
        self.support_foot = support_foot


def _build(name, source, dest, *, source_rel, fit, model, target_mass, mass_basis="", fixed=False):
    if not (np.isfinite(target_mass) and target_mass > 0):
        raise Skip(
            "mass_review", "a finite positive mass with audited basis is required"
        )
    native = Usd.Stage.Open(str(source))
    if native.GetCompositionErrors():
        raise Skip(
            "dependency_closure", "USD composition reported unresolved dependencies"
        )
    root = native.GetDefaultPrim()
    if (
        not root
        or UsdGeom.GetStageUpAxis(native) != "Z"
        or UsdGeom.GetStageMetersPerUnit(native) != 1
        or UsdPhysics.GetStageKilogramsPerUnit(native) != 1
    ):
        raise Skip(
            "frame_review",
            "the source needs an explicit default prim and metre/kg Z-up frame",
        )
    prims = list(native.Traverse(Usd.TraverseInstanceProxies()))
    bodies = [p for p in prims if p.HasAPI(UsdPhysics.RigidBodyAPI)]
    if len(bodies) > 1 or any(
        p.IsA(UsdPhysics.Joint) or p.HasAPI(UsdPhysics.ArticulationRootAPI)
        for p in prims
    ):
        raise Skip(
            "articulated_or_multibody",
            "only an unjointed single rigid body is supported",
        )
    if not bodies:
        raise Skip("no_rigid_body", "source has no USD rigid body")
    (body,) = bodies
    if (
        not body.GetPath().HasPrefix(root.GetPath())
        or not UsdPhysics.RigidBodyAPI(body).GetRigidBodyEnabledAttr().Get()
        or UsdPhysics.RigidBodyAPI(body).GetKinematicEnabledAttr().Get()
    ):
        raise Skip(
            "body_review",
            "the rigid body must be dynamic and contained in the default prim",
        )
    colliding = [
        p
        for p in prims
        if p.HasAPI(UsdPhysics.CollisionAPI)
        and UsdPhysics.CollisionAPI(p).GetCollisionEnabledAttr().Get()
    ]
    if len(colliding) != 1 or not colliding[0].IsA(UsdGeom.Mesh):
        raise Skip("collider_review", "source is not a single mesh collider")
    (raw_mesh,) = colliding
    material, _ = UsdShade.MaterialBindingAPI(raw_mesh).ComputeBoundMaterial("physics")
    if not material or not raw_mesh.GetPath().HasPrefix(body.GetPath()):
        raise Skip(
            "collider_review",
            "expected a body-local collider with a bound upstream physics material",
        )
    # The original visual/collider uses body-local points. No shift or scale
    # can be baked into pieces; both consumers inherit the upstream body pose.
    cache = UsdGeom.XformCache(Usd.TimeCode.Default())
    if not Gf.IsClose(
        cache.GetLocalToWorldTransform(raw_mesh),
        cache.GetLocalToWorldTransform(body),
        1e-9,
    ):
        raise Skip("frame_review", "mesh and body local frames differ")
    links = USDImporter().load(source).ir.links
    if len(links) != 1 or not links[0].visuals or len(links[0].collisions) != 1:
        raise Skip("visual_review", "expected a single portable visual/collider mesh")
    link = links[0]
    if len(link.visuals) == 1:
        # Keep the original fitting input (including its vertex order).
        geometry = link.visuals[0].geometry
    else:
        subset_paths = {
            str(subset.GetPath())
            for subset in UsdShade.MaterialBindingAPI(raw_mesh).GetMaterialBindSubsets()
        }
        visual_paths = subset_paths | {str(raw_mesh.GetPath())}  # residual faces
        if not subset_paths or any(
            v.source is None or v.source.element_path not in visual_paths
            for v in link.visuals
        ):
            raise Skip("visual_review", "expected a single portable visual/collider mesh")
        # Material subsets split rendering only. Use the whole mesh for both
        # collision fitting and mass integration, not the visual fragments.
        geometry = link.collisions[0].geometry
    authored = next(
        (
            p
            for p in prims
            if p.IsA(UsdGeom.Mesh)
            and UsdGeom.Imageable(p).ComputeVisibility() != UsdGeom.Tokens.invisible
            and UsdGeom.Imageable(p).ComputePurpose() != UsdGeom.Tokens.guide
        ),
        None,
    )
    if authored != raw_mesh:
        raise Skip("visual_review", "render mesh and collision mesh differ")
    surface = trimesh.Trimesh(
        geometry.vertices, geometry.faces, process=True, validate=True
    )
    if not surface.is_volume:
        raise Skip(
            "surface_review",
            "source is not a watertight, consistently oriented surface",
        )
    pieces = _pieces(fit, name, surface)
    # Keep mass properties independent of the support fit. Work only on
    # unjointed free objects, in the unchanged body-local metre frame.
    m, center, inertia, axes = _mass(model, raw_mesh, surface, target_mass)
    transform = np.asarray(cache.GetLocalToWorldTransform(body))
    foot = None
    if not fixed:
        if not np.allclose(transform[:3, 2], (0, 0, 1), atol=1e-9, rtol=0):
            raise Skip("frame_review", "support fit requires body-local +Z up")
        pieces, foot = support_foot.balance_support_foot(pieces, surface, center)
        if not foot["ok"]:
            raise Skip("support_review", foot["reason"], support_foot=foot)

    if __name__ == "__main__":
        import mass_policy
    else:
        from library.objects.simready import mass_policy

    points = np.vstack([p.vertices for p in pieces])
    dimensions = np.ptp(points @ transform[:3, :3], axis=0)
    link_mass = mass_policy.Link(target_mass, sum(p.volume for p in pieces))
    package = mass_policy.Package(name, dimensions, target_mass, (link_mass,),
                                  (material.GetPrim().GetName(),), mass_basis)
    try:
        mass_policy.gate(package)
    except ValueError as exc:
        raise Skip("mass_review", str(exc)) from exc
    collision = _collision_layer(name, pieces)

    # Compose each source locally without embedding the upstream layer. Use an
    # absolute temporary reference only during authoring; write the relative
    # path after overrides are made, before exporting the package wrapper.
    stage = Usd.Stage.CreateInMemory()
    layer = stage.GetRootLayer()
    layer.subLayerPaths = [str(source)]
    stage.SetDefaultPrim(stage.GetPrimAtPath(root.GetPath()))
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
    UsdGeom.SetStageMetersPerUnit(stage, 1)
    UsdPhysics.SetStageKilogramsPerUnit(stage, 1)
    layer.documentation = f"UniEnv physics overrides for NVIDIA SimReady {name}; upstream visuals are unchanged."
    mass = UsdPhysics.MassAPI.Apply(stage.GetPrimAtPath(body.GetPath()))
    mass.CreateMassAttr(m)
    mass.CreateCenterOfMassAttr(center)
    mass.CreateDiagonalInertiaAttr(inertia)
    mass.CreatePrincipalAxesAttr(axes)
    # Uninstance only the authored object chain that needs the collider
    # override; all visual prims and their material bindings are still upstream.
    for path in raw_mesh.GetPath().GetPrefixes():
        prim = stage.GetPrimAtPath(path)
        if prim.IsInstance():
            prim.SetInstanceable(False)
    render_prim = stage.GetPrimAtPath(raw_mesh.GetPath())
    render_prim.RemoveAPI(UsdPhysics.MassAPI)
    UsdPhysics.CollisionAPI(render_prim).CreateCollisionEnabledAttr(False)
    colliders = stage.DefinePrim(body.GetPath().AppendChild("CollisionPieces"), "Scope")
    colliders.GetReferences().AddReference(
        collision.GetRootLayer().identifier, "/CollisionPieces"
    )
    # Explicit on each collider, since the body can already bind another
    # material purpose and PhysX reads the directly composed prim binding.
    material = UsdShade.Material(stage.GetPrimAtPath(material.GetPath()))
    for p in colliders.GetChildren():
        UsdShade.MaterialBindingAPI.Apply(p).Bind(material, materialPurpose="physics")
    package_layer = Sdf.Layer.CreateAnonymous()
    package_layer.TransferContent(layer)
    spec = package_layer.GetPrimAtPath(colliders.GetPath())
    spec.referenceList.ClearEdits()
    spec.referenceList.prependedItems = [
        Sdf.Reference("./collision.usda", Sdf.Path("/CollisionPieces"))
    ]
    package_layer.subLayerPaths = [f"./{source_rel}"]
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "collision.usda").write_text(
        collision.GetRootLayer().ExportToString(), encoding="utf-8"
    )
    (dest / "asset.usda").write_text(package_layer.ExportToString(), encoding="utf-8")
    return {
        "support_foot": foot,
        "pieces": len(pieces),
        "max_vertices": max(len(p.vertices) for p in pieces),
        "mass_kg": m,
        "source_volume_m3": float(surface.volume),
        "body_local_com_m": list(center),
        "diagonal_inertia_kg_m2": list(inertia),
        "principal_axes_wxyz": [axes.GetReal(), *axes.GetImaginary()],
    }


def _pilot_rows(stage, names):
    base = Path(__file__).resolve().parent
    for name in names:
        filename, mass = ASSETS[name]
        template = base / (name + "_usd")
        fit = "hull" if name.startswith("box_") else "coacd"
        model = (
            "authored"
            if fit == "hull"
            else "axisymmetric-volume"
            if name.startswith("dishware_bowl_")
            else "volume"
        )
        mass_basis = {
            "authored": (
                "Keep the 1 kg upstream GLB baseline for an empty carton; the source encloses 0.1847295 m^3 "
                "but does not model the cardboard thickness (solid volume times 689 kg/m^3 would give 127.3 kg). "
                "Rescale the original USD collider inertia from 0.999966 kg to 1 kg."
            ),
            "axisymmetric-volume": (
                "UniEnv derived 0.260 kg from the 33.3784 cm^3 watertight shell times the upstream "
                "physics material density of 7800 kg/m^3; integrate COM and inertia from that same shell."
            ),
            "volume": (
                "Keep the 0.1 kg upstream GLB baseline for a lightweight mug; the 43.2941 cm^3 shell times the "
                "upstream physics material density of 7800 kg/m^3 would give 0.338 kg. The baseline implies "
                "2310 kg/m^3 effective density. Integrate COM and inertia from the original shell at the chosen mass."
            ),
        }[model]
        yield {
            "id": f"objects/simready/{name}",
            "source": f"simready_usd/{filename}",
            "fit": fit,
            "mass_model": model,
            "mass_kg": mass,
            "mass_basis": mass_basis,
            "tier": "public",
            "source_spec": str(template / "package.toml"),
            "source_lock": str(template / "package.lock.json"),
            "source_tree": str(
                stage / "objects" / "simready" / template.name / "0.1.0" / "tree"
            ),
        }


def _recipe(row, source_spec):
    # The reviewed external-only TOML template supplies paths, exact grants
    # and notices. Stock spec parsing and stage verify this generated recipe.
    parsed = tomllib.loads(source_spec)
    if parsed.get("sources") != {"*": row["source"]} or parsed.get("files"):
        raise Skip(
            "dependency_closure",
            "expected one audited external-only USD source template",
        )
    if row["tier"] not in {"public", "nc"}:
        raise Skip("license", "no approved public or NC tier")
    from unienv_sim_assets.licenses import package_tier

    if package_tier(parsed["licenses"].values()) != row["tier"]:
        raise Skip("license", "declared lane and template license tier differ")
    out = source_spec.replace(f'id = "{parsed["id"]}"', f'id = "{row["id"]}"', 1)
    out = out.replace(f'"*" = "{row["source"]}"', '"*" = "asset.usda"', 1)
    out = out.replace(
        "[licenses]",
        '[files]\n"asset.usda" = "repo:asset.usda"\n"collision.usda" = "repo:collision.usda"\n\n[licenses]',
        1,
    )
    out = out.replace(
        "Preserve the original datum in both external descriptions:",
        "Preserve the original USD datum:",
    )
    credit = (
        "UniEnv relocated the explicit mass properties to the rigid body, disabled the original render-mesh collider, "
        "and derived replacement convex pieces from the original mesh. Original USD, material bindings, MDL and textures "
        "are unchanged and referenced externally."
    )
    if "Upstream bytes unchanged." in out:
        out = out.replace("Upstream bytes unchanged.", credit, 1)
    else:
        out = out.replace(
            "[attribution]",
            "[attribution]\nphysics_modification = " + json.dumps(credit),
            1,
        )
    if "paired_package = " in out:
        out = re.sub(
            r"^paired_package = .*\n",
            'modified = ["asset.usda", "collision.usda"]\n',
            out,
            flags=re.MULTILINE,
        )
    elif "modified" not in parsed.get("attribution", {}):
        out = out.replace(
            "[attribution]",
            '[attribution]\nmodified = ["asset.usda", "collision.usda"]',
            1,
        )
    else:
        raise Skip(
            "license",
            "external template already declares modifications; review generated notices",
        )
    out += '\n[attribution.physics]\nauthor = "UniEnv"\n'
    out += f"mass_kg = {float(row['mass_kg'])}\nmass_basis = {json.dumps(row['mass_basis'], ensure_ascii=False)}\n"
    if row["fit"] == "hull":
        out += 'collision = "One convex hull fitted from the original USD in its original body frame (30 vertices maximum); replaces upstream SDF."\n'
        out += '[attribution.physics.generated]\ntool = "build_collision.py:greedy-support-hull"\nversion = "1"\nparams = { max_vertices = 30 }\n'
    else:
        out += 'collision = "Build-time CoACD convex pieces from the original USD in its original body frame, shared by all backends."\n'
        params = ", ".join(
            f"{key} = {json.dumps(value)}" for key, value in COACD.items()
        )
        out += f'[attribution.physics.generated]\ntool = "CoACD"\nversion = "{COACD_VERSION}"\nparams = {{ {params} }}\n'
    if not parsed.get("metadata", {}).get("fixed", False):
        out += 'support_foot = "balanced-v1: level isolated tips, align to visual datum, balance single- or two-hull feet"\n'
    from unienv_sim_assets.spec import _parse_spec

    rebuilt = _parse_spec(tomllib.loads(out))
    if (
        rebuilt.id != row["id"]
        or rebuilt.sources != {"*": "asset.usda"}
        or set(rebuilt.files) != {"asset.usda", "collision.usda"}
    ):
        raise Skip(
            "template_review",
            "audited template does not use the expected source/file table syntax",
        )
    return out


def _digest(path):
    with path.open("rb") as f:
        from hashlib import file_digest

        return file_digest(f, "sha256").hexdigest()


def _run(row, output, receipts):
    from unienv_sim.assets.manifest import read_manifest
    from unienv_sim_assets.external import external_files
    from unienv_sim_assets.publish.checks import closure
    from unienv_sim_assets.spec import read_lock, read_spec

    name = row["id"].removeprefix("objects/simready/")
    if row["id"] != f"objects/simready/{name}" or not re.fullmatch(
        r"[a-z0-9][a-z0-9_.-]*", name
    ):
        return {"id": row["id"], "status": "skipped", "reason": "package_id_review"}
    record = receipts / (name + ".json") if receipts else None
    dest = output / name
    result = {"id": row["id"]}
    try:
        if dest.resolve() == Path(__file__).resolve().parent / name and dest.exists():
            raise Skip(
                "existing_recipe", "use a separate --output and review against the live recipe"
            )
        if (
            row.get("mass_model") not in {"authored", "volume", "axisymmetric-volume"}
            or not row.get("mass_basis", "").strip()
        ):
            raise Skip(
                "mass_review", "missing audited mass basis or supported inertia model"
            )
        if row.get("fit") not in {"hull", "coacd"}:
            raise Skip("collider_review", "no approved collision fitting policy")
        spec_path = Path(row["source_spec"])
        recipe = _recipe(row, spec_path.read_text(encoding="utf-8"))
        lock_path = Path(row["source_lock"])
        lock = read_lock(lock_path)
        tree = Path(row["source_tree"]).resolve(strict=True)
        source = (tree / row["source"]).resolve(strict=True)
        hashes = dict(lock.files)
        try:
            spec = read_spec(spec_path)
            for ext in spec.external:
                for _, dest_name, digest in external_files(
                    ext, lock.external[ext.name]
                ):
                    if dest_name in hashes:
                        raise ValueError("duplicate path in the audited lock")
                    hashes[dest_name] = digest
            if not source.is_relative_to(tree) or row["source"] not in hashes:
                raise ValueError("source path is outside the audited lock")
            for rel, digest in hashes.items():
                dep = tree / rel
                if (
                    not dep.resolve().is_relative_to(tree)
                    or not dep.is_file()
                    or _digest(dep) != digest
                ):
                    raise ValueError(f"missing, outside the dataset, or changed: {rel}")
            manifest = read_manifest(tree)
            if set(manifest.files()) != {source}:
                raise ValueError(
                    "materialized source tree does not match the audited template"
                )
            closure(manifest, hashes)
        except (KeyError, ValueError, OSError) as exc:
            raise Skip("dependency_closure", str(exc)) from exc
        inputs = [
            row,
            lock.digest,
            sha256(recipe.encode()).hexdigest(),
            _digest(Path(__file__)),
            _digest(Path(__file__).with_name("mass_policy.py")),
            _digest(Path(support_foot.__file__)),
            {p: version(p) for p in ("numpy", "scipy", "trimesh", "usd-core", "coacd")},
        ]
        key = sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()
        result["input_key"] = key
        if record is not None and record.is_file():
            previous = json.loads(record.read_text(encoding="utf-8"))
            files = previous.get("generated_hashes", {})
            if (
                previous.get("input_key") == key
                and files.keys() == {"asset.usda", "collision.usda", "package.toml"}
                and all(
                    (dest / p).is_file() and _digest(dest / p) == h
                    for p, h in files.items()
                )
            ):
                return {**previous, "status": "reused"}
        stats = _build(
            name,
            source,
            dest,
            source_rel=row["source"],
            fit=row["fit"],
            model=row["mass_model"],
            target_mass=row["mass_kg"],
            mass_basis=row["mass_basis"],
            fixed=spec.metadata.get("fixed", False),
        )
        (dest / "package.toml").write_text(recipe, encoding="utf-8")
        if not (dest / "package.lock.json").exists():
            # Seed only from the reviewed upstream pins; stock stage replaces
            # the generated file hashes/digest for the new package.
            (dest / "package.lock.json").write_bytes(lock_path.read_bytes())
        result.update(
            status="built",
            **stats,
            generated_hashes={
                p: _digest(dest / p)
                for p in ("asset.usda", "collision.usda", "package.toml")
            },
        )
    except Skip as exc:
        result.update(status="skipped", reason=exc.reason, detail=str(exc))
        if exc.support_foot is not None:
            result["support_foot"] = exc.support_foot
    except AssetError as exc:
        result.update(status="skipped", reason="usd_import_review", detail=str(exc))
    except (KeyError, TypeError, ValueError, OSError, RuntimeError) as exc:
        result.update(status="skipped", reason="intake_or_build_error", detail=str(exc))
    if record is not None:
        record.parent.mkdir(parents=True, exist_ok=True)
        pending = record.with_suffix(".tmp")
        pending.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        pending.replace(record)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "--pilot-stage",
        type=Path,
        help="staging root containing the externally pinned *_usd pilot trees",
    )
    source.add_argument(
        "--intake",
        type=Path,
        help="JSON list of audited rows, using the fields returned by _pilot_rows",
    )
    parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument(
        "--receipts",
        type=Path,
        help="per-asset JSON outcomes; reuse exact inputs + generated hashes on resume",
    )
    parser.add_argument(
        "assets", nargs="*", help="pilot names (defaults to all three in pilot mode)"
    )
    args = parser.parse_args()
    if args.intake and (args.assets or not args.receipts):
        parser.error(
            "--intake requires --receipts and takes its asset list from the input JSON"
        )
    if set(args.assets) - ASSETS.keys():
        parser.error("unknown pilot name")
    rows = (
        json.loads(args.intake.read_text(encoding="utf-8"))
        if args.intake
        else _pilot_rows(args.pilot_stage, args.assets or list(ASSETS))
    )
    skipped = False
    for row in sorted(rows, key=lambda r: r["id"]):
        record = _run(row, args.output, args.receipts)
        skipped |= record["status"] == "skipped"
        print(json.dumps(record), flush=True)
    return int(skipped)


if __name__ == "__main__":
    raise SystemExit(main())
