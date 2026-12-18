# Universal Robots UR5e

`universal_robots_ur5e` is the bare six-axis collaborative arm. It has a
5 kg payload, 850 mm reach and a 180°/s speed limit on every joint. RTDE
output runs at up to 500 Hz (2 ms). This is an output cycle,
not command latency.

## Tool flange

The ISO 9409-1-50-4-M6 flange has four M6 holes on a 50 mm bolt circle.
In the package's `flange` frame the holes lie on the coordinate axes and
the 6 mm locating pin is at +45°. The origin is the nominal attachment
point at Y = 100 mm on `wrist_3_link`, not the end of the simplified mesh.

## Wrist collider changes

- **0.2.0:** The convex hull of the `wrist3` visual mesh replaced the
  `wrist_3_link` cylinder (40 mm radius, 40 mm long). At 5 mm behind the
  flange the outer radius dropped from 40 to 34.34 mm. Axial overshoot
  beyond the visual dropped from 1.065 mm to zero. The hull ends 1.065 mm
  behind the nominal face.
- **0.3.0:** Three convex hulls, one per `wrist2` visual mesh, replaced both
  40 mm radius capsules on `wrist_2_link`. The maximum extent along flange
  +Z moved from the flange plane to 46.852 mm behind it. Axial overshoot
  beyond the `wrist_2` visual dropped from 46.852 mm to zero.
