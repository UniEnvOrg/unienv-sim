# Google Scanned Objects

This port covers the **1,030** source IDs listed in the legacy UniEnv Genesis
catalogue, including two already-published pilots. The cache had 796 directories
(including both pilots); the other 234 were recovered from the same pinned
upstream source. The remaining **1,028** packages are staged at `0.1.0` and
released in batches. The two published pilot packages are unchanged.

Each wrapper derives from Kevin Zakka's [MIT-licensed MuJoCo model][source]
(copyright 2022); the pinned MIT licence accompanies the definition. The
unchanged OBJ, V-HACD collision OBJ and PNG bytes are attributed to Google
LLC / Google Research, *Google Scanned Objects* (L. Downs et al., ICRA 2022),
under [CC BY 4.0][cc]. These files are external references, not in the release
ZIPs. Source files were checked against the immutable upstream Git tree (blob
SHA and length), then separately locked by SHA-256. The wrapper records the
original model hash and exact case-sensitive source ID. Package IDs use
lowercase ASCII, including accent folding on the two `Pokémon_*` IDs.

The free-body MJCF keeps the scan orientation and locates the datum at the
bottom-centre of the collision AABB. It translates the visual, every collider
and the COM together. It follows the [legacy mass policy][mass]: an existing
curated estimate when available, otherwise 200 kg/m³ times the V-HACD piece
volume, clamped to 0.02–5 kg. The explicit tensor uses MuJoCo's collision-only
inferred inertia, rescaled by the selected-to-inferred mass ratio. These are
simulation estimates, not mass or inertia measurements. The supplied texture
is the PBR base colour; an authored MTL closes the OBJ's missing material
reference and the wrapper records the scalar roughness/metallic estimates.

The release checks run MuJoCo, the short OvPhysX rest check and a digest-bound
OVRTX still. The other five physics backends are `not_verified` under this
release profile; the packages add no Kit-specific geometry or locks. A centred
collision datum does not certify that an irregular scan is stable in its
source orientation. No existing package is changed by the new batches.

[source]: https://github.com/kevinzakka/mujoco_scanned_objects/tree/6ff8d275cebfd5b47e49685e3cfbe64b20e49a3c
[cc]: https://creativecommons.org/licenses/by/4.0/
[mass]: https://github.com/UniEnvOrg/unienv-genesis/blob/4ee0740246b2ec9d0e57250b0042da5465bbad24/unienv_genesis_collection/objects/hub_objects/gso_object.py
