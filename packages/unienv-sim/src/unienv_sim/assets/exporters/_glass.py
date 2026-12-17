"""Common non-refractive approximation for MJCF and USD PreviewSurface."""


_ALPHA_MIN = .25
_FROST_MAX = .45


def glass_rgba(out, geom, orm, base, opacity=None):
    """Alpha is a visibility proxy, not the material's physical transmission."""
    from PIL import Image, ImageChops, ImageStat

    pbr = geom.material
    roughness = pbr.roughness
    if orm is not None:
        # Use the final sampled G channel, without changing the actual map.
        roughness *= ImageStat.Stat(orm.getchannel("G")).mean[0] / 255.
    frost = min(_FROST_MAX, _ALPHA_MIN + (1. - _ALPHA_MIN)*roughness**2)
    # Approximate absorption through two walls using the factor only. For
    # near-clear glass (Y >= .8), resulting luminance Y² >= .64 already
    # exceeds the old (.34, .47, .52) visibility floor; don't lift dark tints.
    r, g, b, coverage = pbr.base_color
    y = .2126*r + .7152*g + .0722*b
    alpha = min(.9, max(frost, 1. - y*y))
    # Apply the coverage mask *before* the glass blend. Thresholding the
    # attenuated alpha instead would make even solid panes disappear.
    if opacity is not None:
        if base is None:
            base = Image.new("RGBA", opacity.size, "white")
        base = base.convert("RGBA")
        channel = opacity.convert("RGB").getchannel("R").resize(base.size, Image.Resampling.BILINEAR)
        base.putalpha(ImageChops.multiply(channel, base.getchannel("A")))
    if pbr.alpha_mode == "mask":
        if base is not None and "A" in base.getbands():
            base = base.copy()
            mask = base.getchannel("A").point(lambda x: 255 if x*coverage/255 >= pbr.alpha_cutoff else 0)
            base.putalpha(mask)
            coverage = 1.
        else:
            coverage = float(coverage >= pbr.alpha_cutoff)
    out.loss("glass_approximated_as_alpha", geom.name,
             "approximated optical transmission with tinted alpha blending", "approximated")
    return (r*y, g*y, b*y, alpha*coverage), base
