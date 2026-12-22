"""Build the CC0 tabletop litter in library/objects/props; run `stage` to lock it.

Dimensions and modelling coordinates are millimetres. Write metre-scale OBJ
and MJCF. Mass and full inertia come from the closed material solids, never
from the padded or overlapping contact shapes. Python 3.12, NumPy 2.3.5,
trimesh 5.2.2, SciPy 1.18.1 and Pillow 11.3.0; no downloads or fonts.
"""

import json
import xml.etree.ElementTree as ET
from argparse import ArgumentParser
from math import atan2, cos, pi, sin
from pathlib import Path

import numpy as np
import trimesh
from PIL import Image
from scipy.ndimage import gaussian_filter

METALS = (
    "Engineering ToolBox, Metals - Densities, https://www.engineeringtoolbox.com/metal-alloys-densities-d_50.html"
)
POLYMERS = "Plastics International material data sheets, nominal specific gravity; https://www.plasticsintl.com/technical-resources/material-data-sheets"
PAPER = "Nominal stock 80 g/m² at 100 µm (800 kg/m³); apparent density by ISO 534 thickness / grammage convention."
# rho in kg/m³, sliding contact parameter and the source for each estimate.
DENSITY = {
    "copper": (8960, METALS),
    "nickel": (8900, METALS),
    "brass": (8500, METALS),
    "steel": (7850, METALS),
    "PP": (905, POLYMERS),
    "ABS": (1050, POLYMERS),
    "paper": (800, PAPER),
    "rubber": (
        930,
        "Natural rubber, specific gravity 0.93; https://www.britannica.com/science/rubber-chemical-compound",
    ),
    "biscuit": (
        470,
        "FAO/INFOODS Density Database v2, Biscuits 0.41–0.53 g/ml, midpoint as apparent density. https://www.fao.org/4/ap815e/ap815e.pdf",
    ),
    "potato": (
        390,
        "Segnini et al., Volume Measurement Method of Potato Chips, Fig. 3 (0.38–0.45 g/ml), https://doi.org/10.1081/JFP-120022494",
    ),
}
UF = "UF EML2322L, friction coefficient summary, dry wood: https://web.mae.ufl.edu/designlab/Class%20Projects/Background%20Information/Friction%20coefficients.htm"
FRICTION = {
    "metal": (
        0.30,
        "Dry wood on metal 0.20–0.60; lower range for smooth finishes. https://www.engineersedge.com/coeffients_of_friction.htm",
    ),
    "plastic": (0.40, "Hard plastic. " + UF),
    "rubber": (0.70, "Hard rubber. " + UF),
    "paper": (
        0.28,
        "Blau, Appendix: Static and Kinetic Friction, Table 5, copier paper / paper static 0.28 as a cellulose surface proxy; not measured on a desk. ASM Handbook 18.",
    ),
    "food": (
        0.367,
        "Dry starch proxy, not measured on this snack: Tabatabaeefar, Moisture-dependent physical properties of wheat, Table 2, wheat on plywood at 0% d.b. https://www.international-agrophysics.org/pdf-106749-37591",
    ),
}


def loop(r, z, n=64, *, ripple=0.0, lobes=0):
    a = np.arange(n) * (2 * pi / n)
    radius = r + ripple * np.cos(lobes * a)
    return np.array([radius * np.cos(a), radius * np.sin(a), np.full(n, z)]).T


def loft(rings, hollow=False):
    """Join CCW cross sections; optionally close back onto the first (a bore)."""
    n = len(rings[0])
    vertices = np.vstack(rings)
    faces = []
    for row in range(len(rings) - int(not hollow)):
        base = row * n
        other = (base + n) % len(vertices)
        for i in range(n):
            j = (i + 1) % n
            faces.extend(((base + i, base + j, other + j), (base + i, other + j, other + i)))
    if not hollow:
        for start, sign in ((0, -1), (len(vertices) - n, 1)):
            idx = len(vertices)
            vertices = np.vstack((vertices, vertices[start : start + n].mean(axis=0)))
            faces.extend((idx, start + i, start + (i + sign) % n) for i in range(n))
    mesh = trimesh.Trimesh(vertices, faces, process=False)
    assert mesh.is_volume
    return mesh


def turned(*profile, hollow=False, n=64):
    return loft([loop(r, z, n) for r, z in profile], hollow)


def rectangle(w, d, z, radius):
    rows = []
    for i, (x, y) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
        for a in (i + np.linspace(0, 1, 6)) * pi / 2:
            rows.append((x * (w / 2 - radius) + radius * cos(a), y * (d / 2 - radius) + radius * sin(a), z))
    return np.array(rows)


def block(w, d, h, z=0.0, corner=0.5, bevel=0.1):
    return loft(
        [
            rectangle(w - 2 * t, d - 2 * t, zz, corner - t)
            for zz, t in ((z, bevel), (z + bevel, 0), (z + h - bevel, 0), (z + h, bevel))
        ]
    )


