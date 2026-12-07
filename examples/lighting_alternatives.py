"""Preview the lighting choices for two camera variants in one world."""

from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from unienv_sim import (
    Alternative, Alternatives, Background, CameraSpec, DistantLight, DomeLight, Intrinsics, Lighting,
    ObjectSpec, PointLight, Pose, SceneSpec, make_world,
)

from _paths import ASSETS


with TemporaryDirectory() as folder:
    # A small lat-long studio map so the example needs no HDRI download.
    studio = str(Path(folder) / "studio.png")
    image = Image.new("RGB", (64, 32), (96, 120, 165))
    image.paste((255, 242, 214), (26, 5, 42, 14))
    image.save(studio)

    sun = DistantLight("sun", illuminance=1000., angle=0.)
    fill = PointLight("fill", pose=Pose((.25, .2, .45)), power=150., cast_shadows=False)
    lighting = Alternatives(
        Alternative(100, Lighting(dome=DomeLight(texture=studio, intensity=140.), lights=()), name="studio"),
        Alternative(50, Lighting(background=Background(texture=studio, intensity=140.),
                                 dome=None, lights=[sun, fill]), name="sky-and-lights"),
        Alternative(0, Lighting(dome=None, lights=[sun]), name="lights-only"),
        select="priority", overrides={"mujoco.gl": "sky-and-lights"},
    )
    cameras = [CameraSpec(name, (64, 64), Intrinsics(80, 80, 32, 32), pose=Pose((0, 0, .3), (0, 1, 0, 0)),
                          outputs={"rgb": f"mujoco.{name}"}) for name in ("gl", "filament")]
    scene = SceneSpec(.02, objects=[ObjectSpec("cube", str(ASSETS / "cube.urdf"), fixed=True)],
                      cameras=cameras, lighting=lighting)
    world = make_world(scene, physics="mujoco")
    try:
        # The plan is available before reset, without a graphics context.
        world.freeze_scene()
        for renderer, selection in sorted(world.render_pipeline.lighting_report().items()):
            choice = selection.to_metadata()
            assert all(item.category in {"exact", "mapped"} for item in selection.fallbacks)
            print(f"{renderer}: {choice['option']} ({choice['priority']})")
    finally:
        world.close()
