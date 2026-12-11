# Running the Asset Corpus

Importers have to survive the assets people actually publish. The asset corpus runs collections of published assets (MuJoCo Menagerie, `robot_descriptions`, Google Scanned Objects, YCB, ...) through the asset pipeline, each asset in its own process, and reports what breaks. It is the regression gate for importer and exporter changes: a change is judged by what newly fails and newly passes on the same corpus.

## Stages

Each asset goes through these stages in order, stopping at the first that fails:

| Stage | What it does |
| --- | --- |
| `import` | File → IR, collecting diagnostics |
| `ir-json` | Optional (`--ir-json`): an exact round trip through the lossless IR JSON |
| `validate` | IR invariants: a connected tree, unique names, valid inertia, ordered limits, referenced files exist |
| `export` | IR → every registered exporter target, for the combined, physics-only and render-only roles (IR JSON once); native file validation runs here |
| `reimport` | Each export → IR again, compared with the first IR: names, tree, joint types and limits, inertia, forward kinematics at random configurations. Targets without an importer report a skip. |
| `load` | Each export loaded by a native loader: `mujoco` (MJCF), `genesis` (URDF + GLB) or `usd` |

`--through STAGE` sets the last stage (default `validate`). Export and later stages need the `mjcf`, `mesh` and `usd` extras; `load` needs the simulators it loads into.

## Command line

```bash
python -m unienv_sim.assets.corpus \
  --source menagerie=path/to/mujoco_menagerie \
  --pattern 'menagerie=franka_fr3/fr3.xml' --pattern 'menagerie=robotiq_2f85/2f85.xml' \
  --workers 4 --out baseline.json
```

| Option | Meaning |
| --- | --- |
| `--source [NAME=]LOCATION` | A local directory or `git:<url>[@<branch-or-tag>]`; repeatable |
| `--pattern NAME=GLOB` | Select files under a named source; repeatable. Without patterns, every URDF, MJCF, USD, glTF and IR JSON file under the source is used (`.xml` only when its root element is `<mujoco>`). |
| `--out PATH` | The JSON report |
| `--compare PATH` | A previous report: print what newly fails, newly passes, was added or removed, or changed stage |
| `--through STAGE` | The last stage to run |
| `--ir-json` | Include the IR JSON round trip |
| `--backend NAME` | The native loaders for `--through load` (repeatable; default: all) |
| `--repair inertia` | Apply `repair_inertia` after import |
| `--strict-features` | Also compare drives, joint slices, collision and PBR properties on reimport |
| `--combined-only` | Check every target, but only its combined role |
| `--continue-partial-exports` | Reimport the targets that exported even if others failed |
| `--workers`, `--timeout` | Parallel processes (default up to 8) and the per-asset timeout in seconds (default 120) |
| `--journal PATH` | Append each completed asset to a JSON Lines file as it finishes |
| `--cache-dir`, `--start-method` | Where `git:` sources are cloned; the multiprocessing start method |

A timeout or crash is an asset failure, not a runner failure: the report records it and the run continues.

## A run

We ran four Menagerie models (FR3, UR5e, Kinova Gen3, Robotiq 2F-85) first through `validate`, then through every stage with MuJoCo loading, compared with the first run:

```bash
python -m unienv_sim.assets.corpus --source menagerie=$MENAGERIE_DIR \
  --pattern 'menagerie=franka_fr3/fr3.xml' --pattern 'menagerie=universal_robots_ur5e/ur5e.xml' \
  --pattern 'menagerie=robotiq_2f85/2f85.xml' --pattern 'menagerie=kinova_gen3/gen3.xml' \
  --workers 4 --out baseline.json

python -m unienv_sim.assets.corpus --source menagerie=$MENAGERIE_DIR  ...same patterns... \
  --ir-json --through load --backend mujoco --workers 4 --out report.json --compare baseline.json
```

The second run prints counts by stage and diagnostic code, then the comparison. A reported `newly_fail` can mean that an asset failed a stage the baseline didn't run.

