# Genesis 1.5: residual affine drift with authored Robotiq equality tuning

This is a local reference, not a filed issue. Use the Genesis 1.5.0 environment
and a locally staged public Robotiq hand (`robots/parts/eefs/robotiq_2f85/model.xml`,
Menagerie `98a70c56`). Run:

```sh
python docs/backends/upstream/repros/genesis-robotiq-equality-drift.py /path/to/model.xml
```

The script uses native Genesis APIs only for integration. MuJoCo independently
reads the same original kinematics and checks the anchor residual and absence
of contact; it does not step the model. Start at the fixed seed-0 G7 pose,
zero gravity and velocity, 2 ms timesteps, same scalar drive, knee preload
and 100 ms horizon. The two trials hold zero and +0.005 rad command relative
to the drive's initial coordinate. `--mode defaults` changes only the equality
`solref`/`solimp` to the old portable adapter defaults; `--mode near-hard` is a
numerical control, not a proposed change to the asset.

| Equality tuning | Max point gap (μm) | Max affine drift (μrad) |
| --- | ---: | ---: |
| Old adapter defaults | 40.05 | 300.74 |
| Vendor `.005 1` / `.95 .99 .001` | 5.47 | 41.04 |
| Near-hard diagnostic | 1.51 | 0.06 |

With the vendor values transported, the loaded hand gives **5.47 μm / 42.20
μrad**, close to the native-only control; the loaded FR3 assembly gives **5.63
μm / 41.34 μrad**. Point closure is within the existing 10 μm G7 limit. The
separate affine error remains above 10 μrad and is attributable to the native
equality realization, not loss of the authored tuning.

The script also prints the first 2 ms baseline velocity in joint order. The
only coordinate outside G7 tolerance in both the native and loaded hand is
`right_coupler_joint`: **0.01742 rad/s** in native Genesis and **0.01644 rad/s**
through UniEnv, versus **0.00862 rad/s** for the hard-tangent prediction.
Changing only the native equality impedance to near-hard (`--mode near-hard`)
brings that velocity to **0.00864 rad/s**, with the whole eight-DOF vector
then in tolerance. The authored knee preload is applied in all three trials;
the miss comes from the native compliant equality, not a dropped preload.
The sustained check still fails, and the long B7 closure/reset fixture is a
different check.
