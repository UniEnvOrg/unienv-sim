# UFACTORY xArm7

`ufactory_xarm7` is the bare seven-axis arm. It has a 3.5 kg payload,
700 mm reach and a maximum joint speed of 180°/s on every axis. ServoJ
receives commands at up to 250 Hz (4 ms). This is the receive cycle,
not command latency.

## Tool flange

The tool uses an ISO 9409-1-50-4-M6 pattern. The `flange` origin is at the
`end_tool` face on `link7`, with +Z outward. The package rotates the frame
−135° about site Z so the four M6 holes lie on the coordinate axes and the
6 mm locating pin is at +45°. This clocking is **inferred** from the vendor
drawing, not verified against the mesh or a particular arm.

The initial **0.1.0** model uses the Menagerie colliders without a wrist
refit.