For example, plain URDF puts each hinge pivot at the child-frame origin. The Robotiq 2F-85's follower pivots are offset from those frames, so the exporter writes `left_follower__pivot` and `right_follower__pivot` with fixed offset joints. It names these additions in the loss report. All three URDF+GLB roles (`both`, `physics`, `render`) report the changed topology as `CORPUS_PARITY_LOSS`, not `CORPUS_PARITY_MISMATCH`. The audit still checks sampled FK after contracting the declared helper links; a wrong offset fails parity. The per-asset diagnostics point to the original MJCF follower joints.

## Loose scanned objects

Use explicit patterns so robot mesh dependencies are not mistaken for
standalone assets. For example, this runs a textured YCB object and a GSO mesh
through the same strict-feature checks as robot assets:

```bash
python -m unienv_sim.assets.corpus \
  --source "gso-mesh=$GSO_DIR" --pattern 'gso-mesh=models/Vtech_Roll_Learn_Turtle/model.obj' \
  --source "ycb-mesh=$YCB_DIR" --pattern 'ycb-mesh=cracker_box/textured.obj' \
  --through reimport --ir-json --combined-only --strict-features --out scanned.json
```

`$YCB_DIR` here is the directory containing `cracker_box/`. `MESH_MTL_NOT_FOUND`
warns when a corpus OBJ refers to an MTL not distributed with it; the OBJ is
still checked as geometry, without borrowing textures from a separate MJCF file.

## The report

`report.json` has `outcomes` (per asset: passed and failed stages, timing per stage, every diagnostic with the stage that produced it), `summary` (the counts printed above), `targets` (outcomes per export target and role) and a `version`. `CorpusReport.from_json(path)`, `.summary()` and `.compare(previous)` (in `unienv_sim.assets.corpus`) give the same from Python, and `run_corpus(sources, stages=...)` runs a corpus programmatically.

## Loaded-simulator parity

Use `assets parity --backends` to compare what a simulator assembled against
an asset's canonical IR. This is separate from portable file parity and the
corpus `load` smoke test. Pass manifest paths or package directories as
positional arguments, and add standalone files or corpus roots with `--source`:

Run the command once per backend. When the backend and canonical importer
share an environment, invoke its Python directly. Otherwise run from an
environment with the canonical importer (MuJoCo 4 for MJCF) and set
`--host-python BACKEND=/ABS/PYTHON`. For example, set `ISAAC_PYTHON` to the
absolute path to Kit's Python and `IMPORT_PYTHON` to the MuJoCo 4 Python:

```bash
"$IMPORT_PYTHON" -m unienv_sim assets parity path/to/hosted-packages \
  --source "$MENAGERIE_DIR" --pattern 'franka_fr3/fr3.xml' \
  --backends isaaclab --host-python "isaaclab=$ISAAC_PYTHON" --device cuda:0 \
  --samples 4 --out reports/loaded-parity-isaaclab.json
```

Each asset/backend pair runs serially in a fresh subprocess, so native
allocators and asset caches cannot accumulate across a sweep. An explicitly
hosted backend starts a separate host for each pair. The worker and host must
be able to read the source packages and shared derivative cache. `--timeout`
limits the worker's runtime. Set `OMNI_KIT_ACCEPT_EULA=YES` where NVIDIA's EULA has been accepted;
otherwise the generic parity CLI reports that Kit could not start. The serial
verification launcher sets this for its approved Kit runs.

For canonical USD, `source_joint_ownership` checks each enabled authored
joint against the rigid bodies that own its relationship targets, before
loading either backend. A mesh or locator under a rigid body is an anchor
frame, not an additional moving link. MuJoCo and OvPhysX also report
`joint_friction` from the native scalar joint properties, not from the source
file or the adapter's cached settings.

