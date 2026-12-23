# FR3 × Robotiq 2F-85

Assembly `0.3.1` uses the published FR3 `0.2.0` and Robotiq 2F-85 `0.3.0`.
Since `0.2.0` the assembly clocks the gripper as on the real DROID platform:
the opening axis lies along `fr3_link7` ±Y, 90° from the Franka Hand finger
axis (`0.1.0` had it along link7 X). The evidence is in
`unienv-sim-audits/fr3-eef-orientation-audit.md`.
The arm is the Menagerie FR3 at the exact digest in the assembly lock. The hand uses eight unmodified external Menagerie STLs,
pinned to `98a70c569c4c1b6da467a20012f766ee1f8dc521`. The vendor open pose
(all-zero `qpos0`) is named `home`, with +Z approach and +X opening from the
left to the right pad. MJX uses the same canonical collision source as MuJoCo
and MJWarp. The seating plane is the vendor base mount's rear face, 7 mm
behind its origin. The assembly keeps both point closures, the driver
equality and the original split tendon and knee springs.

## Physics USD provenance

`0.3.1` regenerates the supplied Newton and OvPhysX USD from the same
pinned parts and removes the retired Kit source. Realization 4 writes both
spring references in degrees (2.62 rad ≈ 150.115°) with `unienvSimSpringUnits`
set to `usd`. It also includes these canonical values missing from the old USD:

- `newton:armature` on all 15 movable joints (FR3 joints 1–4: 0.195; 5–7:
  0.074; gripper drivers: 0.005; other gripper joints: 0.001 kg·m²).
- The `home` keyframe from the assembly recipe.
- Static and dynamic dry friction on FR3 joints 1–7, in N·m:
  `1.137, 1.137, 1.137, 1.137, 0.763, 0.44, 0.248`.
- All four finger pads: `condim=4`, `priority=1`, `solimp=(0.95, 0.99, 0.001, 0.5, 2)`,
  `solref=(0.004, 1)` and torsional friction `0.00513333` on each pad 1 and
  `0.0044` on each pad 2.

To reproduce this assembly-only patch, first cache the public `0.3.0` assembly
and its locked parts. With the Lab 3.1 exporter from `7fc859d88` and a fresh
intake directory, regenerate from the composition, not its supplied USD:

```sh
python - "$WORK/robotiq-intake" <<'PY'
from pathlib import Path
from sys import argv

from unienv_sim import Asset
from unienv_sim_assets import load
from unienv_sim_collection.stage_robotiq import ASSEMBLY, _isaac_usd

ref = (f"hf://UniEnvOrg/unienv-sim-assets/{ASSEMBLY}@0.3.0#sha256:"
       "e4c88ae26bd6ed111203fbe4ac4be6fe242111fe0675a47cb900ec9cac5c29e1")
old = load(ref, strict=True, offline=True)
canonical = Asset.compose(old.composition, name=ASSEMBLY.rsplit("/", 1)[1])
directory = Path(argv[1]) / ASSEMBLY
directory.mkdir(parents=True)
_isaac_usd(canonical, directory)
PY
unienv-sim-assets stage --repo public --out "$WORK/robotiq-stage" \
  --intake "$WORK/robotiq-intake" robots/assembled/fr3__robotiq_2f85
```

Check the generated USD against `package.lock.json`. The vendor mesh hashes
and both required licences are unchanged. The Genesis
triage entries identify only the individual measured failures reproduced by
the [native-only Genesis control](../../../../docs/backends/upstream/repros/genesis-robotiq-equality-drift.md);
they do not count as loaded passes.

## DROID hardware home

`home` follows the nominal, non-randomized hardware reset in
[DROID `RobotEnv` at `33ae6a67`](https://github.com/droid-dataset/droid/blob/33ae6a67274f36d2e29525b86f23a56616ef43a7/droid/robot_env.py#L26-L27):
`[0, −π/5, 0, −4π/5, 0, 3π/5, 0]` radians in FR3 joint order.
[`reset()`](https://github.com/droid-dataset/droid/blob/33ae6a67274f36d2e29525b86f23a56616ef43a7/droid/robot_env.py#L65-L73)
first sends gripper position command `0`, which
[`FrankaRobot.update_gripper()`](https://github.com/droid-dataset/droid/blob/33ae6a67274f36d2e29525b86f23a56616ef43a7/droid/franka/robot.py#L115-L124)
maps to maximum opening. The Robotiq model uses zero on both driver joints and
zero in the remaining passive linkage coordinates at the open configuration.
The standalone FR3 retains its Menagerie home; the assembly overrides it.