def tube(r, thickness, h, z=0.0, n=48):
    return turned((r, z), (r, z + h), (r - thickness, z + h), (r - thickness, z), hollow=True, n=n)


def number(values):
    return " ".join(f"{x:.10g}" for x in values)


# Smooth segmented walls without rounding the thread ridges, chamfers or rims.
CREASE_ANGLE_DEG = 30


def corner_normals(mesh):
    """Area-weighted normal of the local smooth faces at each triangle corner."""
    normals = mesh.face_normals
    adjacent = mesh.vertex_faces[mesh.faces]  # face, corner, neighbour; padded with -1
    dots = np.einsum("fi,fcni->fcn", normals, normals[adjacent])
    smooth = (adjacent >= 0) & (dots >= cos(CREASE_ANGLE_DEG * pi / 180))
    smooth |= adjacent == np.arange(len(normals))[:, None, None]
    weighted = normals * mesh.area_faces[:, None]
    total = np.einsum("fcn,fcni->fci", smooth, weighted[adjacent])
    return total / np.linalg.norm(total, axis=2, keepdims=True)


def write_mesh(path, mesh, size=None, *, collision=False):
    # Planar coordinates on the decorated broad faces, a separate planar
    # chart on each side so the edge of a plate has finite UV area too.
    lines = ["v " + number(p / 1000) for p in mesh.vertices]
    if size is not None:
        for i, face in enumerate(mesh.faces):
            points = mesh.vertices[face]
            uv = points[:, :2] / size + 0.5
            if abs(mesh.face_normals[i, 2]) < 0.3:
                axis = np.argmin(abs(mesh.face_normals[i, :2]))
                uv = np.column_stack((points[:, axis] / size[axis] + 0.5, 0.04 + points[:, 2] / 50))
            lines.extend("vt " + number(v) for v in uv)
    if collision:
        lines.extend("f " + " ".join(str(i + 1) for i in face) for face in mesh.faces)
    else:
        lines.extend("vn " + number(n) for n in corner_normals(mesh).reshape(-1, 3))
        for i, face in enumerate(mesh.faces):
            corners = enumerate(face, start=3 * i + 1)
            lines.append("f " + " ".join(f"{v + 1}/{k if size is not None else ''}/{k}" for k, v in corners))
    path.write_text("\n".join(lines) + "\n")


