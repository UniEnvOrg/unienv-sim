# The asset model

Every robot and object format loses something: URDF has no tendons, sites or actuators; MJCF importers in other simulators drop PBR maps; USD needs extra schemas for drives. So UniEnv Sim keeps its own lightweight **asset IR** and treats files as import and export targets.

**`Asset` = the IR imported from any format + structured overrides**, handed to each backend through lazy per-role handles.

## The asset IR

`AssetIR` (in `unienv_sim.assets`) is a frozen dataclass tree:

| Part | Classes |
| --- | --- |
| Kinematic tree | `Link`, `Joint` (revolute, continuous, prismatic, fixed, spherical, floating, planar; limits, damping, friction, armature, default position), `Frame` (sites, TCPs, camera mounts) |
| Inertia | `Inertial` per link, flagged as from the file or computed |
| Geometry | `VisualGeom` and `CollisionGeom` with `Box`, `Sphere`, `Capsule`, `Cylinder`, `Ellipsoid`, `Plane`, `Mesh` (file-backed) and `TriangleMesh` (inline vertices and faces) |
| Materials | `PBRMaterial`: glTF metallic-roughness with base color, metallic-roughness, normal, occlusion and emissive maps |
| Actuation | `Actuator` with physical gains (`kp`, `kd`), limits, control range and gear |
| Constraints | `JointCoupling` (mimic joints), `LoopClosure`, `Tendon` |
| Contacts | `CollisionFilter`: named groups, group exclusions and exclude pairs, generalized from the source's bitmasks |
| Provenance | Source file and hash, importer version |

`ir.links` and `ir.joints` are in canonical order. That order defines the joint and body order of the entity's [state](state.md) on every backend.

You can author an IR directly and wrap it with `Asset(ir)`; [Getting started](../getting-started.md) does this for a two-link arm.

### Compliant contact

A single rigid object with positive mass can declare a force spring and damper
**per contact point** in `package.toml`. This changes every collision on that
body, including fingertips, not just the support surface. Do not mix it with
material-class defaults, nonzero restitution or native solver tuning.

```toml
[physics.compliance]
stiffness = 250.0  # N/m per point
damping = 2.0     # N·s/m per point
priority = 2
impedance = 0.6
```

For an unscaled body of mass *m* at constant impedance *d*, the MuJoCo mapping
uses `solref = -(1-d)/m * (stiffness, damping)` and equal `solimp` endpoints.
Use the **elliptic** cone on MuJoCo and MJWarp. For friction coefficient μ and
`condim=3`, a flat, aligned, fixed-table fixture gives a pyramidal/elliptic
static slope ratio of `2*impratio/(μ²*(1+μ²))`: about 4.08 at μ=0.6 and
`impratio=1`, ten times that at `impratio=10`. Priority wins against a
lower-priority table, including for friction. Explicit contact pairs, other
manifolds, mass overrides and scaling invalidate this calibration.

