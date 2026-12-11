"""Scalar PBR fallback for MuJoCo's classic (fixed-function) renderer."""


def classic_metal(metallic: float, roughness: float) -> tuple[float, float, float, float]:
    """Return the diffuse multiplier, specular, shininess and reflectance for a metal.

    Classic has neither a coloured Fresnel term nor environment lighting for
    meshes. Leave some tinted diffuse/ambient response in place of the missing
    reflections. Use broader, weaker highlights as roughness increases; GL
    interprets shininess on a 0–128 scale, so reserve the narrowest lobes for
    polished metals. These are scalar factors, not a per-texel BRDF.
    """
    metal = min(1., max(0., metallic))
    rough = min(1., roughness) if roughness >= 0. else 1.  # negative is MJCF's unset sentinel
    return (1. - .58 * metal,
            .9 * metal * (1. - .55 * rough),
            .04 + .42 * (1. - rough) ** 4,
            .2 * metal * (1. - rough))
