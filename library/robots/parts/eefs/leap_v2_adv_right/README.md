# Preparing the 0.2.0 intake

Keep the non-commercial XML and meshes in the gated intake, outside Git.
Start with the exact `0.1.0` intake. In `leap_v2_adv.xml`, append these
attributes immediately before the closing ` />` of each indicated geom,
preserving all other bytes, including all explicit collision pairs:

- `g_index_distal`, `g_middle_distal`, `g_ring_distal`, `g_pinky_distal`:
  ` condim="4" friction="1 0.00329333 0.0001"`
- `g_thumb_distal`: ` condim="4" friction="1 0.004 0.0001"`

The patch-radius model is in `package.toml`. Verify the staged result against
`package.lock.json`; the updated NOTICE comes from this directory.
