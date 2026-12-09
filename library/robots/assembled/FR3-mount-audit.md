# FR3 mechanical mount audit

## What changed

The FR3 datum is `fr3_link7` +107 mm Z with −45° yaw. The
[Franka Research 3 hardware manual](https://franka.de/hubfs/Hardware%20Manual%20Franka%20Research%203_Arm%20v2.1_R02210_1.3_EN.pdf),
R02210/1.3/EN figure 5.14, gives Ø63 mm seating rim, Ø50 mm pitch circle and
four M6 fasteners. In the pinned Menagerie visual flange the mating surface
ends at datum −0.20 mm. This small modelling difference is not an authored
spacer; all repaired seats are at datum zero, with nominally coincident faces.

`mount_face` is independent of the EEF `mount` and `tcp`: it represents the
actual mating centre, with +Z into the hand. Rigid grafts align these datums,
not the wrist link origins or the lowest point of the rendered model. G13
checks coincidence and normals. The table's legacy axial gaps are measured
from the visual rim to the lowest tool vertex within its radius; they are
not bolt or witness-point measurements. The native column is the minimum
signed MuJoCo collider distance at home across the actual mating pairs using
`mj_geomDistance` (including filtered pairs). Measurements are in millimetres.

| FR3 pairing | Legacy visual gap | Corrected fit and clocking | Native minimum at mate |
| --- | ---: | --- | ---: |
| Allegro | +5.2 | Ø75 stepped riser fills the space, nominally flush at both ends; 50 mm effective projection; native +Z with no extra yaw | 0.00 at hand; +0.16 at FR3 |
| ALOHA | +5.2 | Ø63 × 5 plate fills the intended gap; wrist centred, +90° legacy tool clock retained | 0.00 at hand; +0.16 at FR3 |
| Dex3 | +3.8 | Housing face flush, housing +X along flange +Z; `0.2.0` clocks palm-to-thumb (housing +Y) along flange +Y, the Franka Hand finger axis (simulation fit; `0.1.x` had it along flange +X) | +0.16 |
| LEAP v1 | +40.3 | Dorsal lid centred and nominally flush (ray hits the lid at the datum); retains 180° roll, aligns radial slots; on this planar lid a minimum over mesh *vertices* alone misses its large triangles | −0.035 on a remaining palm proxy at the welded seam |
| Wuji 2.2 | +6.2 | OEM slotted flange flush; flipped +Z into tool and clocked 45° so the diagonal hand slots line up with the FR3 flange's cardinal hole axes | +0.16 |
| Franka Hand | −2.3 | Published pairing unchanged; keyed native seating/spigot, not a floating spacer | −23.2 in conservative fixed collision hulls; not a fit measurement |
| Robotiq 2F-85 (local E2) | −6.8 | Existing coupling rear face now flush; +7 mm translation, no extra spacer; `0.2.0` clocks +135° about the flange Z so the opening axis lies along link7 ±Y as on DROID (`0.1.0`: +45°, along link7 X) | +0.16 (previously −6.84) |

The LEAP native residual is 35 µm on an existing coarse collision envelope,
not visual geometry interference. Its two proxies that originally pierced the
lid by 0.7 mm were clipped only on their outer face (native overlap before
clipping: 0.537 mm). Separately, each active white tip now has an identical
render-only copy while its collider is hidden in group 3. Mesh bytes, appearance
inputs, inertia and tip contacts are unchanged; renderer validation is separate. Except for the intentional Franka spigot, the home visual sample
found no EEF vertex >0.5 mm inside link 6 or link 7 after repair. This is a
home-pose check on model geometry, not a motion sweep or physical fit certificate.
Run `python tools/scripts/audit_fr3_mount.py <assembled ref or manifest>` to
repeat the CPU datum and collision-proxy check.
The two new adapters render as smooth cylinders but use convex 24-sided
round-prism collision meshes (maximum radius undercut 0.33 mm, same planar
faces and solid-cylinder inertia). This avoids MJX-JAX's unsupported
cylinder–mesh contact without disabling any non-welded collision pair.

## Dimensions and sources

- **Allegro:** the pinned Wonik `base_link.stl` wrist plane is `palm.z = −95 mm`.
  The [Inria Allegro support drawing](https://github.com/inria-paris-robotics-lab/allegro_hand_hardware_v4/blob/master/CAD/Allegro_support_v1_1.pdf)
  gives six M3 on Ø30 mm, a Ø22 mm cable opening, and the Ø75 mm base with a
  13.5 mm thickness, 3.5 mm recessed seat and 40 mm stem. The model is an
  Apache-2.0 procedural approximation: solid volumes, no vendor geometry,
  holes or threads. Clocking is a simulation choice, not a Wonik FR3 requirement.
- **ALOHA:** Menagerie's [ViperX gripper prop at the ALOHA pin](https://github.com/google-deepmind/mujoco_menagerie/tree/98a70c569c4c1b6da467a20012f766ee1f8dc521/aloha/assets)
  has a concentric face at `gripper_base.z = −38.7 mm`, with eight ~Ø2 mm
  openings on Ø16 mm measured from the tessellation; no OEM FR3 adapter was
  found. Interbotix's [ViperX model](https://github.com/Interbotix/interbotix_ros_manipulators/blob/main/interbotix_ros_xsarms/interbotix_xsarm_descriptions/urdf/vx300s.urdf.xacro)
  distinguishes the outboard camera bracket from the coaxial wrist prop. The
  thin Apache-2.0 simulation plate uses FR3's Ø63 mm seat and the original
  pairing's 5 mm projection, not claimed vendor adapter dimensions.
- **Dex3:** Unitree's [G1 model at the Dex3 pin](https://github.com/unitreerobotics/unitree_ros/blob/de7f712acbe0b9dde77ca4e1c35183396c2a9b82/robots/g1_description/g1_29dof_with_hand_rev_1_0.urdf)
  joins the right palm at +41.5 mm X and −3 mm Y from the G1 wrist, zero RPY.
  The housing has its rear plane at `housing.x = 0`; the wrist mates on
  this axis. Neither the housing STL nor its mating G1 wrist STL exposes a
  dimensioned fastener pattern. Do not infer ISO compatibility from the flat fit.
- **LEAP v1:** the [official LEAP CAD](https://v1.leaphand.com/leap_cad)
  includes a Franka-pattern dorsal plate. Its 3 mm envelope and 7 mm wide slots
  are already represented by the existing blank lid envelope (not the slot
  cutouts). The [model author](https://github.com/google-deepmind/mujoco_menagerie/pull/91)
  locates the centre 37.5 mm from the top and 59 mm from the flat side; in
  the package's `leap_palm` frame this is (−57.5, −33.25, +11.3) mm. A second
  adapter would double-count the lid. This simulation does not model the bolts.
- **Wuji 2.2:** the vendor [integration guide](https://docs.wuji.tech/docs/en/wuji-hand/latest/hardware-integration)
  and [pinned mount CAD](https://github.com/wuji-technology/wuji-description/tree/4feaeb69bac8e06325b090abfbb3d784a5a9194a/hand2/hand2_2/attachment)
  document the plate already present as `r_mount.STL`. The centre is `(0,0,0)`
  on `mount`, and the slots are diagonal, ~6.6 mm wide over radii 24.5–32.5 mm.
  Rotate these diagonals onto the FR3 axes, whose rim holes are cardinal in
  the canonical flange frame. No duplicate riser is added.
- **Robotiq 2F-85:** the [vendor manual](https://assets.robotiq.com/website-assets/support_documents/document/2F-85_2F-140_Instruction_Manual_Gen_PDF_20190619.pdf),
  §6.1.1, specifies GRP-CPL-062 / 4×M6 on Ø50 mm for an ISO A50 arm. The
  pinned Menagerie coupling has a different set of bores (including four at
  Ø40 mm), so this is a centred simulation fit, not a claim that this mesh
  depicts the A50 hardware. Its Ø~74 mm rear rim is at `base_mount.z = −7 mm`.
- **Franka Hand:** keep the published pairing and its component locks; use the
  official Franka datum and the keyed grip as the unmodified reference.

## Current evidence

The Allegro, ALOHA and Dex3 mechanical-landmark EEFs are `0.1.1`. These are
metadata-only changes; their vendor inputs and model bytes are unchanged.
Allegro and ALOHA must publish their already verified `0.1.0` releases before
their `0.1.1` follow-ups can clear G8. The published Dex3 `0.1.0`, FR3 and
Franka Hand pairing are not redefined.


MuJoCo loaded parity passes on the five corrected digest-pinned assemblies,
with an independent G13 frame pass on each. This is not an all-backend G7
pass. The local Robotiq stage passes the MuJoCo B7 four-bar test including
loaded grasp and masked reset. The Wuji right standalone's existing G13
mirror check reports 5.22 mm vs 4.19 mm tolerance; mount geometry was not
changed. The previous FR3 × Wuji MJX `gave_up` data is historical and must not
be reused for the new digest.

## Clocking (2026-12-09)

The finger axis of each pairing about the flange Z was checked against
real-world references in `unienv-sim-audits/fr3-eef-orientation-audit.md`.
The Franka Hand (finger axis at +45° in `fr3_link7`, flange +Y) matches the
Franka Hand manual. ALOHA, Allegro and LEAP already share that axis. The
Robotiq follows the DROID platform instead (link7 ±Y). Wuji's OEM slot plate
only admits 90° steps on the A50 holes, so it cannot reach the Franka Hand
axis; it is unchanged.
