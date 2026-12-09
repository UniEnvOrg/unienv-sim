# FR3 × Robotiq 2F-85

These public-lane specs stage the hand (`0.2.0`) and its FR3 assembly
together. Assembly `0.2.0` clocks the gripper as on the real DROID platform:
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

The generated Physics USD is a locked intake, not a source mesh or an Isaac
Sim asset. Recreate it with the local audited FR3 stage (the root containing
`robots/parts/arms/fr3/0.2.0/tree`) and the pinned Menagerie Git object store:

```sh
python scripts/prepare_robotiq_intake.py "$FR3_STAGE" "$MENAGERIE_GIT" "$WORK/robotiq-intake"
unienv-sim-assets stage --repo public --out "$WORK/robotiq-stage" \
  --intake "$WORK/robotiq-intake" \
  robots/parts/eefs/robotiq_2f85 robots/assembled/fr3__robotiq_2f85
```

Stage against the public index or same-release stage containing the pinned FR3. The
intake command checks the USD against `package.lock.json`. Stage and verify
check the vendor mesh hashes and retain both required licences. The Genesis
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
