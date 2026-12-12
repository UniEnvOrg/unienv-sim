# ArtVIP fixture recipes

Sources are pinned to X-Humanoid's [ArtVIP snapshot](https://huggingface.co/datasets/X-Humanoid/ArtVIP/tree/d22f2095bc9db29fdd4b60f4a3c4f8177e1f5e9e) ([dataset card: Apache-2.0](https://huggingface.co/datasets/X-Humanoid/ArtVIP/blob/d22f2095bc9db29fdd4b60f4a3c4f8177e1f5e9e/README.md)). The snapshot contains no standalone LICENSE; the packages include the Apache-2.0 text and preserve source attribution. Recipes are individually allowlisted by verified dependency closure rather than by category alone.

`cabinet_4` has no image or MDL sidecars. `l_dishwasher_1` uses one plain brushed-metal image, native USD materials, and no MDL. Neither pulls files from outside its own source directory. The upstream Omniverse-only script hooks and demonstration acceleration drives are omitted; this port supplies passive articulation with the original stop ranges, not the upstream scripted behavior. Placement controls whether the base is fixed; the package does not weld it to the global frame. The upstream SDF opinion is disabled on the render meshes (including the dishwasher control-panel decal). Portable collision uses authored box shapes, preserving the open-front carcass and separate drawer pans, rims and fronts. Small trim, rails and detail geometry are not physical. The original visual geometry, normals and materials are unchanged. No IKEA or medical assets are inputs.

The two sources provide neither link masses nor contact material parameters. The package manifests cite the assembly mass estimates, shell-area distribution, and nominal dry friction.

```sh
python scripts/prepare_artvip_intake.py "$WORK/intake"
unienv-sim-assets stage --repo public --out "$WORK/stage" --intake "$WORK/intake" \
  fixtures/artvip/cabinet_4 fixtures/artvip/l_dishwasher_1
UNIENV_SIM_ARTVIP_INTAKE="$WORK/intake" python -m pytest -q scripts/tests/test_artvip_intake.py
```

## Sliding wardrobes

The intake also fetches `wardrobe_4` (wood with white bands) and `wardrobe_8`
(light panels with dark trim). Both audited closures use USD preview materials;
only the former needs an image (plain wood grain). No MDL or scripts are
required. The drive-free root layers supply the original meshes and finishes.
The wrappers re-panel the shell with a solid back and a matte finish, set a
floor datum with the opening facing +X, fit the original door meshes to
separate tracks, and add shelves and a divider. Zero is closed. The negative-Y
panel moves toward +Y by 0.50 m or 0.30 m respectively; the other panel moves
0.30 m toward -Y. Each door has a separate contact box with 18 mm between
tracks. The opt-in tests check swept boxes and probe the supporting top.
Panel masses and inertias are estimated from dimensions and board densities,
not thin-shell area. See the individual manifests for the approximation.