class Prop:
    def __init__(self, key, description, category, noun, phrases, contact, notes):
        self.key, self.category, self.noun = key, category, noun
        self.description = description
        self.phrases, self.notes = phrases, notes
        self.mu, self.friction_source = FRICTION[contact]
        self.parts = {}
        self.contact = []
        self.hulls = {}

    def add(self, name, mesh, substance, colour, roughness=0.45, metallic=0.0, texture=None):
        if name not in self.parts:
            self.parts[name] = ([], substance, colour, roughness, metallic, texture)
        self.parts[name][0].append(mesh)

    def shape(self, name, kind, xyz, size, *, yaw=0.0, roll=0.0):
        fields = {
            "name": name,
            "type": kind,
            "pos": number(np.array(xyz) / 1000),
            "size": number(np.array(size) / 2000),
            "group": "3",
            "rgba": "0 0 0 0",
            "friction": f"{self.mu} 0.00005 0.00001",
        }
        if yaw or roll:
            fields["euler"] = number((roll, 0.0, yaw))
        self.contact.append(fields)

    def ring(self, name, outer, inner, z, h, n, *, x=0.0):
        # Tangent boxes, outer corners on the nominal radius.
        width = 2 * outer * sin(pi / n)
        depth = outer * cos(pi / n) - inner
        assert depth > 0
        for i in range(n):
            a = 2 * pi * i / n
            r = inner + depth / 2
            self.shape(f"{name}_{i}", "box", (x + r * cos(a), r * sin(a), z + h / 2), (depth, width, h), yaw=a)

    def hull(self, name, points):
        self.hulls[name] = trimesh.convex.convex_hull(np.asarray(points))
        self.contact.append(
            {
                "name": name,
                "type": "mesh",
                "mesh": name,
                "group": "3",
                "rgba": "0 0 0 0",
                "friction": f"{self.mu} 0.00005 0.00001",
            }
        )

    def write(self, root):
        folder = root / self.key
        folder.mkdir(exist_ok=True, parents=True)
        doc = ET.Element("mujoco", model=self.key)
        ET.SubElement(doc, "compiler", angle="radian", inertiafromgeom="false")
        asset = ET.SubElement(doc, "asset")
        body = ET.SubElement(ET.SubElement(doc, "worldbody"), "body", name="base")
        ET.SubElement(body, "freejoint")
        masses, files, volume = [], ["model.xml"], {}
        for name, (pieces, substance, rgb, rough, metal, texture) in self.parts.items():
            shape = trimesh.util.concatenate(pieces)
            assert shape.is_volume
            density, _source = DENSITY[substance]
            volume[substance] = volume.get(substance, 0.0) + shape.volume
            masses.append(
                (shape.volume * density * 1e-9, shape.center_mass * 1e-3, shape.moment_inertia * density * 1e-15)
            )
            fields = {
                "name": name,
                "roughness": str(rough),
                "metallic": str(metal),
                "specular": str(0.22 + 0.42 * metal),
                "shininess": str(0.85 - rough * 0.7),
            }
            if texture is not None:
                image, size = texture
                files.append(name + ".png")
                Image.fromarray(np.clip(image, 0, 255).astype("uint8")).save(folder / files[-1], optimize=True)
                ET.SubElement(asset, "texture", name=name, type="2d", file=files[-1], colorspace="auto")
                fields["texture"] = name
            ET.SubElement(asset, "material", **fields, rgba=number((*rgb, 1)))
            files.append(name + ".obj")
            write_mesh(folder / files[-1], shape, None if texture is None else size)
            ET.SubElement(asset, "mesh", name=name, file=files[-1])
        total = sum(m for m, _, _ in masses)
        center = sum(m * c for m, c, _ in masses) / total
        inertia = np.zeros((3, 3))
        for m, c, tensor in masses:
            offset = c - center
            inertia += tensor + m * ((offset @ offset) * np.eye(3) - np.outer(offset, offset))
        ET.SubElement(
            body,
            "inertial",
            mass=f"{total:.11g}",
            pos=number(center),
            fullinertia=number(inertia[[0, 1, 2, 0, 0, 1], [0, 1, 2, 1, 2, 2]]),
        )
        for name, mesh in self.hulls.items():
            files.append(name + ".obj")
            write_mesh(folder / files[-1], mesh, collision=True)
            ET.SubElement(asset, "mesh", name=name, file=files[-1])
        for collider in self.contact:
            ET.SubElement(body, "geom", **collider, solref="0.004 1", solimp="0.95 0.99 0.001 0.5 2")
        for name in self.parts:
            ET.SubElement(
                body,
                "geom",
                name=name + "_visual",
                type="mesh",
                mesh=name,
                group="1",
                contype="0",
                conaffinity="0",
                material=name,
            )
        ET.indent(doc)
        (folder / "model.xml").write_text(ET.tostring(doc, encoding="unicode") + "\n")
        data = [
            f'id = "objects/props/{self.key}"',
            'version = "0.2.1"',
            'kind = "object"',
            "",
            "[frame]",
            'up = "+z"',
            'front = "+x"',
            'origin = "base"',
            "",
            "[sources]",
            '"*" = "model.xml"',
            "",
            "[files]",
        ]
        data.extend(f'"{k}" = "repo:{k}"' for k in sorted(files))
        data.extend(
            [
                "",
                "[licenses]",
                '"**" = "CC0-1.0"',
                "",
                "[attribution]",
                'text = "Original procedural geometry and finishes by UniEnv, dedicated to the public domain under CC0 1.0."',
                'author = "UniEnv"',
                'generator = "scripts/generate_sweep_props.py"',
                f'colliders = "{self.notes}"',
                'contact = "4 ms MuJoCo time constant and 0.95–0.99 impedance match procedural tables to limit impact penetration of thin debris."',
                f'friction = "{self.mu}: {self.friction_source}"',
                'mass_model = "Closed material volumes, including hollows. Aggregate centroid and parallel-axis inertia. Coatings treated as negligible."',
            ]
        )
        for material, v in volume.items():
            rho, ref = DENSITY[material]
            data.extend(
                [
                    "",
                    f"[attribution.solids.{material}]",
                    f"density_kg_m3 = {rho}",
                    f"volume_mm3 = {v:.6f}",
                    f'source = "{ref}"',
                ]
            )
        # Visual extents include curls and relief, not the contact padding.
        bounds = np.array([mesh.bounds for row in self.parts.values() for mesh in row[0]])
        size = bounds[:, 1].max(axis=0) - bounds[:, 0].min(axis=0)
        data.extend(
            [
                "",
                "[metadata]",
                f'description = "{self.description}"',
                f"size_mm = {json.dumps(np.round(size, 3).tolist())}",
                f'name = "{self.phrases[0].capitalize()}"',
                f'noun = "{self.noun}"',
                f'category = "{self.category}"',
                f"language_annotations = {json.dumps(['the ' + self.noun, *self.phrases])}",
                "",
                "[metadata.language_provenance]",
                'source = "authored"',
                'basis = "Shape, size, material and colour of the procedural model."',
            ]
        )
        (folder / "package.toml").write_text("\n".join(data) + "\n")
        print(self.key, round(total * 1000, 4), "g", len(self.contact), "colliders")


def patina(rgb, scale, *, seed=42, metal=True):
    rng = np.random.default_rng(seed)
    fleck = rng.normal(0, 1, (256, 256))
    value = fleck * 1.8 + gaussian_filter(fleck, 7) * 34 if metal else fleck * 4 + gaussian_filter(fleck, 6) * 85
    for _ in range(90):
        x, y = rng.integers(40, 216, 2)
        r = np.arange(rng.integers(3, 36))
        a = rng.uniform(0, 2 * pi)
        value[y + (r * sin(a)).astype(int), x + (r * cos(a)).astype(int)] -= rng.uniform(0, 21 if metal else 35)
    return np.array(rgb) + value[:, :, None], (scale, scale)


