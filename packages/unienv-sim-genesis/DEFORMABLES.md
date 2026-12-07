# Genesis deformables and particles

The adapter targets Genesis 1.4.6. State is in world coordinates and uses the
shared canonical vertex order or fixed-capacity particle slots. The backend
never remeshes the simulation topology or renumbers particles. A repack into
native frame buffers for masked reset does not change unselected rows.

| Representation | Native implementation | Parity and limits |
| --- | --- | --- |
| Cloth | PBD triangular cloth | **Exact** vertex and triangle IDs, including one-to-one skinning. Native edges and bending constraints; approximate material model (no independent membrane shear). `density * thickness` is areal density, with 1 mm thickness if unspecified. Self-collision is particle-based, not triangle CCD. The native rest-distance exclusion remains within each connected panel; distinct, initially touching panels can collide. |
| Volume | Per-tetrahedron FEM Elastic | **Exact** tetrahedral topology; density, Young's modulus and Poisson ratio map directly. FEM damping is solver-wide. No volume self-collision in this path. |
| Liquid | SPH (default); PBD or MPM via `material.overrides["genesis"]["solver"]` | **Exact** fixed slots. SI viscosity and surface tension map to SPH `mu` and `gamma`; PBD relaxation and MPM's `viscous` flag are not equivalent, so those solvers reject SI viscosity/surface tension. |
| Granular / snow / elastoplastic | MPM Sand / Snow / ElastoPlastic | **Exact** fixed slots, native material models. Sand friction angle converts radians to degrees. Nonzero cohesion is refused. MPM volumes without a canonical tetrahedral mesh are particle systems, not portable vertex-state volumes. |
| Rod | None | **Refused**. Genesis has no native rod/cable material; the backend does not silently substitute a thick mesh or rigid-chain approximation. |

## Coupling, placement and replay

- The scene explicitly uses Genesis's **legacy coupler**. Rigid contacts push
  back on movable rigid bodies. Cloth/rigid contact in this coupler is
  normal-only; PBD's friction is between particles, not against rigid surfaces.
  Cloth and FEM volume vertices can follow named rigid links, with offsets
  rebound after the selected rows have reset. These are prescribed attachments,
  not compliant welds that transmit the attachment load. `coupling="one_way"`
  and particle attachments are not advertised. SAP is not used.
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
- MPM uses a dense grid. MPM and SPH default bounds are derived from the placed
  active samples (or the emitter pose when empty), with room around them, not
  from rigid parked-slot positions. Set `lower_bound` and `upper_bound` using
  the intended motion and reset distributions before building. MPM checks the
  full three-cell stencil before active writes/activations. Wider bounds and
  finer `grid_density` increase memory per environment; run MPM with a substep
  no larger than Genesis's suggested `0.02 / grid_density` where stability
  matters. The default `grid_density` for MPM scenes is 24 cells/m.
- L0/L1 use the standard shared recording envelope. In the same compiled
  Genesis scene, `world.state(mask, include_native=True)` additionally returns
  `_native["genesis"]["mpm"]` with `C`, `F`, `Jp` and `actu` in native solver slot order.
  Restore this packet via `write_state(packet, mask)` to preserve MPM stress
  across position writes. It does not transfer to another model or simulator
  and does not capture other solvers, contact caches or all state needed for
  bitwise continuation. Default recording does not include it.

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

See [the measured Phase 5 report](../../docs/backends/genesis-deformables-results.md)
for reproducible calibration traces, residuals, and throughput. Rendering and
simulation conformance are tested separately; a low tracking residual does not
follow from a successful topology round trip.
