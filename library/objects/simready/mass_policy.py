"""SimReady intake: check the selected masses, regardless of their source.

Units are SI except for explicit audit targets in grams. The package envelope is the
home collision AABB; hull volumes sum the individual pieces, not their union.
"""

import json
import math
import re
import tomllib
import warnings
from dataclasses import dataclass, replace
from hashlib import sha256
from pathlib import Path

import numpy as np
import trimesh
from pxr import Gf, Sdf, Usd, UsdGeom, UsdPhysics, UsdShade


def source_meshes(source):
    """Inspect upstream colliders in world metres, without topology repair."""
    stage = Usd.Stage.Open(str(source))
    if stage.GetCompositionErrors() or UsdGeom.GetStageMetersPerUnit(stage) != 1:
        raise ValueError("Expected a resolved metre-scale source")
    cache = UsdGeom.XformCache()
    for prim in stage.Traverse(Usd.TraverseInstanceProxies()):
        if not prim.IsA(UsdGeom.Mesh) or not prim.HasAPI(UsdPhysics.CollisionAPI):
            continue
        geom = UsdGeom.Mesh(prim)
        points = np.asarray(geom.GetPointsAttr().Get())
        transform = np.asarray(cache.GetLocalToWorldTransform(prim))
        points = points @ transform[:3, :3] + transform[3, :3]
        counts = np.asarray(geom.GetFaceVertexCountsAttr().Get())
        indices = np.asarray(geom.GetFaceVertexIndicesAttr().Get())
        starts = np.cumsum(counts) - counts
        faces = np.concatenate(
            [indices[starts[counts > j, None] + [0, j - 1, j]] for j in range(2, max(counts))]
        )
        if geom.GetOrientationAttr().Get() == UsdGeom.Tokens.leftHanded:
            faces = faces[:, ::-1]
        surface = trimesh.Trimesh(points, faces, process=False)
        surface.merge_vertices()
        material, _ = UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial("physics")
        density = UsdPhysics.MaterialAPI(material.GetPrim()).GetDensityAttr().Get() if material else None
        yield (
            str(prim.GetPath()),
            surface,
            material.GetPrim().GetName() if material else "",
            density,
        )


@dataclass(frozen=True)
class Prior:
    low: float
    high: float
    reason: str
    board: bool = False
    vessel: bool = False
    sealed: bool = False


