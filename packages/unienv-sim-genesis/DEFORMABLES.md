# Genesis deformables and particles

Raster uses Genesis's native smooth normals by default. For faceted faces, pass
`render_options={"genesis": {"deformable_shading": "flat"}}`. Nyx retains its native
appearance; its dynamic meshes do not expose a portable flat override.


The adapter supports `genesis-world>=1.5.1,<1.8`. State is in world coordinates and uses the
shared canonical vertex order or fixed-capacity particle slots. The backend
preserves cloth and volume simulation topology and particle numbering; rods use a separate FEM beam mesh. A repack into
native frame buffers for masked reset does not change unselected rows.

| Representation | Native implementation | Parity and limits |
| --- | --- | --- |
| Cloth | PBD triangular cloth | **Exact** vertex and triangle IDs, including one-to-one skinning. Native edges and bending constraints; approximate material model (no independent membrane shear). `density * thickness` is areal density, with 1 mm thickness if unspecified. Self-collision is particle-based, not triangle CCD. The native rest-distance exclusion remains within each connected panel; distinct, initially touching panels can collide. |
| Volume | Per-tetrahedron FEM Elastic | **Exact** tetrahedral topology; density, Young's modulus and Poisson ratio map directly. FEM damping is solver-wide. Volume self-collision is refused on this path; see SAP below. |
| Liquid | SPH (default); PBD or MPM via `material.overrides["genesis"]["solver"]` | **Exact** fixed slots. SI viscosity and surface tension map to SPH `mu` and `gamma`; PBD relaxation and MPM's `viscous` flag are not equivalent, so those solvers reject SI viscosity/surface tension. |
| Granular / snow / elastoplastic | MPM Sand / Snow / ElastoPlastic | **Exact** fixed slots, native material models. Sand friction angle converts radians to degrees. Nonzero cohesion is refused. MPM volumes without a canonical tetrahedral mesh are particle systems, not portable vertex-state volumes. |
| Rod | Slender, square-section `FEM.Elastic` beam (`linear_corotated`, implicit by default) | **Approximated**. The sweep preserves cross-sectional area, not the circular bending/torsion response. Canonical keypoints are the barycentric centres of sections; the build report lists native corner IDs and weights. A keypoint attachment clamps the four corners, not just the centre. Position writes align section tangents and refuse inverted tetrahedra; velocity writes interpolate section translation. For quasi-static fits only, use the measured modulus overrides in the design report, not a global material conversion. |

## Coupling, placement and replay

- The scene explicitly uses Genesis's **legacy coupler**. Rigid contacts push
  back on movable rigid bodies. Cloth/rigid contact in this coupler is
  normal-only; PBD's friction is between particles, not against rigid surfaces.
  Cloth/volume vertices and rod sections can follow named rigid links, with
  offsets rebound after the selected rows reset. These are prescribed attachments,
  not compliant welds that transmit the attachment load. `coupling="one_way"`
  is not advertised.
- PBD liquid attachments map selected stable slots to kinematic link constraints.
  MPM particles (including MPM liquid) use critically damped springs and report
  an approximation. Set `material.overrides["genesis"]["attachment_stiffness"]`
  in N/m (default 1000); moving links can lead the particles. SPH has no link
  attachment API in 1.5.1. Choose PBD or MPM explicitly; the adapter does not
  change the liquid solver behind the caller's back.
- **Volume self-contact is opt-in.** Set `self_collision=True` on every volume
  and `PhysicsSpec(backends={"genesis": {"adapter": {"sap_self_contact": True}}})`.
  The adapter uses implicit FEM and `SAPCouplerOptions(enable_fem_self_collision=True)`.
  It stays in the current precision (fp32 is supported). The flag is scene-wide and
  requires only rigid bodies and volumes with at least one interior vertex in every tetrahedron; no
  gradients, cloth or particles. The legacy coupler remains the default. A native
  two-row fp32 probe reduced the minimum gap of opposing mesh islands from −54.00
  to −8.03 mm on CUDA and −8.83 mm on CPU (Genesis 1.5.0, fp32, the two cubes
  with interior vertices from `test_volume_self_contact_is_opt_in_at_default_precision`).
  The untouched row stays at a 6 mm gap. SAP allows no terrain and at most one
  fixed, upward-facing plane; contact is compliant.