The JSON report (`schema: 1`) contains one `reports` row per source/backend
pair. Each has a status, counts by check and outcome, tolerances, and mismatch
or unavailable items with a parity-ladder `category`, a `cause`, and detail.
`failure_causes` summarizes failed items, not assets. An explicit adapter refusal
is distinct from a demonstrated upstream limitation. When a typed build refusal
is available, the item retains its rule ID, consumer and refusal code in
`decision`. Discovery can also find
non-standalone MJCF fragments, including include sections which compile into
an empty world. They are retained as `excluded` inputs with a
`non_standalone_candidate` cause. A missing dependency is excluded as an
`asset_defect` only when it resolves to an absent local file. An include exclusion
requires a `<mujocoinclude>` root, a traced `<include>` site, a body-free
overlay with external state/transmission references, or an empty compiled
include section. These are corpus input problems, not simulator mismatches.
Checks without an established explanation remain `unexplained`. The exit
status is nonzero on a mismatch, failed load, or worker interruption. A timed
out or resource-limited pair is marked incomplete and later pairs still run.
To enforce a resource budget, run under an OS memory limit inherited by the
worker and its host. With MJX, disable XLA GPU preallocation if you share the
device (`XLA_PYTHON_CLIENT_PREALLOCATE=false`). The report
is published periodically, after each backend, and at completion. On SIGTERM
it saves every completed pair before exiting. Use `--require-coverage` to
also fail on exclusions or unapproved gaps in coverage. Kit compares cooked
shapes and whether each shape carries a pair-filter identity using a terminal
RepX capture on an owned, disposable load. The eligible pair table is absent
from RepX. It remains `unavailable` (`incomplete` coverage), with a named
upstream reference and a separate cooked shape and filter-membership result.
When collider ownership maps to the live USD stage, the audit also compares the
exact declared collider exclusions. This can detect swapped declarations with
unchanged membership counts, but does not establish the cooked solver's pairs.
If a RepX extension shape lacks a geometry
record, the audit still compares its count and filter membership, and marks
only its geometry unavailable. A matched single convex shape is attributed to
PhysX's GPU complexity cap only when the canonical hull exceeds 64 vertices or
64 polygons and the reduced cooked hull meets both limits. Thin-shape inflation
is a separate finding, with canonical and cooked thickness measured along the
same axis. The report preserves hull counts, volume, sampled signed-distance
residual, and unchanged gates; it does not count an out-of-gate approximation
as a measured pass.
An asset with only documented gaps is
`passed_with_documented_gaps`, not `passed`; verified numerical approximations
are counted as `passed_with_approximation` when no other gaps apply.

For a revision-pinned Linux/NVIDIA sweep, use `scripts/asset_parity_sweep.py`
from a clean checkout. Pass `--source` for each corpus root, `--package` for
hosted manifests, `--gpu-index` for the dedicated 20 GiB verification GPU,
and `--host-python backend=/absolute/path/to/python` for each Isaac backend.
The launcher runs one asset subprocess (plus an isolated host when needed) at
a time, reserves enough VRAM to keep the device below 20 decimal GB available,
and records the observed per-process peaks and commit on each row. An RSS
watchdog terminates a pair at 23.5 decimal GB to leave headroom below the 24 GB
limit between samples. If a dedicated cgroup with `MemoryMax` at or below
24 decimal GB and `MemorySwapMax=0` is already in effect, it provides an
additional kernel-enforced bound; systemd is not required. JSON snapshots
never combine rows from different revisions. Restart an interrupted run with
`--resume` and the same arguments to continue from the last recorded pair.
Resume rejects a changed checkout, settings, or source plan. A budget breach
is a finding.

Reproduce this upstream limitation on a box with the Isaac Lab interpreter:

```bash
OMNI_KIT_ACCEPT_EULA=YES "$ISAAC_PYTHON" -m unienv_sim assets parity \
  --source packages/unienv-sim/src/unienv_sim/conformance/fixtures/box.urdf \
  --backends isaaclab --device cuda:0 \
  --require-coverage --out /tmp/physx-cooked-box.json
```

Expect the cooked geometry check to run and only the eligible collision-pair
table to be `unavailable`. A measured shape/filter-membership mismatch is still
a failure. A separate missing observation still fails strict coverage.