# Engineering review intervals for loose props, not manufacturer weights.
_PRIOR_GROUPS = {
    "appliance_kettle_electric": Prior(
        0.9, 1.8, "Empty countertop kettle including lid, heating element and power base.", vessel=True
    ),
    "kitchenware_kettle": Prior(0.35, 2.5, "Empty kettle with lid/base, sheet through ceramic.", vessel=True),
    "kitchenware_jug": Prior(0.1, 2.5, "Small creamer to large pitcher without water.", vessel=True),
    "utensil_jar_large": Prior(1, 4, "40 cm jar, 1.5–5 mm glass plus fittings.", vessel=True),
    "dishware_thermos": Prior(0.2, 3, "Insulated flask through 59 cm tabletop dispenser.", vessel=True),
    "dishware_mug kitchenware_mug": Prior(0.06, 1, "One empty mug through thick ceramic.", vessel=True),
    "cookware_pan cookware_saucepan kitchenware_pan": Prior(
        0.2, 6, "Empty pan with handle, including cast iron.", vessel=True
    ),
    "cookware_colander": Prior(0.08, 2, "Perforated bowl of bamboo or sheet metal.", vessel=True),
    "utensil_garlicpress utensil_canopener": Prior(0.04, 0.7, "Hand lever utensil with cast head."),
    "utensil_gaslighter": Prior(0.02, 0.35, "Long plastic lighter with small fuel charge."),
    "utensil_saucedispenser cleaning_soapdispenser": Prior(
        0.05, 1.2, "Countertop dispenser including pump.", vessel=True
    ),
    "utensil_dishdrainer": Prior(0.2, 10, "Dish rack to 85 cm tall, mostly open wire."),
    "cleaning_abrasivepowder": Prior(0.05, 1.5, "Full retail shaker, sub-litre.", sealed=True),
    "consumable_lubricant_grease consumable_lubricant_oil": Prior(
        0.1, 2, "Full retail can or cartridge.", sealed=True
    ),
    "food_packaged_bread_loaf": Prior(0.15, 2, "Retail loaf with wrapper; porous crumb.", sealed=True),
    "grocery_pepper_greeninbag": Prior(0.1, 5, "Bag of retail produce with film, not a crate.", sealed=True),
    "appliance_scale_vintage": Prior(0.3, 20, "Countertop scale, possibly cast housing."),
    "appliance_toaster": Prior(0.8, 3.0, "Empty pop-up toaster, two to four slots."),
    "lighting_tablelamp": Prior(0.25, 12, "Table lamp with weighted base."),
    "case": Prior(0.25, 10, "Empty handheld case to suitcase size."),
    "drum_plastic": Prior(0.75, 16, "Empty rigid drum through industrial sizes.", vessel=True),
    "box_cardboard box_corrugated box_cube box_flat box_multidepth warehouse_box_cube": Prior(
        0.1, 3, "kg/m² of envelope, allowing flaps and double walls.", board=True
    ),
}
PRIORS = {key: prior for keys, prior in _PRIOR_GROUPS.items() for key in keys.split()}
METALS = ("metal", "steel", "alum", "iron", "brass", "bronze", "copper", "chrome")
BLOCKING = {"W+", "W-", "B+", "V", "S"}
MIN_LINK_KG = 0.002
# B+ exceptions to the class-prior requirement, reviewed against the 0.1.0 audit.
# Keep plausible totals, not the implausible allocation to small hardware.
SPLIT_ONLY = {
    "decor_wallclock_taiwanese_d01",
    "decor_wallclock_vintage_a01",
    "handtool_air_ratchet_c01",
    "handtool_wrench_monkey_a01",
    "handtool_wrench_torque_a01",
    "paint_supplies_spraygun_a01",
    "servicetool_spraygun_siphonfeed_a01",
}
# Solid blades, jaws and small case parts: use the hull material, not a vessel wall.
SOLID_PREFIXES = (
    "handtool_",
    "utensils_scissors_",
    "utensil_knife_",
    "instrument_storage_",
)
SOLID_REVIEWED = {
    "handtool_torque_wrench_b01",
    "handtool_wrench_adjustable_a01",
    "instrument_storage_a01",
    "utensils_scissors_a01",
    "utensils_scissors_h01",
}
# In particular, do not infer a solid handle in handtool_knife_retractableblade_a01
# (548 g), or accept the undersized blade estimate in utensils_scissors_b01 (19 g).


@dataclass(frozen=True)
class Bundle:
    blanks: int
    board_m2: float  # one blank: two layers × median folded footprint
    straps: int
    reason: str

    @property
    def estimate(self):
        return self.blanks * self.board_m2 * 0.63 + self.straps * 0.01

    @property
    def prior(self):
        return Prior(0.70 * self.estimate, 1.30 * self.estimate, self.reason)


# Reviewed at NVIDIA dd1221ce. Count broad ~6 mm layers in the source
# section, not the outer wrapping. A 672-triangle strap binds each set of
# 17. The tallest stack also has three full-height straps around the sets.
BUNDLES = {
    "box_cardboard_folded_brown_a02": Bundle(17, 1.18955, 1, "16 flat blanks plus one bent top blank."),
    "box_cardboard_folded_brown_a03": Bundle(17, 1.17765, 1, "17 repeated 416-triangle blanks."),
    "box_cardboard_folded_brown_a04": Bundle(17, 1.20701, 1, "17 repeated wider blanks."),
    "box_cardboard_folded_brown_a05": Bundle(51, 1.18955, 3, "Three individually strapped 17-blank packs."),
    "box_cardboard_folded_brown_a06": Bundle(
        136, 1.17333, 11, "Eight packs; 136 repeated 200-triangle panels."
    ),
    "box_cardboard_folded_white_a02": Bundle(17, 1.18955, 1, "16 flat blanks plus one bent top blank."),
    "box_cardboard_folded_white_a03": Bundle(17, 1.17765, 1, "17 repeated 416-triangle blanks."),
}


@dataclass(frozen=True)
class ReviewedMass:
    # Each part is (label, consecutive collision hull count, target grams).
    # The order is the authored hull_NN order, *not* sorted by material:
    # two gloves, or the jar lid and body, can share a single binding.
    parts: tuple[tuple[str, int, float], ...]
    reason: str
    binding_density: float | None = None  # override the single USD material, not contact properties
    prior: Prior | None = None

    @property
    def kg(self):
        return round(sum(grams for _, _, grams in self.parts) / 1000, 9)


