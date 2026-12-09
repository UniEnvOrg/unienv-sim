# Environment maps

These 216 packages preserve the approved 1K Radiance maps from the legacy
Genesis tabletop catalogue. Each legacy file matched its named 1K file's
size and MD5 in the Poly Haven files API. Stock stage and verify fetched each
original URL and checked the SHA-256 lock; no HDR pixels are packed in our
archives. The [provenance ledger](../legacy-media-provenance.json) records
these checks per map. Poly Haven originals are [CC0 1.0](https://polyhaven.com/license).
Rejected entries from the old curation manifest are not part of this port.

`metadata.rotation_deg` is a signed portable yaw about world +Z. For the
legacy Nyx view, the file longitude was `-azimuth - rotation_deg`; in the
portable convention it is `azimuth - rotation_deg`. The same angle keeps the
view along +X, with the portable handedness elsewhere. No sign change or
image flip is applied. `hdri_lighting` converts the metadata to radians when
used as a default. The package does not prescribe an exposure or intensity.

`hdri/studio_small_09` selects the legacy 1K map and also locks the unchanged
2K studio-lighting input. The asset-card renderer's 2K URL is unchanged.