def coin(d, h, metal, rgb):
    index = (18, 24, 28).index(d)
    size = ("small", "medium", "large")[index]
    p = Prop(
        f"coin_{index}",
        f"{metal.capitalize()} coin, {d} mm across and {h} mm thick, with a raised rim and concentric relief.",
        "token",
        "coin",
        [f"{metal} coin", f"a {size} {metal} coin", f"the {d} mm coin", "a round token"],
        "metal",
        "One cylinder through the raised rim; face recess and edge chamfers under 0.2 mm.",
    )
    r = d / 2
    disk = turned((r - 0.18, 0), (r, 0.15), (r, h - 0.15), (r - 0.18, h), (r - 0.8, h), (r - 1, h - 0.16), n=96)
    finish = ("disc", disk, metal, (1, 1, 1), 0.445, 0.72, patina(rgb, d))
    p.add(*finish)
    # Non-monetary radial relief. No lettering, numerals or insignia.
    for i in range(24):
        a = i * pi / 12
        bead = turned((0.30, 0), (0.26, 0.09), (0.17, 0.13), n=12)
        p.add("disc", bead.apply_translation(((r - 1.8) * cos(a), (r - 1.8) * sin(a), h - 0.16)), metal, (1, 1, 1))
    for frac in (0.28, 0.48):
        p.add("disc", tube(r * frac, 0.28, 0.10, h - 0.16), metal, (1, 1, 1))
    p.shape("rim", "cylinder", (0, 0, h / 2), (d, h))
    return p


def washer(thread, d, bore, h, square=False):
    r, b = d / 2, bore / 2
    if square:
        p = Prop(
            "nut_0",
            "Thin square steel nut, 14 mm across the flats and 4 mm thick, with a threaded bore.",
            "hardware",
            "nut",
            ["thin square nut", "the threaded nut", "a silver fastener"],
            "metal",
            "Four rectangular flats around a square opening, plus four tangential corner fills for the bore. Thread and chamfers omitted.",
        )
        # Match the circular thread angles to the perimeter of a square.
        rings = []
        for radius, z in ((r - 0.5, 0), (r, 0.45), (r, h - 0.45), (r - 0.5, h)):
            q = loop(1.0, z, 96)
            q[:, :2] *= radius / np.max(abs(q[:, :2]), axis=1)[:, None]
            rings.append(q)
        rings.append(loop(b + 0.38, h, 96))
        for i in range(11):
            rings.append(loop(b + (0.34 if i % 2 else 0), h - 0.35 - i * (h - 0.7) / 10, 96))
        rings.append(loop(b + 0.38, 0, 96))
        shape = loft(rings, True)
        for i in range(4):
            a = i * pi / 2
            c = (r + b) / 2
            p.shape(f"flat_{i}", "box", (c * cos(a), c * sin(a), h / 2), (r - b, d if i % 2 else bore, h), yaw=a)
            a += pi / 4
            p.shape(f"corner_{i}", "box", ((b + 0.52) * cos(a), (b + 0.52) * sin(a), h / 2), (1.04, 2.8, h), yaw=a)
    else:
        p = Prop(
            f"washer_{(8, 12, 20).index(thread)}",
            f"M{thread} flat steel washer, {d} mm outside diameter, {bore} mm bore and {h} mm thick.",
            "hardware",
            "washer",
            [f"M{thread} flat washer", "a steel ring", "the silver washer", f"a {d} mm washer"],
            "metal",
            "Sixteen tangent boxes around the through-hole. Sagitta under 0.36 mm; no hub across the bore.",
        )
        shape = turned(
            (r - 0.18, 0),
            (r, 0.16),
            (r, h - 0.16),
            (r - 0.18, h),
            (b + 0.20, h),
            (b, h - 0.18),
            (b, 0.16),
            (b + 0.18, 0),
            hollow=True,
            n=80,
        )
        p.ring("band", r, b, 0, h, 16)
    p.add("zinc", shape, "steel", (1, 1, 1), 0.445, 0.68, patina((208, 212, 211), d))
    return p