# Reviewed SimReady mass audit, 2026-12-18, proposals.csv rows A/B keyed by ID.
# Targets use material volume, not the convex fill volume. These are modeling
# assumptions, not measurements. A cavity/second liquid skin contributes no mass.
REVIEWED_MASSES = {
    "bottle_laboratory_b01": ReviewedMass(
        (("liquid", 4, 1.3803), ("decal", 8, .0376), ("ampule", 2, 1.8161)),
        "A: 0.741434 cm³ glass at 2450 kg/m³ after cavity subtraction, plus liquid and decal.",
    ),
    "cleaning_dishsoap_a01": ReviewedMass(
        (("bottle", 11, 47.71), ("detergent", 3, 994.753), ("details", 7, 4.175)),
        "A: count 965.780 cm³ of detergent at 1030 kg/m³ once, not both nested skins.",
    ),
    "decor_candleholder_a01": ReviewedMass(
        (("glass", 8, 58.939), ("openwork", 20, 261.358)),
        "A: glass insert and steel openwork at 2500 and 7850 kg/m³, not a solid dome.",
    ),
    "dishware_bowl_plastictransparent_a01": ReviewedMass(
        (("bowl", 28, 21.899),), "A: empty polymer bowl shell at 950 kg/m³."
    ),
    "dishware_glass_shampagne_b01": ReviewedMass(
        (("stemware", 16, 133.752),), "A: empty glass stemware at 2500 kg/m³, no liquid modeled."
    ),
    "dishware_glass_winewhite_b01": ReviewedMass(
        (("stemware", 28, 148.475),), "A: empty glass stemware at 2500 kg/m³, no liquid modeled."
    ),
    "dishware_plastic_bigplate_a01": ReviewedMass(
        (("plate", 25, 36.745),), "A: polymer plate shell at 950 kg/m³, not its convex fill."
    ),
    "dishware_plastic_tray_a01": ReviewedMass(
        (("tray", 28, 88.165),), "A: empty polymer tray shell at 950 kg/m³."
    ),
    "hardware_gear_medium_a02": ReviewedMass(
        (("gear", 28, 550.651),), "A: steelRaw binding, 70.147 cm³ of steel at 7850 kg/m³."
    ),
    "hardware_gear_small_a02": ReviewedMass(
        (("gear", 28, 103.042),), "A: locally closed steelRaw mesh, 13.126 cm³ at 7850 kg/m³."
    ),
    "kitchenware_bowl_j01": ReviewedMass(
        (("bowl", 21, 515.192),), "A: modeled wooden bowl at 700 kg/m³, not ceramic."
    ),
    "kitchenware_bowl_k01": ReviewedMass(
        (("bowl", 28, 54.905),), "A: modeled wooden bowl at 700 kg/m³, not ceramic."
    ),
    "kitchenware_bowl_p01": ReviewedMass(
        (("bowl", 24, 58.417),), "A: modeled wooden bowl at 700 kg/m³, not ceramic."
    ),
    "ppe_gloves_chemical_a01": ReviewedMass(
        (("glove", 22, 134.196),), "A: one empty chemical gauntlet, 111.83 cm³ wall at 1200 kg/m³."
    ),
    "ppe_gloves_chemical_a01_glove_02": ReviewedMass(
        (("glove", 28, 134.196),), "A: one empty chemical gauntlet, 111.83 cm³ wall at 1200 kg/m³."
    ),
    "factory_bolt_m20_tight": ReviewedMass(
        (("bolt", 2, 204.353),), "B: M20 steel geometry and texture, 7850 rather than 2700 kg/m³.", 7850
    ),
    "factory_nut_m20_loose": ReviewedMass(
        (("nut", 28, 62.367),), "B: M20 steel geometry and texture, 7850 rather than 2700 kg/m³.", 7850
    ),
    "factory_nut_m20_tight": ReviewedMass(
        (("nut", 28, 63.382),), "B: M20 steel geometry and texture, 7850 rather than 2700 kg/m³.", 7850
    ),
    "misc_slipper_blueleft_a01": ReviewedMass(
        (("slide", 13, 150),), "B: foamed EVA slide, half a 300 g pair, not solid rubber."
    ),
    "misc_slipper_blueright_a01": ReviewedMass(
        (("slide", 11, 150),), "B: foamed EVA slide, half a 300 g pair, not solid rubber."
    ),
    "misc_slipper_red_a01": ReviewedMass(
        (("slide", 13, 150),), "B: foamed EVA slide, half a 300 g pair, not solid rubber."
    ),
    "misc_slipper_yellow_a01": ReviewedMass(
        (("slide", 13, 150),), "B: foamed EVA slide, half a 300 g pair, not solid rubber."
    ),
    "personal_shoppingbag_plastic_a01": ReviewedMass(
        (("bag", 28, 99.804),), "B: empty modeled shopping bag shell at 950 kg/m³, no contents."
    ),
    "ppe_gloves_lightduty_a01": ReviewedMass(
        (("left", 11, 26), ("right", 9, 26)), "B: light-duty pair, 0.45 mm wall at 1200 kg/m³, 26 g each."
    ),
    "ppe_helmet_hardhat_faceshield_a01": ReviewedMass(
        (("visor", 12, 200.781), ("body", 16, 320.219)),
        "B: 521 g including harness; split by 110.055 cm³ polycarbonate × 1200 and 200.598 cm³ ABS × 1050 kg/m³.",
    ),
    "utensil_jar_large_a01": ReviewedMass(
        (("label", 4, .082), ("lid", 8, 111.687), ("base", 10, 441.666), ("seal", 6, 11.312)),
        "B: empty glass lid and base, rubber seal and paper label at 2500, 1200 and 900 kg/m³; no fill.",
        prior=Prior(.4, .8, "19.5 cm empty glass jar with lid, not the 40 cm class prior.", vessel=True),
    ),
}


