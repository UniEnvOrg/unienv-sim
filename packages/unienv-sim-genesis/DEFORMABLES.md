# Genesis Phase 5: deformables and particles

Status: design review for Genesis 1.4.6. No deformable capability is advertised
by the rigid backend. The first choice should be FEM cloth if it can retain the
canonical triangle mesh; PBD is a useful calibrated alternate, not a drop-in
substitute for portable vertex state. FEM cloth uses the welded surface triangles
(no tetrahedralization), but requires the GPU IPC coupler and its `uipc` module,
which is absent from the current test environment. The welding step still needs
an explicit topology/ID check; merely having a triangle mesh is insufficient.

| Representation | Native mapping | Remaining contract work |
| --- | --- | --- |
| Cloth | `materials.FEM.Cloth` for a triangle shell; `materials.PBD.Cloth` for a calibrated stretch/bend model. PBD `rho` is areal density (`density * thickness`). `fix_particles_to_link` accepts both vertex IDs and environment selections. | PBD's `PBDTetEntity.sample()` unconditionally remeshes the rest mesh; the resulting particle index is **not** the authored vertex index. PBD bend and shear do not implement the contract's independent SI stiffness terms. PBD compliance, drag and mass are stored in unbatched, build-time solver fields. A masked material setter cannot just edit the material object. |
| Volume | `materials.FEM.Elastic` for tetrahedra. Density, Young's modulus and Poisson ratio map directly. MPM elastic can be an alternative for topology-changing tasks, with particle rather than vertex state. | Require canonical precomputed tetrahedral connectivity and preserve its indexing. Native tet generation must not replace it in the portable path. Map attachments and test both position and velocity after masked teleport/reset. |
| Liquid | `materials.SPH.Liquid` for free-surface liquids; `materials.MPM.Liquid` for grid-based coupling. Genesis particle entities have masked position, velocity and active accessors, although the active setter must be verified per solver. | Allocate the exact canonical capacity at build, fill a deterministic active-prefix sample, then implement `Particles.emit` against free rows without changing IDs. The MPM grid and deformation history remain native state. Verify the SPH/MPM mapping of viscosity and surface tension individually; do not substitute drag. |
| Rod and granular | Native constraint/specialized model for rods; MPM sand for granular material. | Canonical rod segments/attachment IDs and material calibration first. Verify particle emission/free-list semantics independently of the liquid solver. |

## Proposed review before changing core

- Define a single cached rest format/schema: ordered vertices and faces for
  cloth, vertices and tetrahedra for volume, ordered samples, active count and
  capacity for particles. `AssetIR.deformable_rest` can remain a resource path;
  it currently identifies the bytes but does not standardize topology or
  initialization. Version the manifest and expose its topology to the viewer.
- Identify the particle material family explicitly (`liquid`, `granular`,
  `snow`, `elastoplastic`). The physics capability lists these separately;
  `DeformableSpec.representation == "particles"` does not select one.
- Decide whether material overrides can be marked build-only and what a
  backend must implement before claiming runtime `Deformables.set_material`.
  Rebuilding the entire scene is not a masked material write.
- Keep the portable state as world-space vertices/particles. Plan for split
  render synchronization as a separate capability: the stock Madrona Genesis
  retrieval path reads rigid visual geometry and cannot consume changing cloth
  vertices. A fused raster cloth prototype should not claim batch or split
  deformable rendering.

## First implementation gate

Prototype one triangulated hanging sheet with two rigid-link pins. Establish
identity (or a reversible, reported mapping) from authored vertex IDs to
native IDs; apply a masked pose/velocity write to the second environment and
verify neither the first environment nor connectivity changes. Exercise
attach/reset, self-collision, and independently verify that any advertised
material setter actually affects the equations in selected environments.
Only then connect the binding to `SimWorld.state`/`write_state` and publish the
cloth capability. Do not expose the remeshed PBD buffer under canonical IDs.
