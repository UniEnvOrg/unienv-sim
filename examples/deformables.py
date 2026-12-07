"""Hang a sheet from a fixed mount and inspect the same rest mesh in two environments."""
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from unienv_sim import Asset, Attachment, ClothGrid, DeformableMaterial, DeformableSpec, ObjectSpec, Pose, SceneSpec, make_world
from unienv_sim.assets import AssetIR, Box, CollisionGeom, Inertial, Link
from unienv_sim.nodes import export_deformable_mesh


def main():
    mount_asset = Asset(AssetIR("mount", "body", (Link("body", Inertial(1, inertia=(.001, .001, .001, 0, 0, 0)),
                                                       collisions=(CollisionGeom("box", Box((.02, .02, .02))),)),)))
    fixture = ObjectSpec("fixture", mount_asset, fixed=True, pose=Pose((-.3, 0., 1.)))
    sheet = DeformableSpec("sheet", "cloth", ClothGrid((.24, .20), (5, 4)), pose=Pose((0., 0., 1.)),
                           material=DeformableMaterial(thickness=.004, youngs_modulus=20_000, damping=.003),
                           attachments=[Attachment([0, 3], "fixture", "body")])
    world = make_world(SceneSpec(.01, objects=[fixture], deformables=[sheet]), physics="mujoco", num_envs=2)
    try:
        world.reload()
        world.reload_stage2()
        world.after_reload()
        rest = world.rest_geometry("sheet")
        print(f"Rest mesh: {len(rest.vertices)} vertices, {len(rest.elements)} triangles")
        start = world.state()["sheet"]["vertex_pos"].copy()
        for _ in range(80):
            world.step()
        moved = world.state()["sheet"]["vertex_pos"].copy()
        print("Both sheets sag:", np.all(np.min(moved[..., 2], axis=1) < .9))
        with TemporaryDirectory() as folder:
            export_deformable_mesh(world, "sheet", Path(folder) / "sheet.obj", env_id=1)
        world.reset(mask=np.array([False, True]))
        after = world.state()["sheet"]["vertex_pos"]
        print("Only env 1 reset:", np.allclose(after[0], moved[0]) and np.allclose(after[1], start[1]))
    finally:
        world.close()


if __name__ == "__main__":
    main()