def crown():
    p = Prop(
        "bottle_cap_0",
        "Red enamelled steel crown cap for a 26 mm bottle mouth, with a crimped skirt and plastic liner.",
        "closure",
        "bottle cap",
        ["red crown cap", "the crimped metal cap", "a steel bottle top", "a small 26 mm crown cap"],
        "metal",
        "Top disk and two rows of 16 slender skirt segments; the 21 flutes and tiny rolled edge are averaged. Open beneath.",
    )
    # 26 mm nominal closure, flared edge a little wider than the seat.
    rings = [
        (14.75, 0, 0.60),
        (14.94, 0.32, 0.60),
        (13.53, 3.9, 0.34),
        (13.15, 5.2, 0.06),
        (12.95, 5.7, 0),
        (12.58, 5.96, 0),
        (12.15, 6.1, 0),
        (11.8, 6.03, 0),
        (11.4, 5.94, 0),
    ]
    courses = [loop(r, z, 168, ripple=v, lobes=21) for r, z, v in rings]
    # Start inside the lid and work out to the skirt, then back across the top.
    inside = [loop(r - 0.23, max(0.065, z - 0.21), 168, ripple=v, lobes=21) for r, z, v in reversed(rings)]
    p.add("enamel", loft(inside + courses), "steel", (0.65, 0.029, 0.018), 0.26, 0.14)
    p.add("seal", turned((11.4, 5.02), (11.5, 5.22), (11.5, 5.73)), "PP", (0.84, 0.78, 0.64))
    p.shape("lid", "cylinder", (0, 0, 5.55), (26.0, 1.1))
    # Two courses follow the taper instead of filling the cavity.
    p.ring("hem", 15.25, 14.05, 0, 2.6, 16)
    p.ring("skirt", 14.25, 13.0, 2.6, 2.4, 16)
    return p


def screw(d):
    r, h = d / 2, 11.0 if d == 28 else 13.0
    color, rgb = ("blue", (0.014, 0.185, 0.59)) if d == 28 else ("green", (0.02, 0.33, 0.145))
    p = Prop(
        f"bottle_cap_{1 if d == 28 else 2}",
        f"{color.capitalize()} polypropylene screw cap, {d} mm across and {h:g} mm high, with a ribbed grip.",
        "closure",
        "screw cap",
        [f"{color} screw cap", f"a {d} mm lid", "the ribbed plastic cap", f"the {color} plastic bottle cap"],
        "plastic",
        "One cylinder for the closed end; 16 tangent wall boxes leave the cavity open. Fine knurl, rounded shoulder and inner lands omitted.",
    )
    n = 2 * d
    rings = [
        (r - 1.45, h - 1.2, 0),
        (r - 1.35, 0.14, 0),
        (r - 1.24, 0, 0),
        (r - 0.35, 0, 0),
        (r - 0.10, 0.25, 0),
        (r - 0.10, 1.04, 0),
        (r - 0.28, 1.23, 0),
        (r - 0.28, 1.5, 0),
        (r - 0.16, 1.7, 0.16),
        (r - 0.16, h - 0.86, 0.16),
        (r - 0.2, h - 0.55, 0),
        (r - 0.52, h - 0.16, 0),
        (r - 0.93, h, 0),
        (r - 1.35, h, 0),
        (r - 1.53, h - 0.11, 0),
    ]
    p.add("polymer", loft([loop(x, z, 4 * n, ripple=v, lobes=n) for x, z, v in rings]), "PP", rgb, 0.40)
    for z in (2.1, 5.3):
        p.add("polymer", tube(r - 1.45, 0.5, 0.75, z), "PP", rgb)
    p.ring("wall", r, r - 1.58, 0, h - 1.28, 16)
    p.shape("lid", "cylinder", (0, 0, h - 0.64), (d - 0.6, 1.28))
    return p


def brick(count):
    w, d, h = count * 8 - 0.2, 15.8, 9.6
    color, rgb = ("red", (0.76, 0.027, 0.017)) if count == 2 else ("yellow", (0.94, 0.53, 0.009))
    p = Prop(
        f"toy_brick_{0 if count == 2 else 1}",
        f"{color.capitalize()} ABS interlocking brick with 2 × {count} studs and a hollow underside. Body {w:g} × {d:g} × {h:g} mm.",
        "toy",
        "toy brick",
        [f"{color} toy brick", f"a 2 by {count} brick", "the studded block"],
        "plastic",
        "Four hollow side walls and roof boxes, one cylinder per stud and eight tangent boxes per underside clutch tube. Small mould radii omitted.",
    )
    pieces = [("roof", (0, 0, h - 0.65), (w, d, 1.3))]
    for i in (-1, 1):
        pieces.extend(
            [
                (f"end_{i + 1}", (i * (w / 2 - 0.7), 0, 4.15), (1.4, d, 8.3)),
                (f"side_{i + 1}", (0, i * (d / 2 - 0.7), 4.15), (w - 2.8, 1.4, 8.3)),
            ]
        )
    for name, center, size in pieces:
        p.shape(name, "box", center, size)
        mesh = block(*size, corner=0.22, bevel=0.075).apply_translation(np.array(center) - [0, 0, size[2] / 2])
        p.add("resin", mesh, "ABS", rgb, 0.285)
    for i in range(count):
        x = (i - (count - 1) / 2) * 8
        for j, y in enumerate((-4.0, 4.0)):
            p.shape(f"stud_{i}_{j}", "cylinder", (x, y, h + 0.9), (4.8, 1.8))
            stud = turned((2.4, h), (2.4, h + 1.65), (2.25, h + 1.8), n=32)
            p.add("resin", stud.apply_translation((x, y, 0)), "ABS", rgb)
        if i + 1 < count:
            p.add("resin", tube(3.25, 0.85, 8.3).apply_translation((x + 4, 0, 0)), "ABS", rgb)
            p.ring(f"clutch_{i}", 3.25, 2.4, 0, 8.3, 8, x=x + 4)
    return p


