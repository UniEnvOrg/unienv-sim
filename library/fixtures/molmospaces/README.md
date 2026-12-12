# MolmoSpaces Isaac THOR fixtures

These source recipes use only the [`isaac/objects/thor/20260128` subset at the
pinned Ai2 revision](https://huggingface.co/datasets/allenai/molmospaces/tree/5f802a46816ffc3520e59b5ef49fa8dafee8eeca/isaac/objects/thor/20260128).
Models by the Allen Institute for AI (Ai2), [CC BY 4.0](https://huggingface.co/datasets/allenai/molmospaces/blob/5f802a46816ffc3520e59b5ef49fa8dafee8eeca/README.md#license).
No Objaverse content or alternate dataset subsets are inputs. Each recipe has a
NOTICE and records the source, modifications and physics estimates.

For the original fixtures and interior doors, `asset.usda` retains the selected
`_mesh` variant's visuals and textures. Original collision shapes are retained
except on the doors. The wrapper orients the asset to +Z up and +X front,
swaps USD joint endpoints and local frames, and negates coordinates and stops.
The empty exporter datum body is removed and any affected parent anchor is
re-expressed in the physical base frame. The world pose and physical contact
geometry are not recentered at the floor. For the original pilot the reference
pose is near the upper stop, so in a room `initial_open: 1` means closed; the
fraction is defined in canonical limit order, not according to the door state.

The source specifies no physical-link masses. The pilot category totals are
estimated from the cited product specifications. Mass, COM and inertia are integrated
per link from its visual shell, counting coincident triangles once, with a
uniform areal density within each fixture. Dry friction and zero restitution
are explicit nominal simulation estimates, not measured material-pair values.
The SKRUVBY cabinet's lacquer-like highlights and apparent creasing can be
reproduced by rendering the original Ai2 USD. The cabinet recipe uses a
nonmetallic board finish and geometric face normals on the hard panels only;
its original texture, UVs, mesh points, faces and colliders are unchanged.

## Reproduce locally

Install the project packages and `zstandard` and `usd-core`. The intake tool
checks the SHA-256 of each pinned compressed THOR member, materializes only the
four selected mesh variants, and removes only a private exporter filesystem
path in each root layer's documentation. It writes the cabinet normals layer
separately. All inputs to staging are accounted for by `package.lock.json`.

```sh
python scripts/prepare_molmospaces_thor_intake.py "$WORK/intake"
unienv-sim-assets stage --repo public --out "$WORK/stage" --intake "$WORK/intake" \
  --target "dir://$WORK/empty-public" --peer-target "dir://$WORK/empty-nc" \
  fixtures/molmospaces/fridge_26 fixtures/molmospaces/ikeacabinet_1 \
  fixtures/molmospaces/microwave_1 fixtures/molmospaces/toaster_1
unienv-sim-assets verify "$WORK/stage" --backends release \
  --target "dir://$WORK/empty-public" --peer-target "dir://$WORK/empty-nc"
UNIENV_SIM_THOR_INTAKE="$WORK/intake" python -m pytest -q scripts/tests/test_molmospaces_thor_intake.py
```

The additional appliance variants `fridge_21`, `microwave_2` and `toaster_2`
are available from the same pinned shard. Select them explicitly with
`--asset Fridge_21 --asset Microwave_2 --asset Toaster_2` when preparing their
intake. Like the first group, they retain their source geometry and textures;
assembly mass estimates and their product-specification references are in the
individual recipes. To reproduce the placement and physics tests for both
sets, prepare a single fresh intake with all seven `--asset` selections.

## Interior doors

Select `--asset Doorway_4 --asset Doorway_10` for the knob and lever variants.
Both are nominal 36-inch leaves with the original frame and two independent
passive hinges. The closed, unturned state is **zero for both joints**, the
upper stop for the door and the lower stop for the handle. The door opens
90 degrees towards -X about the -Y jamb. There is no latch or return spring.
Allow for the casing when sizing a wall cutout: about 1.042 m wide by 2.104 m
high overall, not just the 0.916 m leaf width. Use bounds for floor placement.

The render meshes, source anchors and stops are preserved. Instead of mesh
colliders, the wrappers use box jambs, lintel, panel, spindles and grips, with
relief for the hinge sweep, header and floor. Mouldings and rosettes are not
physical. The opt-in intake test samples both joint ranges together at one
degree intervals, including the end stops, and checks box separation.
The 32 kg assembly estimates are based on component dimensions and assumed
wood and board densities; see each recipe for the calculation.

## Kitchen run adaptations

These are adaptations, not the static THOR cabinets with inferred joints.
The source `Cabinet_Straight_02` supplies the wood finish and pull, the
`Countertop_I_2x2` slab is fitted to each worktop section, and `Sink_7`
supplies the basin. The recipes re-panel the boxes, add usable interiors and
supply new passive joints. Only selected Ai2 USD layers and textures are
needed, fetched from the same pinned THOR shard. For example:

```sh
python scripts/prepare_molmospaces_thor_intake.py "$WORK/kitchen-intake" \
  --asset Cabinet_Base_60 --asset Cabinet_Drawers_60 --asset Cabinet_Sink_80 \
  --asset Cabinet_Corner_120 --asset Cabinet_Wall_60
UNIENV_SIM_THOR_INTAKE="$WORK/kitchen-intake" python -m pytest -q scripts/tests/test_molmospaces_thor_intake.py
```

Place with the bottom of the unit at local Z=0, +X towards the aisle, +Y along
its width. The three straight floor units have their backs at X=-0.341 m and
worktop front edges at X=+0.341 m. Worktops are integrated, 30 mm thick and
level at Z=0.901 m. Align units by this surface, **not** the sink rim (about
8 mm higher). Nominal dimensions in metres:

| Package under `fixtures/molmospaces` | Width | Depth | Travel and placement |
| --- | ---: | ---: | --- |
| `cabinet_base_60` | 0.60 | 0.682 | Two 80° doors, one interior shelf |
| `cabinet_drawers_60` | 0.60 | 0.682 | Three independent 0.44 m pulls |
| `cabinet_sink_80` | 0.80 | 0.682 | Two 80° doors, open basin, no faucet or plumbing |
| `cabinet_corner_120` | 1.20 | 1.20 | Rigid L, 0.682 m deep on each return; open shelves on +X and -Y, wall corner at (-0.60,+0.60) |
| `cabinet_wall_60` | 0.60 | 0.364 | Mount above countertop; 0.85 m tall, two 80° doors |

All joints are closed at zero. The 80° stop keeps the grips inside the unit
width even with neighbours. The opt-in tests compare swept collider envelopes
for every pair of links, including the pull stems and tray walls. Portable
boxes represent individual panels, not filled cabinet interiors. The basin is
approximated by an open rectangular pan and rim. Component density estimates
and collision details are in each package. These adaptations use summed
component mass and inertia, not the appliance pilot's thin-shell rule.

## Dining and living room

```sh
python scripts/prepare_molmospaces_thor_intake.py "$WORK/dining-intake" \
  --asset Dining_Table_203_1 --asset Chair_203_1 \
  --asset Dining_Table_204_1 --asset Chair_203_3 \
  --asset Shelving_Unit_319_1 --asset TV_Stand_223_1
```

Pair the first table with the padded light chair and the second with the
all-wood dark chair. Tables are long along Y; chairs face +X. Table heights
are 748 and 750 mm (the second is raised from its low source height); the
chair seat tops are 507 mm. The rigid fixtures have floor origins. Individual
contact boxes preserve the open spaces under the aprons, on the asymmetric
bookshelf and between the two levels of the TV stand. The recipe masses
come from those components, not the volume of the enclosing box.

## Bedroom

```sh
python scripts/prepare_molmospaces_thor_intake.py "$WORK/bedroom-intake" \
  --asset Bed_3 --asset Bed_17 --asset Nightstand_46 --asset Dresser_96
```

`bed_3` and `bed_17` are single and double beds including rigid bedding;
place their headboards toward -X. `nightstand_46` and `dresser_96` are
companion adaptations, not upstream THOR models of the same names. They
use the respective bed finishes and `Cabinet_Straight_02` pull mesh with
new panelled frames and open drawers. Leave 285 mm and 350 mm respectively
in front of the closed grips for full travel along +X. The opt-in furniture
test checks the complete swept boxes against the frame and other drawers.
