# KUKA LBR iiwa 14 R820

`kuka_iiwa_14` is a seven-axis arm rated for 14 kg with an 820 mm reach.
Maximum joint speeds from J1 to J7 are 85, 85, 100, 75, 130, 135 and
135°/s. The Sunrise FRI send cycle is 1–10 ms. Multiply that cycle by the
receive multiplier to get the client command period, not command latency.

## Tool flange

The DIN ISO 9409-1-A50 basic flange has seven M6 holes and a 6 mm locating
hole on a 50 mm circle. The package rotates the interface +135° about the
site's outward +Z. This puts the locating pin at +45°, four M6 holes on
the coordinate axes and the other three at 135°, 225° and 315°.

## Flange collider change

In **0.2.0**, the convex hull of the `link_7` visual mesh replaced the
`link7` sphere (60 mm radius, centre at local Z = 1 mm). Axial overshoot
beyond the flange visual dropped from 16 mm to zero.