def prior_for(name):
    name = Path(name).name.lower()
    if (review := REVIEWED_MASSES.get(name)) and review.prior:
        return review.prior
    if name in BUNDLES:
        return BUNDLES[name].prior
    return next((p for key, p in PRIORS.items() if name.startswith(key + "_")), None)


@dataclass(frozen=True)
class Link:
    kg: float
    volume: float
    path: str = ""
    moments: tuple = ()
    axes: tuple = ()
    center: tuple = ()
    hulls: trimesh.Trimesh | None = None
    # Sum(V_i * rho_i), retaining distinct bindings within fixed groups.
    weight: float | None = None
    pieces: tuple[tuple[str, trimesh.Trimesh], ...] = ()
    material_paths: tuple[str | None, ...] = ()


@dataclass(frozen=True)
class Package:
    name: str
    dimensions: tuple
    kg: float
    links: tuple[Link, ...]
    bindings: tuple[str, ...]
    basis: str
    kind: str = "object"
    source: str = ""
    material: str = ""
    # Opt in only after confirming both walls in a section of the primary mesh.
    shell: trimesh.Trimesh | None = None
    density: float | None = None
    contents_kg: float | None = None
    evidence: str = ""
    container_part: str = ""

    @property
    def area(self):
        x, y, z = self.dimensions
        return 2 * (x * y + x * z + y * z)


FILM_KG_M2 = 0.03  # ~30 µm PE film, also used for applied floor tape.

# Applied strips and installed modules are long by design, not loose props.
_LONG_CLASSES = ("tape_", "warehouse_conveyorbelt_", "modular_warehouse_")
# Reviewed raw stock only. Mean profile lengths and counts measured on the
# source meshes; the other stock variants still need the ordinary scale check.
_REVIEWED_STOCK = {
    "extrusion_tslot_aluminum_b06",  # 6.766 m × 4 profiles
    "extrusion_tslot_aluminum_b08",  # 6.766 m × 10 profiles
    "extrusion_tslot_aluminum_b09",  # 6.766 m × 10 profiles
    "pipe_plastic_black_b06",  # 6.740 m × 15 profiles
    "pipe_plastic_gray_b06",  # 6.740 m × 15 profiles
    "pipe_plastic_gray_b08",  # 6.764 m × 10 profiles
}


def source_or_estimate(source, estimate, *, measured=None):
    """Use the published gross weight of this exact product in the modelled state first.

    Model sealed retail products full and open or reusable containers empty. A
    label's net contents or a similar product's weight is not a gross weighing.
    Otherwise accept a source within a factor of two of an independent estimate.
    """
    if measured is not None:
        if not math.isfinite(measured) or measured <= 0:
            raise ValueError("Need a positive finite published weight")
        return measured
    if not math.isfinite(estimate) or estimate <= 0:
        raise ValueError("Need a positive finite engineering estimate")
    if (
        source is not None
        and math.isfinite(source)
        and source > 0
        and estimate / 2 <= source <= 2 * estimate
    ):
        return source
    return estimate


def _bad_split(links):
    # A 2 g link is a solver stability floor, not a material density claim.
    # Accept exactly that floor in Python and after USD float32 round-trip.
    floor = (MIN_LINK_KG, float(np.float32(MIN_LINK_KG)))
    return len(links) > 1 and any(b.kg not in floor and b.kg / b.volume > 20000 for b in links)


