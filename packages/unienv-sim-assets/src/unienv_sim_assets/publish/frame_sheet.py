"""CPU-only MuJoCo front/side/top sheets of the canonical home pose."""
import json
import os
from pathlib import Path
import subprocess
import sys


def generate(asset, findings, work, dest, *, title):
    """Export the canonical asset and render in a clean OSMesa subprocess."""
    from .frame import _home, _home_name

    ir = asset.intrinsic_ir
    if asset.intrinsic_scale != 1 or asset.intrinsic_mass is not None:
        from unienv_sim.assets import Asset

        asset = Asset(ir)
    poses = _home(ir)
    model = asset.export("mjcf", work / "frame-model", visual_quality="lossless", collision_quality="lossless").path
    request = work / "frame-sheet-input.json"
    bounds = findings.get("bounds_m") or [list(p.position) for p in poses.values()]
    request.write_text(json.dumps({"model": str(model), "title": title, "bounds": bounds,
                                   "declared": findings["declared"], "inferred": findings["inferred"],
                                   "home": _home_name(ir)}), encoding="utf-8")
    env = {**os.environ, "MUJOCO_GL": "osmesa", "PYOPENGL_PLATFORM": "osmesa", "CUDA_VISIBLE_DEVICES": "",
           "LIBGL_ALWAYS_SOFTWARE": "1", "LP_NUM_THREADS": "1"}
    proc = subprocess.run([sys.executable, "-m", __name__, str(request), str(dest.resolve())],
                          cwd=work, env=env, capture_output=True, text=True, timeout=60)
    if proc.returncode:
        details = proc.stderr.strip().splitlines()
        raise ValueError("CPU frame sheet failed (OSMesa required): " + ("; ".join(details[-2:]) if details else "no diagnostic"))


def _render(request, target):
    import math
    from xml.etree import ElementTree as ET

    import mujoco
    import numpy as np
    from OpenGL.GL import glGetString, GL_RENDERER
    from PIL import Image, ImageDraw

    spec = json.loads(request.read_text(encoding="utf-8"))
    model = Path(spec["model"])
    doc = ET.parse(model)
    world = doc.find("worldbody")
    bounds = np.array([[0., 0., 0.], *spec["bounds"]])
    center = (bounds.min(0) + bounds.max(0)) / 2
    span = max(float(np.ptp(bounds, axis=0).max()) * 1.32, .02)
    unit = 10. ** math.floor(math.log10(span / 4))
    step = next(f * unit for f in (1, 2, 5, 10) if f * unit >= span / 10)
    axes = np.eye(3)
    views = (("Front (+X)", axes[0], axes[1], axes[2]), ("Side (+Y)", axes[1], -axes[0], axes[2]),
             ("Top (+Z)", axes[2], axes[0], axes[1]))
    def xyz(x):
        return " ".join(map(str, x))
    for i, (_, normal, right, up) in enumerate(views):
        ET.SubElement(world, "camera", name=f"_g13_view_{i}", pos=xyz(center + normal * span * 2),
                      xyaxes=xyz((*right, *up)), projection="orthographic", fovy=str(span))
    # The canonical exporter deliberately hides collider geometry. Only reveal
    # it in this preview when there is no visual representation to render.
    geoms = world.findall(".//geom")
    collision_only = bool(geoms) and all(g.get("group") == "3" for g in geoms)
    if collision_only:
        for geom in geoms:
            geom.set("rgba", ".65 .75 .85 1")
    preview = model.with_name("frame-cameras.xml")
    doc.write(preview)
    m = mujoco.MjModel.from_xml_path(str(preview))
    d = mujoco.MjData(m)
    home = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_KEY, spec["home"]) if spec["home"] else -1
    if home >= 0:
        mujoco.mj_resetDataKeyframe(m, d, home)
    mujoco.mj_forward(m, d)
    size = 360
    out = Image.new("RGB", (3 * size, size + 100), (21, 24, 28))
    draw = ImageDraw.Draw(out)
    draw.text((12, 9), spec["title"], fill="white")
    declared = spec["declared"] or {}
    draw.text((12, 27), "Declared: " + (", ".join(f"{k}={declared[k]}" for k in ("up", "front", "origin", "approach", "open", "side") if k in declared) or "not declared"), fill="white")
    draw.text((12, 45), "Inferred: " + (", ".join(f"{k}={v['nearest_axis']}" for k, v in spec["inferred"].items()) or "insufficient evidence") + f"    Grid {step:g} m", fill="white")
    opt = mujoco.MjvOption()
    opt.sitegroup[:] = 0
    if collision_only:
        opt.geomgroup[3] = 1
    with mujoco.Renderer(m, width=size, height=size) as renderer:
        # OSMesa must report a software implementation; never silently fall back to a GPU.
        renderer._gl_context.make_current()
        driver = (glGetString(GL_RENDERER) or b"").decode().lower()
        if not any(word in driver for word in ("llvmpipe", "softpipe", "swrast", "software")):
            raise ValueError("Frame sheets require a software renderer")
        for i, (label, _, right, up) in enumerate(views):
            renderer.update_scene(d, camera=f"_g13_view_{i}", scene_option=opt)
            rgb = renderer.render()
            renderer.enable_segmentation_rendering()
            segmentation = renderer.render()
            renderer.disable_segmentation_rendering()
            geometry = segmentation[..., 1] == mujoco.mjtObj.mjOBJ_GEOM
            if not np.any(geometry) or not np.any(rgb[geometry]):
                raise ValueError(f"{label}: frame sheet has no visible geometry pixels")
            panel = Image.fromarray(rgb).convert("RGBA")
            overlay = Image.new("RGBA", panel.size)
            ann = ImageDraw.Draw(overlay)
            dx, dy = (float(np.dot(center, axis)) for axis in (right, up))
            def pixel(point):
                return (size * (.5 + (np.dot(point, right) - dx) / span),
                        size * (.5 - (np.dot(point, up) - dy) / span))
            for axis, offset in enumerate((dx, dy)):
                for j in range(math.ceil((offset - span/2) / step), math.floor((offset + span/2) / step) + 1):
                    v = size * (.5 + (j * step - offset) / span * (1 if axis == 0 else -1))
                    ann.line((v, 0, v, size) if axis == 0 else (0, v, size, v), fill=(188, 197, 211, 75))
            point = pixel(axes[0] * 0)
            ann.ellipse((point[0]-3, point[1]-3, point[0]+3, point[1]+3), fill="white")
            for k, color in enumerate(("#ff5757", "#57ff65", "#64afff")):
                end = pixel(axes[k] * span * .13)
                text = "+" + "XYZ"[k]
                if end == point:
                    ann.text((end[0]+5, end[1]+7), text + " out", fill=color, stroke_width=1)
                else:
                    ann.line((*point, *end), fill=color, width=3)
                    ann.text(end, text, fill=color, stroke_width=1)
            out.paste(Image.alpha_composite(panel, overlay).convert("RGB"), (size * i, 69))
            draw.text((size * i + 10, size + 75), label, fill="white")
    out.save(target, format="PNG")


if __name__ == "__main__":
    _render(Path(sys.argv[1]), Path(sys.argv[2]))