The sponge packages record the **whole pad** 0–5 mm slope and the number of
points at 5 mm in `attribution.physics.compliance`. As a scale check, the
[Recticel Sweepex S 28 EF](https://recticelflexiblefoams.com/consumergoods/products/sweepexr.html)
40% compression stress of 3.2–4.2 kPa gives 1.44–1.89 N/mm for a 60 × 90 × 30 mm
pad. This is a secant estimate, not a wet-sponge measurement. The colliders
represent the uncompressed shape. Around 5–10 N, overlap of several mm
(roughly 5 mm) models compression; the visual mesh does not deform.

USD exports carry the MuJoCo fields as `mjc:*` for Newton and force-mode
`PhysxMaterialAPI` stiffness and damping. Parity checks the generated values,
not equality of the force curves: PhysX manifold counts and effective
stiffness differ. Recheck the hold and pinch after changing engines.

### Passive joint springs

A scalar hinge or slide can author `Joint.stiffness` and `Joint.springref`.
The native restoring effort is `stiffness * (springref - q)`, independent of
joint damping, actuators, and the initial position. Units are N·m/rad and rad
for hinges, or N/m and m for slides. The rest position may be outside the
joint limits, for example to preload a linkage. No command channel is added.

MJCF uses the native `stiffness` and `springref` fields. URDF transports them
through Gazebo's `springStiffness` and `springReference` joint extension;
plain URDF readers may ignore it. USD keeps `mjc:stiffness` per radian or metre.
`mjc:springref` is in metres for slides and follows `mjc:compiler:angle`
for hinges (degrees by default). New exports mark those joints with
`unienvSimSpringUnits = "usd"`. On older unmarked UniEnv joints the importer
preserves raw radians. The USD importer also accepts a force drive marked
`unienvSimPassiveSpring` as a passive spring, rather than guessing that an
ordinary position drive is passive.

Genesis uses its native zero-rest stiffness when possible, or binds a
position drive to a fixed rest on an unactuated joint. OvPhysX uses a
fixed force drive on an unactuated joint. If a spring needs an independent
drive which is already occupied by an actuator, the build reports a typed
refusal. Newton uses a separate native passive term even on actuated joints.
The portable scalar representation does not attempt to approximate nonlinear
or multi-DoF springs; the importer reports the loss when leaving native MJCF.

## One IR from any format

`Asset.load(path)` picks an importer by file type. Importers are plugins (`unienv_sim.asset_importers`); the core registers:

| Format | Importer | Notes |
| --- | --- | --- |
| URDF | `urdf` | Mimic joints become couplings. With the `mesh` extra, missing inertials are computed from collision meshes. |
| MJCF | `mjcf` | Through MuJoCo's own `MjSpec` loader (the `mjcf` extra), so defaults and includes resolve exactly as in MuJoCo. The compiled world is the root link. |
| USD (`.usd`, `.usda`, `.usdc`, `.usdz`) | `usd` | UsdPhysics articulations, joints, collision and mass, UsdPreviewSurface, OmniPBR and OmniGlass materials, through the composed stage (the `usd` extra). |
| glTF (`.gltf`, `.glb`) | `gltf` | The default scene as one rigid, file-backed asset (the `mesh` extra). |
| IR JSON | built in | `asset.ir.json`, written by the `ir-json` exporter. Lossless. |

Invalid authored mass properties are kept as imported and reported. `repair_inertia(ir)` is an opt-in repair: it recomputes only invalid inertials from collision volumes at uniform density, preserving positive authored masses, and returns diagnostics for what it changed or could not.

Every import returns structured diagnostics, like a compiler's: a severity, a stable code, the file, line and element path, and a hint. Recoverable problems are warnings with a stated fallback; unrecoverable ones raise `AssetError` carrying every diagnostic gathered. See [Importing assets](../guides/importing-assets.md).

## Overrides

`AssetOverrides` patches the imported IR with structured objects: link masses and materials, joint damping, actuator gains, geoms, extra frames, collision filters, a uniform scale. Targets are addressed by name or by a `re:` regular expression; a key that matches nothing is a warning. Overrides are plain data and serialize with the scene. See [Asset overrides](../guides/asset-overrides.md).

## One file, or one per backend

An asset can be a single file, or a mapping from backend to file:

```text
Asset.load({"*": "arm.xml", "mujoco:physics": "arm_tuned.xml"}, canonical="*")
```

The canonical source (`"*"` by default) defines the IR, the joint and body order and the state space every backend agrees on. The other files are **hand-tuned overrides of the generated exports**, used verbatim by the backends they name. Keys are a backend (`"mujoco"`), a backend family, either with a role suffix (`":physics"`, `":render"`), or `"*"` / `"*:render"` as fallbacks. An unknown key is an error listing the installed backends, so a typo can't fall through to the fallback.

Each supplied file is checked against the canonical IR when loaded: joint and body names (or explicit `joint_map` / `body_map` aliases), tree structure, forward kinematics at random configurations, joint limits, and inertia for physics files. A mismatch is an error; `strict=False` downgrades it to a load-time warning. Whether the source can be selected still depends on the role and checks below.

To supply different colliders for a physics backend, set `strict: false` on its manifest source (or pass `strict_sources={"mjx:physics": False}` to `Asset.load`). Family and wildcard lookup still apply, but render consumers never use a physics variant. Shape replacement and decomposition are allowed; changed visuals, incompatible state layout, and contact-topology changes (including adding a link's first collider or removing its last) are refused. Strict sources compare mesh contents and their linked files, not the location of the source.

When converting an opted-in source, core substitutes only the colliders and keeps canonical dynamics. When using a native source as supplied, core keeps the values read back from that source, reports non-geometry differences (such as mass, gravity compensation, or spring rest positions) with their actual values, and marks them `approximated`. The `assets` section of the build report names both sources and records per-link hull volumes and sampled signed-distance differences for single solid colliders. For decompositions, volumes are labelled as convex-envelope volumes, and piecewise distance is marked unmeasured. The measurements describe the change; they are not acceptance thresholds.

For a composition, MuJoCo, MJWarp, and MJX prefer a supplied composed source. If every selected physics part is native MJCF, they attach the parts in memory with one collision namespace and the recipe's merged keyframes. Mixed formats, native name aliases, and collider-group overrides use one generated MJCF from the graft; a part whose import already lost physics features cannot take that path. The build report names the selected path and why it was used. Native and generated realizations are checked at build time, with the same reported export losses as standalone assets. Use `strict=False` on a composition to warn about a realization mismatch instead of refusing it. Hosted builds run the same check on the simulator host. Native MJCF `<pair>` contacts and their parameters are preserved by native attachment and reported separately from the portable collision filter; a supplied MJCF is checked against them, and generation refuses a part that would lose them.
Isaac Lab Newton and OvPhysX prefer a supplied composed USD. Otherwise they reference the selected part USDs in one in-memory stage, author a fixed joint for each mount, and apply the graft's shared collision rules. The adapter checks the composed stage at build time and authors the final articulation root for the chosen runtime. If reference assembly cannot express the recipe, the build report explains why it used one generated USD instead.

## Lazy per-role handles

A backend never receives finished files. It gets two `Assets` mappings, one per role, of lazy `AssetHandle`s:

| Handle member | Returns |
| --- | --- |
| `handle.ir` | The selected role representation with build-time overrides; native physics variants expose the values read back from the selected source |
| `handle.file(target)` | A file for an exporter target (`"mjcf"`, `"urdf+glb"`, `"usd"`, `"gltf"`, `"ir-json"`): the supplied file if its format matches, otherwise a generated export |
| `handle.proxy(target)` | An untextured proxy variant (for a physics backend's own debug viewer) |
| `handle.loss(target)` | The loss report of that export |
| `handle.supplied`, `handle.source_key`, `handle.consistency` | Whether a hand-tuned file is used, which key it came from, and its consistency report |

Exports happen on first access and are cached under `$XDG_CACHE_HOME/unienv_sim/exports` (default `~/.cache/unienv_sim/exports`), keyed by content. A backend used only for physics that never asks for visuals never pays for them. Generated exports are stripped per role: physics exports leave out visuals and textures, render exports leave out collision geometry and inertia. Supplied files are used as they are; a backend that uses a supplied file must apply `handle.overrides` itself.

## The canonical IR JSON

`asset.export("ir-json", out_dir)` writes `asset.ir.json` plus the meshes and textures it references, with their original reference strings. It holds everything the IR holds, so it is the lossless storage format: `Asset.load("out/asset.ir.json")` gives back an IR with the same `content_hash()`. It always includes both roles.

## Exports and loss reports

`asset.export(target, out_dir, role=None)` writes one of the registered targets and returns an `ExportResult` with the main `path`, every file written, a `LossReport` of what was dropped or approximated, and diagnostics. `export_scene(scene, target, out_dir, env_id=0, seed=...)` writes a whole sampled scene. See [Exporting assets and scenes](../guides/exporting.md) for the targets and their limits.

## Robustness: the asset corpus

Importers have to survive the assets people actually publish. `python -m unienv_sim.assets.corpus` runs collections of published assets through import, validation, export and re-import, each in its own process, and compares the result with a previous run. It is the regression gate for importer and exporter changes; see [Running the asset corpus](../guides/asset-corpus.md).