def check(package):
    """Return all audit flags, using strict limits and unrounded values."""
    p = package
    flags = set()
    if (
        len(p.dimensions) != 3
        or not p.links
        or not all(
            math.isfinite(x) and x > 0
            for x in (
                *p.dimensions,
                p.kg,
                *(v for b in p.links for v in (b.kg, b.volume)),
            )
        )
    ):
        raise ValueError("Need positive finite dimensions, masses and hull volumes")
    name = Path(p.name).name
    if (
        p.kind == "object"
        and max(p.dimensions) > 5
        and not name.startswith(_LONG_CLASSES)
        and name not in _REVIEWED_STOCK
    ):
        flags.add("S")
    prior = prior_for(p.name)
    if prior:
        value = p.kg / p.area if prior.board else p.kg
        if value < prior.low:
            flags.add("W-")
        if value > prior.high:
            flags.add("W+")
    rho = p.kg / sum(link.volume for link in p.links)
    metal = any(tag in binding.lower() for binding in p.bindings for tag in METALS)
    if rho < 30:
        flags.add("D-")
    if rho > (10000 if metal else 3000):
        flags.add("D+")
    if _bad_split(p.links):
        flags.add("B+")
    if p.kg > 500 and p.basis.startswith("Estimate for ") and "bounding volume" in p.basis:
        flags.add("V")
    return flags


def gate(package):
    flags = check(package)
    if flags & {"D-", "D+"}:
        warnings.warn(f"{package.name}: mass density review: {sorted(flags)}", stacklevel=2)
    if flags & BLOCKING:
        raise ValueError(f"{package.name}: mass review required: {sorted(flags)}")


def areal_mass(name, area, material, *, container_part=None):
    # Extracted from /tmp/unienv-simready-moving.2wJ774lb/tools/masses.py:policy
    # sha256 da7354dc5c578888fc00bebc0cf37e6713471b486e07924b44abaf460a94a7de.
    # Always use the actual package ID, even when looking at a moving part.
    n = Path(name).name.lower()
    label = material.lower()
    prior = prior_for(n)
    board = any(k in n or k in label for k in ("cardboard", "corrugated", "paper"))
    if (prior and prior.board) or (n.startswith(("box_", "crate_", "paperbag_")) and board):
        factor = 1.35 if "folded" in n else 1.0
        return 0.63 * area * factor, f"board 0.63 kg/m² × {area:.8g} m² × {factor:g}"
    if container_part is not None and any(
        k in n or k in container_part.lower() for k in ("bag", "wrapper", "wrap", "film", "sachet")
    ):
        sigma = FILM_KG_M2
        material = "film"
    elif board or "foam" in label or "takeaway" in n:
        sigma = 0.35
    elif any(k in label for k in METALS) or "pan_" in n or "tin_open" in n:
        sigma = 10.0
    elif "plastic" in label:
        sigma = 2.7
    else:
        sigma = 7.5
    return (
        0.42 * area * sigma,
        f"area 0.42 × {area:.8g} m² × {sigma:g} kg/m² ({material})",
    )


def _split(links, target):
    # Equal authored masses despite an order of magnitude difference in size.
    degenerate = any(
        math.isclose(a.kg, b.kg, rel_tol=1e-6) and a.volume >= 10 * b.volume for a in links for b in links
    )
    redistribute = degenerate or _bad_split(links)
    weights = np.array([b.weight if redistribute else b.kg for b in links], dtype=float)
    if not np.isfinite(weights).all() or min(weights) <= 0:
        raise ValueError("Need positive link masses or bound hull densities")
    masses = target * weights / weights.sum()
    heaviest = int(masses.argmax())
    small = masses < MIN_LINK_KG
    if small.any():
        deficit = (MIN_LINK_KG - masses[small]).sum()
        if masses[heaviest] - deficit < MIN_LINK_KG:
            raise ValueError("Heaviest link cannot cover the 2 g floor")
        masses[small] = MIN_LINK_KG
        masses[heaviest] -= deficit
    return masses, redistribute