def pen_cap():
    p = Prop(
        "pen_cap_0",
        "Teal plastic pen cap, 40 mm long, resting on a broad pocket clip.",
        "stationery",
        "pen cap",
        ["teal pen cap", "a cap with a pocket clip", "the pen lid"],
        "plastic",
        "Four boxes enclose a hollow rounded barrel with a back plate. Clip blade and heel are boxes; the broad clip rests on the desk and arrests rolling.",
    )
    # Local Z becomes world X, with the open end to the left.
    q = loft(
        [
            rectangle(w, d, x, r)
            for w, d, x, r in [
                (9.1, 6.6, 18.5, 1.8),
                (9.1, 6.6, -20, 1.8),
                (11, 8.5, -20, 2.75),
                (11, 8.5, 18.7, 2.75),
                (10.4, 7.9, 19.5, 2.45),
                (9.4, 6.9, 20, 1.95),
            ]
        ]
    )
    q.apply_transform(np.array([[0, 0, 1, 0], [1, 0, 0, 0], [0, 1, 0, 6.25], [0, 0, 0, 1]]))
    p.add("barrel", q, "PP", (0.008, 0.16, 0.175), 0.27)
    for i in (-1, 1):
        p.shape(f"side_{i + 1}", "box", (-0.75, 5 * i, 6.25), (38.5, 1.0, 5.6))
        p.shape(f"flat_{i + 1}", "box", (-0.75, 0, 6.25 + 3.7 * i), (38.5, 7.7, 1.1))
    p.shape("back", "box", (19.25, 0, 6.25), (1.5, 9.0, 7.0))
    for name, pos, size in [("clip", (0, 0, 0.60), (31.0, 8.4, 1.2)), ("heel", (13.0, 0, 1.60), (5.0, 7.6, 0.8))]:
        p.shape(name, "box", pos, size)
        p.add(
            "blade",
            block(*size, corner=0.85, bevel=0.14).apply_translation(np.array(pos) - [0, 0, size[2] / 2]),
            "PP",
            (0.085, 0.46, 0.43),
            0.33,
        )
    return p


def plate(w, d, t, curve, jagged=False):
    # Sweep a thin rectangular section in Y. Give the two cut ends a fine tear.
    # Add intermediate stations along the bend rather than spanning it by a single quad.
    def face(x, y):
        edge = 0.29 if jagged and round((x / w + 0.5) * 48) % 2 else 0.0
        yy = y * (1 - 2 * edge / d)
        return (x, yy, curve(yy))

    nx, ny = 49, 33
    sheet = np.array(
        [[face(x, y) for y in np.linspace(-d / 2, d / 2, ny)] for x in np.linspace(-w / 2, w / 2, nx)]
    )
    v = sheet.reshape((-1, 3))
    nb = nx * ny
    faces = []
    for i in range(nx - 1):
        for j in range(ny - 1):
            a = i * ny + j
            faces += [(a, a + 1, a + ny), (a + 1, a + ny + 1, a + ny)]
    faces += [tuple(nb + idx for idx in reversed(f)) for f in faces]
    grid = np.arange(nb).reshape(nx, ny)
    boundary = np.r_[grid[:-1, 0], grid[-1, :-1], grid[:0:-1, -1], grid[0, :0:-1]]
    for a, b in zip(boundary, np.roll(boundary, -1)):
        faces += [(a, b, a + nb), (a + nb, b, b + nb)]
    return trimesh.Trimesh(np.vstack((v, v + [0, 0, t])), faces, process=False)


def receipt():
    p = Prop(
        "receipt_0",
        "Curled paper receipt with abstract printed marks on a 32 × 56 mm slip.",
        "paper",
        "receipt",
        ["curled receipt", "a printed paper scrap", "the white slip"],
        "paper",
        "Three boxes, centre flat and both ends sloped up. Rigid 0.36 mm paper scrap; collision thickness 1.10 mm grows upward only to reduce tunnelling.",
    )

    # A heavy coupon, not thermally thin single-ply receipt paper.
    def curve(y):
        return 1.42 * (max(abs(y) - 16.0, 0.0) / 12) ** 2

    shape = plate(32.0, 56.0, 0.36, curve, True)
    rng = np.random.default_rng(864)
    ink = rng.normal(244.0, 2.0, (768, 440, 1)) + np.array([1.0, 0.0, -6.0])
    # Horizontal marks only; no typeface or personal/business data.
    for j in [63, 84, 144, 169, 212, 245, 278, 311, 344, 377, 410, 443, 503, 545, 577, 642, 683]:
        header = j in (63, 84, 642, 683)
        a, b = (104, 336) if header else (37, rng.integers(155, 271))
        for x0, x1 in [(a, b)] if header else [(a, b), (340, 404)]:
            x = x0
            while x < x1:
                width = rng.integers(5, 27)
                ink[j : j + (12 if header else 8), x : x + width] *= rng.uniform(0.21, 0.54)
                x += width + rng.integers(2, 9)
    for j in (118, 474, 611):
        ink[j : j + 2, 32:409] *= 0.39
    p.add("print", shape, "paper", (1, 1, 1), 0.76, texture=(ink, (32.0, 56.0)))
    p.shape("sheet", "box", (0, 0, 0.55), (32, 32, 1.1))
    for i in (-1, 1):
        p.shape(f"curl_{i + 1}", "box", (0, 22 * i, 1.10), (32, 12, 1.10), roll=i * atan2(1.19, 12))
    return p


