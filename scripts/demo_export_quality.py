"""Export and drop each preset in MuJoCo, with CPU-only OSMesa contact sheets.

Run with MUJOCO_GL=osmesa PYOPENGL_PLATFORM=osmesa GALLIUM_DRIVER=llvmpipe.
"""

import argparse
import json
import time
from pathlib import Path
import mujoco as mj
import numpy as np
from PIL import Image, ImageDraw
from scipy.spatial import ConvexHull
from unienv_sim.assets import Asset
from unienv_sim._quality import PRESETS


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "out", type=Path, help="Fresh folder for exports, renders and measurement JSON"
    )
    parser.add_argument(
        "assets",
        nargs="+",
        metavar="NAME=REFERENCE",
        help="Local package directories or asset URIs",
    )
    args = parser.parse_args()
    args.out.mkdir(parents=True)
    measure(args.out, dict(ref.split("=", 1) for ref in args.assets))


def measure(root, assets):
    rows = []
    for name, path in assets.items():
        asset = Asset.load(path)
        original = None
        sheet = Image.new("RGB", (350 * 5, 330 * 2), (242, 242, 242))
        draw = ImageDraw.Draw(sheet)
        for i, preset in enumerate(PRESETS):
            out = root / name / preset
            start = time.perf_counter()
            result = asset.export(
                "mjcf", out, visual_quality=preset, collision_quality=preset
            )
            seconds = time.perf_counter() - start
            spec = mj.MjSpec.from_file(str(result.path))
            # Drop the original free subtree, or add an unactuated free joint to a fixed export.
            if not any(j.type == mj.mjtJoint.mjJNT_FREE for j in spec.joints):
                body = next(b for b in spec.bodies if b.name != "world")
                body.add_freejoint(name="quality_demo_free")
            spec.worldbody.add_geom(
                name="quality_demo_ground",
                type=mj.mjtGeom.mjGEOM_PLANE,
                size=(2, 2, 0.02),
                rgba=(0.5, 0.52, 0.54, 1),
                friction=(1, 0.01, 0.001),
            )
            spec.worldbody.add_light(
                pos=(1, -1, 2),
                dir=(-1, 1, -2),
                diffuse=(0.85, 0.85, 0.85),
                ambient=(0.32, 0.32, 0.32),
            )
            spec.worldbody.add_light(
                pos=(-1, 0.1, 0.75), dir=(1, -0.1, -0.75), diffuse=(0.42, 0.42, 0.42)
            )
            model = spec.compile()
            data = mj.MjData(model)
            mj.mj_forward(model, data)
            visual = [
                g
                for g in range(model.ngeom)
                if model.geom(g).name.startswith("visual_")
                and model.geom_type[g] == mj.mjtGeom.mjGEOM_MESH
            ]
            coll = [
                g
                for g in range(model.ngeom)
                if model.geom_contype[g]
                and model.geom_type[g] == mj.mjtGeom.mjGEOM_MESH
            ]

            def points(g):
                mesh = model.geom_dataid[g]
                start = model.mesh_vertadr[mesh]
                return model.mesh_vert[start : start + model.mesh_vertnum[mesh]]

            def world_points(g):
                return points(g) @ data.geom_xmat[g].reshape(3, 3).T + data.geom_xpos[g]

            tris = sum(int(model.mesh_facenum[model.geom_dataid[g]]) for g in visual)
            corners = [len(ConvexHull(points(g)).vertices) for g in coll]
            textures = [
                (int(w), int(h)) for w, h in zip(model.tex_width, model.tex_height)
            ]
            j = np.flatnonzero(model.jnt_type == mj.mjtJoint.mjJNT_FREE)[0]
            adr = model.jnt_qposadr[j]
            mass = np.r_[
                model.body_mass,
                model.body_ipos.flatten(),
                model.body_inertia.flatten(),
                model.body_iquat.flatten(),
            ]
            if original is None:
                original = mass.copy()
            assert np.array_equal(original, mass), (
                f"{name} {preset}: mass properties changed"
            )
            bounds = np.concatenate([world_points(g) for g in coll + visual])
            size = np.linalg.norm(np.ptp(bounds, axis=0))
            # Lift the lowest collider 10 cm above the plane; render before drop
            # from two angles so left/right texels and outlines can be read back.
            data.qpos[adr + 2] += 0.10 - min(world_points(g)[:, 2].min() for g in coll)
            mj.mj_forward(model, data)
            center = np.mean(
                [
                    np.concatenate([world_points(g) for g in visual]).min(axis=0),
                    np.concatenate([world_points(g) for g in visual]).max(axis=0),
                ],
                axis=0,
            )
            with mj.Renderer(model, height=300, width=350) as renderer:
                from OpenGL.GL import GL_RENDERER, glGetString

                driver = glGetString(GL_RENDERER).decode()
                assert "llvmpipe" in driver, driver
                camera = mj.MjvCamera()
                camera.lookat[:] = center
                camera.distance = size * 1.85
                option = mj.MjvOption()
                option.geomgroup[3] = 0
                for view, (az, el) in enumerate(((130, -23), (35, -44))):
                    camera.azimuth, camera.elevation = az, el
                    renderer.update_scene(data, camera=camera, scene_option=option)
                    im = Image.fromarray(renderer.render().copy())
                    im.save(out / f"view{view}.png")
                    sheet.paste(im, (350 * i, 330 * view + 25))
                    draw.text(
                        (350 * i + 6, 330 * view + 5),
                        f"{preset} — {tris:,} triangles",
                        fill=(0, 0, 0),
                    )
            for _ in range(round(4.0 / model.opt.timestep)):
                mj.mj_step(model, data)
            ground = model.geom("quality_demo_ground").id
            ground_contacts = sum(
                ground in (c.geom1, c.geom2) for c in data.contact[: data.ncon]
            )
            speed = float(np.linalg.norm(data.qvel))
            minz = min(float(world_points(g)[:, 2].min()) for g in coll)
            assert (
                ground_contacts
                and speed < 0.02
                and abs(minz) < 0.003
                and np.isfinite(data.qpos).all()
            ), (name, preset, ground_contacts, speed, minz)
            row = dict(
                name=name,
                preset=preset,
                triangles=tris,
                textures=textures,
                corners=corners,
                time_s=round(seconds, 3),
                rest_speed=round(speed, 6),
                rest_min_z_m=round(minz, 6),
                plane_contacts=ground_contacts,
                driver=driver,
                fallbacks=[
                    dict(item=d.element, detail=d.message)
                    for d in result.diagnostics
                    if d.code == "EXPORT_QUALITY_FALLBACK"
                ],
                loss=[
                    dict(feature=e.feature, item=e.item, detail=e.detail)
                    for e in result.loss.entries
                    if "_quality" in e.feature
                ],
            )
            rows.append(row)
            print(
                name,
                preset,
                tris,
                textures,
                sum(corners),
                len(corners),
                f"{seconds:.2f} s",
                flush=True,
            )
            (root / "report.json").write_text(json.dumps(rows, indent=2))
        sheet.save(root / (name + ".png"))


if __name__ == "__main__":
    main()