def _target(p, prior):
    name = Path(p.name).name.lower()
    if prior is None:
        if name in SPLIT_ONLY:
            return p.kg, "B+ reviewed split only, retained total", "no class prior"
        if name not in SOLID_REVIEWED or not name.startswith(SOLID_PREFIXES):
            raise ValueError("Solid estimate requires review")
        if any(not b.weight or b.weight <= 0 for b in p.links):
            raise ValueError("Need bound hull densities")
        mass = sum(b.weight for b in p.links)
        if name.startswith("utensils_scissors_") and not 0.05 <= mass <= 0.2:
            raise ValueError("Solid estimate outside kitchen scissors range")
        if name.startswith("handtool_wrench_adjustable_") and not 0.1 <= mass <= 0.5:
            raise ValueError("Solid estimate outside adjustable wrench range")
        return mass, "B+ solid: sum of hull volume × bound density", "no class prior"
    if (prior.sealed or "full" in name.split("_")) and p.contents_kg is None:
        raise ValueError("Filled package needs separately reviewed contents")
    bundle = BUNDLES.get(Path(p.name).name.lower())
    if bundle:
        mass = bundle.estimate
        rule = (
            f"bundle {bundle.blanks} × {bundle.board_m2} m² × 0.63 kg/m² + {bundle.straps} straps × 0.01 kg"
        )
    elif p.shell is not None and p.shell.is_volume and p.density:
        mass = p.shell.volume * p.density
        rule = f"shell {p.shell.volume:.9g} m³ × {p.density:g} kg/m³"
    else:
        container = p.container_part if p.contents_kg is not None else None
        mass, rule = areal_mass(p.name, p.area, p.material, container_part=container)
    if p.contents_kg is not None:
        if not math.isfinite(p.contents_kg) or p.contents_kg <= 0:
            raise ValueError("Need finite positive content mass")
        mass += p.contents_kg
        rule += f" + contents {p.contents_kg:.9g} kg"
    scale = p.area if prior.board else 1.0
    unit = "kg/m²" if prior.board else "kg"
    target = min(max(mass, prior.low * scale), prior.high * scale)
    if mass != target:
        rule += " (clamped)"
    return target, rule, f"prior [{prior.low:g}, {prior.high:g}] {unit}"


def correct(package):
    """Return corrected mass properties or None for unchanged/review-only packages."""
    if __package__:
        from . import build_collision as build
    else:
        import build_collision as build

    p = package
    flags = check(p)
    name = Path(p.name).name.lower()
    prior = prior_for(name)
    if "S" in flags or not flags & BLOCKING:
        return None
    if not prior and ("B+" not in flags or name not in SPLIT_ONLY | SOLID_REVIEWED):
        return None
    bundle = BUNDLES.get(name)
    target, rule, interval = _target(p, prior)
    masses, redistribute = _split(p.links, target)
    mode = "shell" if prior and prior.vessel else "volume"
    if redistribute:
        rule += f"; split by hull volume × density, {mode} inertia"
    elif bundle:
        rule += "; solid stack volume inertia"
    else:
        rule += "; scaled mass and inertia"
    if MIN_LINK_KG in masses:
        rule += "; 2 g stability floor (B+ exempt), deficit from heaviest link"
    revised = []
    for b, kg in zip(p.links, masses):
        if redistribute or bundle:
            _, _, moments, quat = build._mass("volume", None, b.hulls, kg, inertia=mode, about=b.center)
            axes = (quat.GetReal(), *quat.GetImaginary())
        else:
            moments = build._generated_diagonal_inertia(np.asarray(b.moments) * (kg / b.kg))
            axes = b.axes
        revised.append(replace(b, kg=float(kg), moments=tuple(moments), axes=axes))
    basis = f"{rule}; {interval}. {p.evidence} Previous: {p.kg!r} kg ({p.source}); {p.basis}"
    result = replace(p, kg=float(target), links=tuple(revised), basis=basis)
    gate(result)
    return result


def from_audit(row):
    """Recheck a mass audit CSV record, without relying on its flags."""
    bodies = json.loads(row["body_data_json"])
    return Package(
        Path(row["id"]).name,
        tuple(float(row[f"d{a}_m"]) for a in "xyz"),
        float(row["mass_kg"]),
        tuple(Link(b["kg"], b["hull_m3"], path) for path, b in bodies.items()),
        tuple(json.loads(row["collision_bindings_json"])),
        row["mass_basis"],
        source=row["mass_source"],
    )


