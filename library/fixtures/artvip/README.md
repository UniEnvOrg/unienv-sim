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