def sticky():
    p = Prop(
        "sticky_notes_0",
        "Eight yellow sticky notes in a 38 × 38 mm pad with one curling edge.",
        "paper",
        "sticky notes",
        ["yellow sticky notes", "a small note pad", "the stack of paper"],
        "paper",
        "One box around eight bonded sheets of 0.10 mm. Neglect adhesive and the 0.75 mm lift of the top leaf at the unglued edge.",
    )
    for i in range(8):
        sheet = block(38.0, 38.0, 0.1, i * 0.1, corner=0.38, bevel=0.017)
        if i == 7:
            # Unbonded edge, upward curl, without changing the contact plate.
            def lift(y):
                return 0.70 + 0.75 * (max(-y - 10, 0) / 9) ** 2

            sheet = plate(38.0, 38.0, 0.1, lift)
        colour = (0.98, 0.83, 0.135) if i % 2 else (0.88, 0.69, 0.07)
        p.add("lemon" if i % 2 else "shade", sheet, "paper", colour, 0.82)
    p.shape("stack", "box", (0, 0, 0.4), (38.0, 38.0, 0.8))
    return p


def eraser():
    p = Prop(
        "eraser_0",
        "Rectangular pink rubber eraser with rounded edges, 36 × 16 × 8 mm.",
        "stationery",
        "eraser",
        ["pink pencil eraser", "a rubber eraser", "the pink rectangle"],
        "rubber",
        "Box just inside the rounded ends; the millimetre fillet is cosmetic.",
    )
    p.add(
        "gum",
        block(36.0, 16.0, 8.0, corner=1.4, bevel=0.86),
        "rubber",
        (1, 1, 1),
        0.77,
        texture=patina((227, 120, 126), 36.0, metal=False),
    )
    p.shape("gum", "box", (0, 0, 4.0), (35.5, 15.7, 8.0))
    return p


def bake(d, square=False):
    # Layer several spatial scales of browning and model toasted docking holes.
    rng = np.random.default_rng(42 + d)
    y, x = np.mgrid[-1:1:512j, -1:1:512j]
    rad = np.maximum(abs(x), abs(y)) if square else np.hypot(x, y)
    field = rng.normal(0, 1, x.shape)
    tone = field * 7 + gaussian_filter(field, 3) * 87 + gaussian_filter(field, 17) * 720
    tone -= 36 * np.clip((rad - 0.75) * 4, 0, 1)
    holes = (
        [(i * 0.38, j * 0.38) for i in range(-2, 3) for j in range(-2, 3)]
        if square
        else [
            (r * cos(a), r * sin(a))
            for r, n in [(0.0, 1), (0.43, 6), (0.74, 12)]
            for a in np.arange(n) * 2 * pi / n
        ]
    )
    for cx, cy in holes:
        dist = ((x - cx) ** 2 + (y - cy) ** 2) ** 0.5
        tone -= 118 * np.exp(-((dist / 0.037) ** 4)) + 21 * np.exp(-((dist / 0.061) ** 2))
        tone += 20 * np.exp(-(((dist - 0.051) / 0.009) ** 2))
    grains = gaussian_filter((rng.random(x.shape) > 0.9993).astype(float), 1.9)
    tone += 1620 * grains
    base = (221, 156, 81)
    return np.array(base) + tone[..., None] * [0.79, 1.0, 0.74], (d, d)


def cracker(square):
    d, h = (32, 4.0) if square else (36, 4.6)
    name = "square" if square else "round"
    p = Prop(
        "cracker_0" if square else "cracker_1",
        f"{name.capitalize()} cracker with scalloped edges and toasted dimples, {d} mm across and {h:g} mm thick.",
        "snack",
        "cracker",
        [name + " cracker", "a salted biscuit", "the golden cracker", f"the {d} mm {name} cracker"],
        "food",
        "A box" if square else "A cylinder",
    )
    p.notes += " through the dough, ignoring the shallow scalloped edge, salt and printed docking dimples."
    courses = []
    for z, t in ((0.0, 0.62), (0.62, 0.0), (h - 0.64, 0.0), (h, 0.64)):
        if square:
            a = np.arange(144) * 2 * pi / 144
            r = (d / 2 - t - 0.21 + 0.21 * np.cos(40 * a)) / np.maximum(abs(np.sin(a)), abs(np.cos(a)))
            r = np.minimum(r, d * 0.691 - t)
            courses.append(np.column_stack((r * np.cos(a), r * np.sin(a), np.full(len(a), z))))
        else:
            courses.append(loop(d / 2 - t - 0.30, z, 144, ripple=0.30, lobes=24))
    p.add("baked", loft(courses), "biscuit", (1, 1, 1), 0.76, texture=bake(d, square))
    p.shape(
        "biscuit",
        "box" if square else "cylinder",
        (0, 0, h / 2),
        (d - 0.42, d - 0.42, h) if square else (d - 0.60, h),
    )
    return p


