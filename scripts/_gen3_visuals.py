"""Paint the pinned Kinova Gen3 STL triangles without changing any of them.

An OBJ per visual lets the colliders keep using the original STLs. Use the
same UVs for base colour and ORM. Distances in the projections are mm.
"""
from io import BytesIO
from xml.etree import ElementTree as ET

import numpy as np
from PIL import Image


_SIZE = 1024
# sRGB, roughness, metallic. Estimates, not measured optical properties.
_SHELL = ((229, 231, 235), .34, .06)
_BLUE = ((35, 60, 134), .30, .30)
_TRIM = ((99, 107, 119), .46, .12)


def _atlas():
    rows, cols = np.ogrid[:_SIZE, :_SIZE]
    atlas = np.empty((_SIZE, _SIZE, 6), dtype=np.uint8)

    def paint(mask, finish):
        rgb, roughness, metallic = finish
        atlas[mask] = (*rgb, 255, round(255 * roughness), round(255 * metallic))

    paint(..., _SHELL)
    # End view of the bracelet. The mesh has an open socket rather than a
    # flush cover, so put the four countersink marks on its recessed disc.
    x, y = (cols - 512) / 6, (rows - 504) / 6
    r = np.hypot(x, y)
    paint(r < 39, _BLUE)
    paint(r < 29, ((208, 216, 238), .32, .21))
    boss = np.hypot(abs(x) - 21, abs(y) - 12.5)
    paint(boss < 4.5, ((15, 18, 24), .43, .24))
    paint(boss < 2.1, ((155, 161, 174), .25, .80))
    paint(boss < 1.35, ((22, 24, 31), .51, .15))

    # Smoked vision glass and sensor windows on the blank front lens.
    lens = np.hypot(np.maximum(abs(x) - 31.5, 0), y + 61)
    paint(lens < 12.9, ((12, 15, 23), .29, .12))
    paint(lens < 12.1, ((45, 39, 57), .16, .24))
    windows = np.minimum(np.hypot(abs(x) - 27, y + 65), np.hypot(x, y + 56.5))
    paint((abs(x) < 5) & (abs(y + 65) < 3), ((161, 167, 183), .20, .32))
    paint(windows < 1.65, ((10, 11, 18), .24, .12))
    paint(windows < 1.12, ((185, 196, 217), .19, .44))

    # Horizontal swatches: circumferential panel seam, base collar, wrist rim.
    for row in (792, 880, 968):
        strip = abs(rows - row) < 40
        offset = (cols - 512) / 6
        if row != 792:
            paint(strip & (offset < 0), _BLUE)
        paint(strip & (abs(offset) < .55), _TRIM)
        if row == 792:
            paint(strip & (abs(offset) < .32), _BLUE)

    result = {}
    for name, channels in (("rgb", slice(3)), ("orm", slice(3, 6))):
        stream = BytesIO()
        Image.fromarray(atlas[:, :, channels]).save(stream, format="PNG")
        result[f"visual/gen3_{name}.png"] = stream.getvalue()
    return result


# Local Y of the far joint seam and (for transverse joints) its Z centre.
_OUTLET = {
    "shoulder_link": (-10., -128.38),
    "half_arm_1_link": (-194., None),
    "half_arm_2_link": (-9., -210.38),
    "forearm_link": (-194., None),
    "spherical_wrist_1_link": (-14.25, -105.93),
    "spherical_wrist_2_link": (-91.5, None),
}


def _uv(name, corners):
    """Select projections by whole triangle; interpolate the finish per pixel."""
    x, y, z = corners.transpose(2, 0, 1) * 1000
    uv = np.empty((*x.shape, 2))

    def strip(mask, offset, row):
        uv[mask, :, 0] = np.clip(512 + 6 * offset[mask], 40, 984)
        uv[mask, :, 1] = row + .42 * x[mask]

    if name == "base_link":
        strip(slice(None), z - 141, 792)
        strip(z.mean(1) < 95, z - 38.8, 880)
    else:
        wrist = name.startswith(("spherical_wrist", "bracelet"))
        # The orthogonal outlet on some links would otherwise paint a
        # sliver of the inlet seam along the intervening white shell.
        strip(slice(None), np.full_like(z, 50.), 792)
        inlet = np.hypot(x, y).mean(1) < (36 if wrist else 47)
        strip(inlet, z + (14.4 if wrist else 15.98), 792)
        if name in _OUTLET:
            seam, centre = _OUTLET[name]
            if centre is None:
                far = y.mean(1) < seam + 30
            else:
                # Limit transverse seams to the actual joint face; the
                # connecting tube crosses the same plane farther up the link.
                far = np.hypot(x, z - centre).mean(1) < (36 if wrist else 47)
            strip(far, y - seam, 792)
        else:
            strip(z.mean(1) < -39, z + 61.4, 968)
            # Keep the camera's support white; only project onto its front face.
            camera = y.mean(1) < -38
            strip(camera, z, 792)
            front = (z.max(1) < -62.43) & camera
            disc = (np.ptp(z, axis=1) < .01) & (abs(z.mean(1) + 34.5) < .01)
            mask = front | disc
            uv[mask, :, 0] = 512 + 6 * x[mask]
            uv[mask, :, 1] = 504 + 6 * y[mask]
    uv[:, :, 1] = _SIZE - uv[:, :, 1]
    return uv / _SIZE


def _visual_obj(name, stl):
    records = np.frombuffer(stl, dtype=[("normal", "<f4", 3), ("triangle", "<f4", (3, 3)),
                                        ("attr", "<u2")], offset=84)
    triangles = records["triangle"].astype(float)
    uv = _uv(name, triangles)
    vertices, indices = np.unique(triangles.reshape(-1, 3), axis=0, return_inverse=True)
    coords, tex = np.unique(uv.reshape(-1, 2), axis=0, return_inverse=True)
    # Nine significant digits round-trip every binary STL float32 coordinate.
    lines = ["v %.9g %.9g %.9g" % tuple(v) for v in vertices]
    lines.extend("vt %.8f %.8f" % tuple(t) for t in coords)
    for face in np.column_stack((indices, tex)).reshape(-1, 6) + 1:
        lines.append("f %d/%d %d/%d %d/%d" % tuple(face))
    return ("\n".join(lines) + "\n").encode("ascii")


def apply_finish(doc, inputs):
    outputs = _atlas()
    asset = doc.find("asset")
    material = asset.find("material[@name='gen3_finish']")
    for role in ("rgb", "orm"):
        name = f"gen3_{role}"
        ET.SubElement(asset, "texture", name=name, type="2d", file=f"visual/{name}.png")
        ET.SubElement(material, "layer", role=role, texture=name)
    for geom in doc.findall("./worldbody//geom[@class='visual']"):
        name = geom.attrib["mesh"]
        visual = f"{name}_visual"
        path = f"visual/{visual}.obj"
        outputs[path] = _visual_obj(name, inputs[f"assets/{name}.stl"])
        ET.SubElement(asset, "mesh", name=visual, file=path)
        geom.set("mesh", visual)
    return outputs
