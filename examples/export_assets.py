"""Export an asset to every target, per role; export a sampled scene; supply per-backend files."""

from pathlib import Path
import tempfile

from unienv_sim import Asset, ObjectSpec, Pose, RobotSpec, SceneSpec, Uniform
from unienv_sim.assets import export_scene

from _paths import ASSETS

arm = Asset.load(ASSETS / "arm.xml")
out = Path(tempfile.mkdtemp())

for target in ("mjcf", "urdf+glb", "usd", "gltf", "ir-json"):
    result = arm.export(target, out / target)
    print(f"{target:9s} {result.path.name:14s} {len(result.files)} files, loss: {result.loss.features()}")

# Per-role exports: physics leaves out visuals, render leaves out collision and inertia.
physics = arm.export("mjcf", out / "physics", role="physics")
print("physics-only MJCF:", physics.path.name)

# The lossless canonical store: IR JSON plus the files it references. Load it back.
again = Asset.load(out / "ir-json" / "asset.ir.json")
assert again.ir.content_hash() == arm.ir.content_hash()

# A whole scene, sampled for one environment, as one file another tool opens directly.
scene = SceneSpec(0.02,
                  robots=[RobotSpec("arm", arm)],
                  objects=[ObjectSpec("floor", Asset.load(ASSETS / "floor.xml"), fixed=True),
                           ObjectSpec("cube", Asset.load(ASSETS / "cube.urdf"),
                                      pose=Uniform((0.3, -0.1, 0.03, 1, 0, 0, 0), (0.4, 0.1, 0.03, 1, 0, 0, 0)))])
for target in ("mjcf", "usd", "urdf+glb", "ir-json"):
    result = export_scene(scene, target, out / f"scene-{target}", env_id=0, seed=42)
    print(f"scene {target:9s} -> {result.path.name}")

# Hand-tuned per-backend files: "*" stays canonical; the supplied MuJoCo file is checked
# against it (names, tree, FK at random configurations, inertia for physics files).
tuned = Asset.load({"*": ASSETS / "arm.xml", "mujoco:physics": ASSETS / "arm.xml"})
handle = tuned.handle("mujoco", "physics")
print("supplied:", handle.supplied, handle.source_key, handle.consistency)
# Backends without an entry fall back to "*", here the canonical file itself.
print("reference uses:", tuned.handle("reference", "physics").source_key)
