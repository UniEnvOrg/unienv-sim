# MolmoSpaces Isaac THOR fixtures

These source recipes use only the [`isaac/objects/thor/20260128` subset at the
pinned Ai2 revision](https://huggingface.co/datasets/allenai/molmospaces/tree/5f802a46816ffc3520e59b5ef49fa8dafee8eeca/isaac/objects/thor/20260128).
Models by the Allen Institute for AI (Ai2), [CC BY 4.0](https://huggingface.co/datasets/allenai/molmospaces/blob/5f802a46816ffc3520e59b5ef49fa8dafee8eeca/README.md#license).
No Objaverse content or alternate dataset subsets are inputs. Each recipe has a
NOTICE and records the source, modifications and physics estimates.

`asset.usda` retains the selected `_mesh` variant's visual geometry, textures
and (for the original pilot) collision shapes. It orients the asset to +Z up and +X front, swaps the USD
joint endpoints and local frames, and negates scalar coordinates and stops.
The empty exporter datum body is removed and any affected parent anchor is
re-expressed in the physical base frame. The world pose and physical contact
geometry are not recentered at the floor. For these fixtures the reference
pose is near the upper stop, so in a room `initial_open: 1` means closed; the
fraction is defined in canonical limit order, not according to the door state.

The source specifies no physical-link masses. Category totals are estimated
from the cited product specifications. Mass, COM and inertia are integrated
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
