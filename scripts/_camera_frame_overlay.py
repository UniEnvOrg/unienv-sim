"""Nominal camera poses for Frame sheets; never infer lenses from a mesh."""
from unienv_sim.assets.manifest import read_local_package


def declared_optics(asset, metadata):
    """Resolve camera interface frames in the same home-pose coordinates as G13."""
    from unienv_sim_assets.publish import frame as g13

    direct = (metadata.get("metadata") or {}).get("camera")
    candidates = [("", direct, "")] if direct else []
    if asset.composition is not None:
        from unienv_sim_collection.embodiments import _parts

        for part, path, prefix in _parts(asset):
            if part.interface is None or part.interface.role != "camera" or part.manifest is None:
                continue
            _, doc = read_local_package(part.manifest.path.parent)
            if camera := (doc.get("metadata") or {}).get("camera"):
                candidates.append(("/".join(path), camera, prefix))
    if not candidates:
        return [], None
    poses = g13._frames(asset.ir, asset, g13._home(asset.ir))

    def pose(name):
        tf = poses[name]
        return {"frame": name, "center_m": tf[:3, 3].tolist(), "right": tf[:3, 0].tolist(),
                "down": tf[:3, 1].tolist(), "forward": tf[:3, 2].tolist()}

    overlays = []
    for part, camera, prefix in candidates:
        stereo, sensors = camera.get("stereo"), camera["sensors"]
        if not stereo or camera.get("optical_axes") != "right_down_forward":
            continue  # do not invent a baseline or claim an unsupported axes convention
        lenses = {}
        for side, tag in (("left", "L"), ("right", "R")):
            name = sensors[stereo[side]]["frame"]
            lenses[tag] = {**pose(prefix + name), "sensors": [k for k, v in sensors.items() if v["frame"] == name]}
        mount = (camera.get("mount") or {}).get("frame")
        overlays.append({"part": part, "axes": camera["optical_axes"], "lenses": lenses,
                         "mount": pose(prefix + mount) if mount else None, "baseline_m": stereo["baseline_m"]})
    legacy = "wrist_camera_legacy" if "wrist_camera_legacy" in poses else None
    return overlays, legacy


def _marks(draw, pixel, normal, row, font, dark, *, length, label=True):
    """Draw optical centres, +Z rays and the mechanical mount as a diamond."""
    import numpy as np

    halo = (18, 22, 27) if dark else (251, 252, 253)
    ink = {"L": (82, 240, 235) if dark else (0, 103, 113),
           "R": (255, 168, 229) if dark else (150, 24, 102),
           "M": (254, 212, 106) if dark else (127, 70, 0)}
    entries = row["lenses"].items()
    for name, lens in entries:
        start = np.asarray(lens["center_m"])
        direction = np.asarray(lens["forward"])
        a = np.asarray(pixel(start))
        b = np.asarray(pixel(start + direction * length))
        d = b - a
        dist = float(np.linalg.norm(d))
        color = ink[name]
        if dist > 9:
            draw.line((*a, *b), fill=halo, width=6)
            draw.line((*a, *b), fill=color, width=3)
            u = d / dist
            v = np.array((-u[1], u[0]))
            draw.polygon([tuple(b), tuple(b - 9*u + 5*v), tuple(b - 9*u - 5*v)], fill=color)
        x, y = a
        draw.ellipse((x-5, y-5, x+5, y+5), fill=halo, outline=color, width=2)
        if dist <= 9:
            if direction @ normal > 0:
                draw.ellipse((x-1, y-1, x+1, y+1), fill=color)
            else:
                draw.line((x-2, y-2, x+2, y+2), fill=color)
                draw.line((x-2, y+2, x+2, y-2), fill=color)
        if label:
            draw.text((x-9, y-8), name, anchor="ra", font=font, fill=color, stroke_width=2, stroke_fill=halo)
            if dist > 9:
                draw.text(tuple(b + 5*u + v*5), "+Z", anchor="mm", font=font, fill=color,
                          stroke_width=2, stroke_fill=halo)
    if row["mount"]:
        x, y = pixel(row["mount"]["center_m"])
        draw.polygon(((x,y-6),(x+6,y),(x,y+6),(x-6,y)), outline=ink["M"], fill=halo, width=2)
        if label:
            draw.text((x+9,y+6), "M", font=font, fill=ink["M"], stroke_width=2, stroke_fill=halo)


def overview(draw, pixel, normal, rows, font, dark, span):
    for row in rows:
        _marks(draw,pixel,normal,row,font,dark,length=span*.072,label=False)


def inset_view(row):
    """Optical 3/4 view centred on the authored stereo centres and the mount."""
    import numpy as np

    lens = row["lenses"]["L"]
    right, down, forward = (np.asarray(lens[k]) for k in ("right","down","forward"))
    normal = forward + .75*right - .56*down
    normal /= np.linalg.norm(normal)
    horizontal = np.cross(-down, normal)
    horizontal /= np.linalg.norm(horizontal)
    up = np.cross(normal,horizontal)
    points = [np.asarray(l["center_m"]) for l in row["lenses"].values()]
    if row["mount"]:
        points.append(np.asarray(row["mount"]["center_m"]))
    baseline = float(row["baseline_m"])
    length = max(baseline*.52,.014)
    points.extend(np.asarray(l["center_m"]) + np.asarray(l["forward"])*length for l in row["lenses"].values())
    bounds = np.asarray(points)
    center = (bounds.min(0)+bounds.max(0))/2
    span = max(.050, float(np.ptp(bounds @ up)) * 1.6, float(np.ptp(bounds @ horizontal)) * 1.32)
    return center,normal,horizontal,up,span,length


def inset(sheet, rgb, subject, screen, row, view, palette, font, header_font, dark):
    """Append a legible inset and caption within a 4:3 sheet."""
    import numpy as np
    from PIL import Image, ImageDraw

    x,y,w,h = screen
    center,normal,right,up,span,length = view
    # Lift shadow detail in the diagnostic inset only; the three canonical
    # views, adaptive background, and authored materials are unchanged.
    visible = np.rint(255 * (rgb / 255.) ** .72).astype(np.uint8)
    rgb = np.where(subject[..., None], visible, np.asarray(palette[1], dtype=np.uint8))
    sheet.paste(Image.fromarray(rgb), (x,y))
    draw = ImageDraw.Draw(sheet)
    def pixel(p):
        p = np.asarray(p) - center
        return (x + w*.5 + (p @ right)*h/span, y + h*.5 - (p @ up)*h/span)
    _marks(draw,pixel,normal,row,font,dark,length=length)
    draw.rectangle((x,y,x+w-1,y+h-1),outline=palette[0]["muted"],width=1)
    draw.text((x+12,y+9), "OPTICAL DETAIL · NOMINAL", fill=palette[0]["text"], font=header_font,
              stroke_width=2,stroke_fill=palette[2])