def _authored_link(link, layer, collision, densities):
    body = layer.GetPrimAtPath(link.path)
    attrs = body.attributes
    axes = attrs["physics:principalAxes"].default
    kg = attrs["physics:mass"].default
    if not math.isclose(link.kg, kg, rel_tol=2e-6):
        raise ValueError(f"Body mass differs from audit: {link.path}")
    pieces = []
    weights = []
    materials = []
    for child in body.nameChildren:
        for ref in child.referenceList.GetAppliedItems():
            if ref.assetPath != "./collision.usda":
                continue
            for spec in collision.GetPrimAtPath(ref.primPath).GetChildren():
                points = np.asarray(spec.GetAttribute("points").Get())
                faces = np.asarray(spec.GetAttribute("faceVertexIndices").Get()).reshape(-1, 3)
                hull = trimesh.Trimesh(points, faces, process=False)
                if not hull.is_volume:
                    raise ValueError(f"Invalid hull: {spec.GetPath()}")
                pieces.append((spec.GetName(), hull))
                site = child.nameChildren[spec.GetName()]
                binding = site.relationships.get("material:binding:physics")
                if binding:
                    (path,) = binding.targetPathList.GetAppliedItems()
                    materials.append(str(path))
                    if str(path) in densities:
                        weights.append(hull.volume * densities[str(path)])
                else:
                    materials.append(None)
    if not pieces or not math.isclose(sum(h.volume for _, h in pieces), link.volume, rel_tol=1e-6):
        raise ValueError(f"Hull volume differs from audit: {link.path}")
    return replace(
        link,
        kg=kg,
        moments=tuple(attrs["physics:diagonalInertia"].default),
        axes=(axes.GetReal(), *axes.GetImaginary()),
        center=tuple(attrs["physics:centerOfMass"].default),
        hulls=trimesh.util.concatenate([h for _, h in pieces]),
        pieces=tuple(pieces),
        material_paths=tuple(materials),
        weight=sum(weights) if len(weights) == len(pieces) else None,
    )


def _reviewed_override(package, review, layer):
    """Integrate the actual hulls with one effective volume density per audited part."""
    if __package__:
        from . import build_collision as build
    else:
        import build_collision as build

    (link,) = package.links
    pieces = dict(link.pieces)
    expected = sum(count for _, count, _ in review.parts)
    if len(link.pieces) != expected or set(pieces) != {f"hull_{i:02d}" for i in range(expected)}:
        raise ValueError("Collision pieces differ from the reviewed allocation")
    if review.kg < MIN_LINK_KG:
        raise ValueError("Invalid reviewed body")
    parts = []
    offset = 0
    for label, count, grams in review.parts:
        if count <= 0 or not math.isfinite(grams) or grams <= 0:
            raise ValueError(f"Invalid reviewed part: {label}")
        group = [pieces[f"hull_{i:02d}"] for i in range(offset, offset + count)]
        offset += count
        props = trimesh.util.concatenate(group).mass_properties
        mass = grams / 1000
        parts.append((mass, props.center_mass, props.inertia * (mass / props.mass)))
    center = sum(m * c for m, c, _ in parts) / review.kg
    tensor = np.zeros((3, 3))
    for mass, com, inertia in parts:
        delta = com - center
        tensor += inertia + mass * ((delta @ delta) * np.eye(3) - np.outer(delta, delta))
    _, center, moments, quat = build._principal_mass(review.kg, center, tensor)
    body = replace(link, kg=review.kg, center=tuple(center), moments=tuple(moments),
                   axes=(quat.GetReal(), *quat.GetImaginary()))
    if review.binding_density is not None:
        (path,) = set(link.material_paths)
        if not path or not path.startswith("/RootNode/PhysicsMaterials/"):
            raise ValueError("Expected one bound physics material")
        material = Sdf.CreatePrimInLayer(layer, path)
        Sdf.AttributeSpec(material, "physics:density", Sdf.ValueTypeNames.Float).default = review.binding_density
    allocation = ", ".join(f"{name} {grams:g} g" for name, _, grams in review.parts)
    basis = (f"SimReady mass audit {package.name} {review.reason} {allocation}. "
             "COM and inertia integrated over existing convex pieces at uniform density within each part.")
    result = replace(package, links=(body,), kg=review.kg, basis=basis)
    gate(result)
    return result