To compare Kit's single-hull and native decomposition modes, export the asset
as an `ir-json` bundle with the standard MuJoCo 4 importer, then use the Kit
interpreter to run `scripts/measure_physx_hulls.py <bundle> --mode hull|default|tight
--out <json>`. Run each mode in a fresh budgeted process. The script measures
initial build/reset time and median synchronized step time and compares solver
pieces from terminal RepX. Its full-vertex coverage and excess distances are
necessary conditions, not proof of equivalence for a union of hulls. The Spot,
Panda hand, and Flexiv examples remained above 1 mm with decomposition, so it
is not the automatic replacement for an over-budget hull. `--mode sdf` probes
signed distances directly from the live GPU solver, including interior/exterior
points. The tuned 384-voxel probe reduced the Spot surface residual to 0.575 mm,
but the signed-distance residual remained 1.573 mm; the default is unchanged.

For a packaged MJCF articulation with a measured GPU convex-cooking error,
Kit alone can opt into a one-to-one SDF overlay. A hashed `package.json`
`attribution.kit_sdf` table maps `link/collider` to the SHA-256 of the
canonical outward hull triangles in the float32 USD transport. The adapter
checks the pinned MJCF closure and the selected USD collider's hull and pose
before changing its representation. It retains collider identities, contact
materials and filter declarations. Arbitrary USD SDF opinions are not given
this exception. G7 checks each local signed field against the hull with
inside/outside controls and a paired Sobol occupancy estimate; 1 mm distance
and 5% volume limits are unchanged. This is sampled evidence, not a global
bound on the field. The raw report still marks the missing cooked eligible-pair
table as unavailable. Release G7 records a pass with an inspection note under
`asset_parity.cooked_collision_pair_table` only if the other checks pass.

A skipped operation (`no_actuators` for a rigid box, for example) is not a missing
observation. `incomplete_causes` counts each cause once per incomplete asset;
these counts overlap if an asset has multiple missing observations. The
coverage causes are:

| Cause | Meaning |
| --- | --- |
| `oracle_pinned_build_unavailable` | The separately built, evidence-only fixed-base diagnostic could not be initialized. It cannot contribute to the original asset’s parity. |
| `coverage` | No verified native pin, no contact-free sampled pose, an observed contact during a perturbation, or a response below resolution. The report names the missing observation; none of these is a measured pass. |
| `oracle_singular_inertia` / `oracle_no_interior_command` | The scalar oracle has no nonsingular canonical inertia or no admissible small-signal perturbation. |
| `oracle_unrepresented_native_drive` | An active native-only drive (such as a plugin) has no verifiable neutral command in the scalar oracle. |
| `inconsistent_step_duration` | The native baseline and excitations ran for different elapsed times and cannot be subtracted. |
| `native_observation_unavailable` | The backend cannot expose the indicated native state, shape, limit or filter. |
| `canonical_representation_gap` | The observed native feature has no canonical equivalent to compare. |
| `native_welded_ownership` | A fixed multi-link assembly is represented as one native body, so per-link pose, inertia, and collider ownership or internal pair eligibility are not observable. |
| `native_zero_inertia_unspecified` | USD MassAPI treats an authored zero diagonal on a fixed root as unspecified in both Isaac runtimes. The measured tensor is recorded, but there is no portable oracle for the substitute. |
| `oracle_geometry_budget` / `oracle_degenerate_hull` | Shape correspondence would exceed the bounded comparison budget, or no solid hull exists. |
| `visual_route_unavailable` / `visual_oracle_unsupported` | Requested RGB/ID output is unavailable, or the asset exceeds the independent raster oracle's finite opaque geometry contract. Visuals not requested are not missing observations. |
| `worker_timeout` / `resource_budget` | The worker or host exceeded its time or resource budget. |
| `unexplained` | No demonstrated cause, including unexpected checker exceptions. This is not a known coverage limitation. |

- FK compares written joint state and native link transforms at the authored
  configuration and deterministic random configurations. The report identifies
  when frames use authored attachment offsets on measured link poses instead
  of native site transforms.