- Native `Scene.reset(envs_idx=...)` resets selected non-rigid rows; the adapter
  reapplies those rows' sampled state and link attachments. This is not masked L2.
- Rod transfer writes interpolate canonical centreline displacements while
  retaining the current section offsets. Reset rebuilds the posed rest beam.
  L0/L1 has no section twist or cross-sectional deformation state; do not treat
  a portable write as a native continuation of the beam.
- GPU IPC/FEM cloth is not offered. `pyuipc==0.0.30` and `polyscope==2.6.1`
  installed and a native two-row shell ran, but the IPC-owned state overwrote a
  0.5 m masked Genesis vertex teleport on the next step. IPC also rejects the
  Genesis vertex-constraint API and batched rigid model properties. Installing
  IPC is not a prerequisite for the PBD/FEM-elastic paths supplied here.
- Solver parameters are scene/build settings (`options["pbd"]`, `["fem"]`,
  `["mpm"]`, `["sph"]`), not independent per-environment material properties.
  `radius` sets half the solver-wide `particle_size`. Provide compatible radii
  for entities sharing a solver or an explicit `particle_size` option. The ratio
  of canonical sampling spacing to that diameter matters for liquid pressure.
- Cloth `material.contact_thickness` sets the full PBD `particle_size`.
  A conflicting solver diameter or incompatible size shared with another
  PBD entity is refused. It does not add tangential rigid friction. The
  [towel benchmark](../../docs/design/index.md#towel-fold) therefore records
  a missed friction grasp; it never substitutes a pin. `ClothContactNode`
  is unsupported on Genesis because this path exposes no solved per-link
  cloth force.
- MPM uses a dense grid. MPM and SPH default bounds are derived from the placed
  active samples (or the emitter pose when empty), with room around them, not
  from rigid parked-slot positions. Set `lower_bound` and `upper_bound` using
  the intended motion and reset distributions before building. MPM checks the
  full three-cell stencil before active writes/activations. Wider bounds and
  finer `grid_density` increase memory per environment; run MPM with a substep
  no larger than Genesis's suggested `0.02 / grid_density` where stability
  matters. The default `grid_density` for MPM scenes is 24 cells/m.
- L0/L1 use the standard shared recording envelope. In the same compiled
  Genesis scene, `world.state(mask, include_native=True)` for MPM additionally returns
  `_native["genesis"]["mpm"]` with `C`, `F`, `Jp` and `actu` in native solver slot order.
  Restore this packet via `write_state(packet, mask)` to preserve MPM stress
  across position writes. It does not transfer to another model or simulator
  and does not capture other solvers, contact caches or all state needed for
  bitwise continuation. Whole-batch `state(include_native=True)` also includes
  a native checkpoint for matching rigid, slot-free builds at the same batch width and device family, including separate processes.
  The packet includes controller, actuator target and drive override data.
  Partial checkpoint restore is refused; ordinary masked and MPM writes are unchanged.
  Default recording does not include either packet.

## Rendering

| Variant | Mesh and particle surfaces |
| --- | --- |
| `genesis.raster` | Cloth and FEM surfaces plus level-set reconstruction from active MPM, SPH or PBD particles. RGB, metric depth and canonical `seg_*` IDs; reconstructed surfaces have one semantic surface ID per entity. Background depth is `+inf`. |
| `genesis.nyx` | RGB for cloth and FEM meshes, and MPM/SPH reconstructions with only active particles; no Nyx PBD liquid reconstruction. Mesh buffers have an SDK-imposed budget; exceeding it warns and clips. |
| `genesis.batch` (Madrona) | No deformable/particle surfaces. The rigid mesh retriever cannot consume the dynamic surfaces. |

A Genesis render-only scene consumes canonical vertices or positions and
activity masks; it does not step its own copy of the physics. Raster split
rendering was tested with MuJoCo volume physics. The reconstruction is a
visual approximation and is independent of the physical contact surface.

## Validation and numbers

See [the measurement report](../../docs/design/genesis-deformables.md)
for reproducible calibration traces, residuals, and throughput. Rendering and
simulation conformance are tested separately; a low tracking residual does not
follow from a successful topology round trip.