def fried_surface():
    # Broad colour variation, caramelised blister rims and occasional dark flecks.
    rng = np.random.default_rng(8977)
    y, x = np.mgrid[-1:1:512j, -1:1:512j]
    field = rng.normal(0, 1, x.shape)
    tone = field * 2 + gaussian_filter(field, 5) * 75 + gaussian_filter(field, 23) * 760
    tone -= 47 * np.clip((np.hypot(x, y) - 0.72) * 4, 0, 1)
    # Warp the toasted spots along irregular folds rather than painting rings.
    u = x + gaussian_filter(field, 4) * 0.105
    v = y + gaussian_filter(np.roll(field, 95, axis=0), 5) * 0.13
    for _ in range(70):
        cx, cy = rng.uniform(-1, 1, 2)
        scale = rng.uniform(0.015, 0.115)
        a = rng.uniform(-0.7, 0.7)
        r = np.hypot((u - cx) * (1.3 + abs(a)), v - cy + a * (u - cx)) / scale
        tone -= rng.uniform(15, 55) * np.exp(-(((r - 0.70) / 0.43) ** 2))
        tone += 16 * np.exp(-((r / 0.66) ** 2))
    tone -= gaussian_filter((rng.random(x.shape) > 0.9995).astype(float), 1.55) * 1020
    return np.array((248, 206, 111)) + tone[..., None] * [0.93, 1.0, 0.75], (45, 33)


def crisp():
    p = Prop(
        "crisp_0",
        "Golden potato crisp with browned blisters and a gentle saddle curve. About 43 mm long and 1.4 mm thick.",
        "snack",
        "potato chip",
        ["curved potato chip", "the golden crisp", "a thin potato crisp"],
        "food",
        "Fifteen convex patches across a shallow saddle with flat contact at both ends. Edge wrinkles and blisters averaged.",
    )
    # Down at the two ends of the long axis, up at the sides. A flat chord
    # along Y at each end keeps the crisp from rocking on two points.
    rings = []
    for y in np.linspace(-15, 15, 61):
        radius = 20.3 * np.sqrt(1 - (y / 15.08) ** 2)
        left = -radius * (1 + 0.032 * sin(1.14 * y) + 0.045 * cos(y * 0.57))
        right = radius * (1 + 0.047 * sin(0.66 * y) + 0.023 * cos(y * 1.37))
        x = np.linspace(left, right, 25)
        yy = y + (0.35 * np.sin(x * 0.9) + 0.46 * np.cos(x * 0.47)) * (y / 15) ** 2
        height = 1.65 * np.maximum(0, 1 - (x / 16) ** 2) ** 2 + 4.4 * (np.maximum(0, abs(yy) - 4.5) / 10.5) ** 2
        height *= 1 + 0.10 * np.cos(x * 0.68 + 0.21 * yy)
        underside = np.column_stack((x, yy, height))
        topside = underside.copy()
        topside[:, 2] += 1.40 + 0.10 * np.cos(x * 0.7 + yy) * np.sin(yy * 0.51)
        rings.append(np.vstack((topside, underside[::-1])))
    p.add("fried", loft(rings), "potato", (1, 1, 1), 0.31, texture=fried_surface())
    for i in range(5):
        for j in range(3):
            patches = np.array(rings[i * 12 : i * 12 + 13]).reshape(13, 2, 25, 3)
            patches[:, 1] = patches[:, 1, ::-1]
            p.hull(f"patch_{i}_{j}", patches[:, :, j * 8 : j * 8 + 9].reshape(-1, 3))
    return p


def collection():
    yield coin(18, 1.5, "copper", (211, 148, 118))
    yield coin(24, 1.8, "nickel", (216, 215, 207))
    yield coin(28, 2, "brass", (219, 191, 127))
    yield crown()
    for d in (28, 38):
        yield screw(d)
    for spec in [(8, 16, 8.4, 1.6), (12, 24, 13, 2.5), (20, 37, 21, 3)]:
        yield washer(*spec)
    yield washer(8, 14, 7.2, 4.0, True)
    yield receipt()
    yield cracker(True)
    yield cracker(False)
    yield crisp()
    yield brick(2)
    yield brick(4)
    yield pen_cap()
    yield eraser()
    yield sticky()


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("library/objects/props"))
    args = parser.parse_args()
    for prop in collection():
        prop.write(args.out)