- Native inertia is compared about each link's center of mass, in the link
  frame. Where the backend welds fixed links and exposes the merged body,
  the audit compares its mass, COM, inertia tensor, and pose against the
  canonical welded aggregate; it does not claim separate native link readback.
  Limits refer to scalar position ranges. The actuator probe compares
  the difference between baseline and perturbed velocities after one native
  world step against a linearized canonical rigid-body model. It accounts for
  damping, ideal bounded dry friction, and affine couplings, but not dynamic
  contact. For scalar point loops it solves an interior, loop-feasible pose
  and projects the dynamics into the loop tangent space. It checks full-DOF
  response, spring preload when authored, and travel and closure over a
  100 ms hold. Singular or unsupported loops remain unavailable. Authored
  equality settings can use an independently loaded, digest-pinned MJCF
  reference on MuJoCo, MJWarp, MJX and Newton SolverMuJoCo at the canonical
  source timestep. The audit screens
  deterministic interior poses for contacts
  against an independent CPU MuJoCo collision reference. The deterministic
  candidates intersect joint and position-drive control ranges with affine
  coupling limits. The native same-configuration or stepped observations
  can veto a pose; PhysX and Newton screen for positive solver forces after
  a baseline step. PhysX reports net forces per body; Newton's sensor enables
  the public per-contact force buffer. Neither check establishes that two
  narrowphase implementations produce identical contact sets, and zero net
  force alone is not evidence of no contacts. If a nominal command has too
  little predicted signal, the probe grows it using the canonical generalized
  inertia, drive gains and friction—not by selecting the command that best fits
  the backend. The initial command is capped at 10% of remaining effort; a single retry
  is capped at twice the nominal perturbation, half the available travel, and
  20% of remaining effort. Predictions below resolution still get a measured
  comparison. A corroborated deadband requires measured native effort and
  near-zero native speeds; it remains missing transient coverage. If no
  contact-free pose exists within 128 attempts, the report records exhaustion.
  Only a source-verified isolated native MJCF root pin may contribute a
  loaded result. An internal free-base wrapper has no verified pin; a separate
  surrogate may lower only upward-facing anchored floor planes by 10 mm and
  screen for another 1 mm of clearance. Its findings are diagnostic only.
  Kit opens a fresh process for the surrogate after terminal RepX and never
  resumes operations on the consumed host. A native-only fixed-tendon servo can load verbatim
  even when it has no canonical command. The probe selects an audit-only neutral
  baseline and verifies the fixed-tendon damping against the original MJCF; it reports
  the missing canonical drive separately instead of treating a biased
  friction baseline as a mismatch of the portable drives. A native plugin
  with no verifiable neutral command refuses the transient probe.
  On MuJoCo, MJWarp and MJX JAX, the audit can also test whether native equality or friction
  impedance explains a contact-free discrepancy. It first verifies
  the constraint manifold and friction bounds against the IR and matches
  native resistance rows against an independent forward-position compile of
  the original MJCF. If that evidence cannot certify the resistance, or if the
  real baseline or perturbed step has active contacts or no contact readback,
  the mismatch is not waived. Otherwise a second prediction uses the verified
  impedance with the same canonical inertia, damping, and commanded force. Only a substantially
  better match at a tighter tolerance earns an `approximated` item rather than
  a failure. The report preserves authored and native rows, their residuals, and the measured response;
  no native parameters are modified. Genesis and Isaac Newton retain the measured
  hard-oracle comparison and report that the live same-pose impedance cannot
  be inspected through the public API.
- Collision checks compare convex hull volumes and sample signed Euclidean
  distances in the link frame; they do not establish concave mesh equivalence.
  Pair checks report whether at least one collider pair is eligible between two
  links. Native MJCF `<pair>` overrides contribute to eligibility regardless of
  the masks; their exact geom identities are also checked against the pinned
  canonical file. The portable IR does not verify the pair parameters.
  Backend claims without readable native
  shapes or pairs are unavailable.
- `--visuals` additionally checks an opaque finite-geometry silhouette against
  independent canonical triangle projection. Mean RGB by visual ID is evidence,
  not a color-equivalence claim (lighting and tone mapping are not calibrated).