def _reviewed_body(package, source, row, review):
    # Pick the primary collider by size, never use its envelope for a volume estimate.
    path, mesh, binding, density = max(source_meshes(source), key=lambda item: np.prod(item[1].extents))
    evidence = [f"Primary {path.split('/')[-1]} bound to {binding}."]
    material = binding
    if re.search(r"_plastic", package.name) and "__plastic__" not in binding.lower():
        material = "plastic"
        evidence.append(f"ID specifies plastic; use 1050 kg/m³ instead of {density} kg/m³.")
        density = 1050.0
    elif "inbag_" in package.name and density == 950 and "__glass__" in binding.lower():
        material = "plastic"
        evidence.append("Bag and 950 kg/m³ indicate plastic film despite glass label.")
    shell = mesh if review.get("both_walls") else None
    contents = None
    if "content_site" in review:
        (part,) = [
            part
            for part in json.loads(row["source_parts_json"])
            if Path(part["site"]).name == review["content_site"]
        ]
        contents = part["original_kg"]
        evidence.append(f"Upstream contents {review['content_site']} counted once.")
    if "liquid_component_faces" in review:
        # A separate, visually identified liquid component can share a single
        # mesh and glass physics binding with the walls. Never integrate it twice.
        components = mesh.split(only_watertight=False, repair=False)
        (liquid,) = [c for c in components if len(c.faces) == review["liquid_component_faces"]]
        if shell is None or not liquid.is_volume:
            raise ValueError("Cannot separate reviewed liquid component")
        shell = trimesh.util.concatenate([c for c in components if c is not liquid])
        contents = liquid.volume * review["liquid_density"]
        evidence.append(
            f"Liquid {liquid.volume:.9g} m³ at {review['liquid_density']} kg/m³, excluded from shell."
        )
    return replace(
        package,
        material=material,
        shell=shell,
        density=density,
        contents_kg=contents,
        evidence=" ".join(evidence),
        container_part=review.get("container_part", Path(path).name),
    )


def revise(directory, source_tree, row, review, *, write=False):
    """Apply a reviewed correction to its audited parent. Stock stage regenerates the lock."""
    package = from_audit(row)
    spec = (directory / "package.toml").read_text()
    meta = tomllib.loads(spec)
    lock = json.loads((directory / "package.lock.json").read_text())
    override = REVIEWED_MASSES.get(package.name)
    version = row["current_version"] if override else "0.1.0"
    if override and (lock["digest"] != row["current_digest"] or version not in {"0.1.0", "0.1.1", "0.2.0"}):
        raise ValueError("Unexpected reviewed parent")
    if (
        meta["id"] != row["id"]
        or meta["version"] != version
        or meta["attribution"]["physics"]["mass_kg"] != package.kg
        or meta["attribution"]["physics"]["mass_basis"] != package.basis
    ):
        raise ValueError("Audit does not match package")
    for root, files in [
        (directory, lock["files"]),
        (source_tree, lock["external"]["source"]["files"]),
    ]:
        for name, digest in files.items():
            if root == directory and name not in {"asset.usda", "collision.usda"}:
                continue
            if sha256((root / name).read_bytes()).hexdigest() != digest:
                raise ValueError(f"Changed input {name}")
    layer = Sdf.Layer.OpenAsAnonymous(str(directory / "asset.usda"))
    collision = Usd.Stage.Open(str(directory / "collision.usda"))
    densities = json.loads(row["material_density_kg_m3_json"])
    links = tuple(_authored_link(link, layer, collision, densities) for link in package.links)
    package = replace(package, links=links)
    if not override and prior_for(package.name):
        root = re.search(r"@\./(simready_usd/[^@]+)@", layer.ExportToString())[1]
        package = _reviewed_body(package, source_tree / root, row, review)
    result = _reviewed_override(package, override, layer) if override else correct(package)
    if result is None:
        raise ValueError(f"Not eligible: {package.name}")
    for b in result.links:
        attrs = layer.GetPrimAtPath(b.path).attributes
        attrs["physics:mass"].default = b.kg
        if override:
            attrs["physics:centerOfMass"].default = Gf.Vec3f(*b.center)
        attrs["physics:diagonalInertia"].default = Gf.Vec3f(*b.moments)
        attrs["physics:principalAxes"].default = Gf.Quatf(*b.axes)
    next_version = f"0.{int(version.split('.')[1]) + 1}.0" if override else "0.1.1"
    spec = spec.replace(f'version = "{version}"', f'version = "{next_version}"', 1)
    spec = re.sub("^mass_kg = .*$", f"mass_kg = {result.kg!r}", spec, flags=re.MULTILINE)
    spec = re.sub(
        "^mass_basis = .*$",
        lambda _: "mass_basis = " + json.dumps(result.basis, ensure_ascii=False),
        spec,
        flags=re.MULTILINE,
    )
    if tomllib.loads(spec)["attribution"]["physics"]["mass_basis"] != result.basis:
        raise ValueError("Unexpected attribution format")
    if write:
        (directory / "asset.usda").write_text(layer.ExportToString())
        (directory / "package.toml").write_text(spec)
    return result
