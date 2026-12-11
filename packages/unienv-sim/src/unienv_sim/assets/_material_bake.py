"""Build and cache renderer-portable material textures in linear-light space."""

from dataclasses import replace
from hashlib import sha256
import json

import numpy as np

from .cache_store import derived_file
from .convert import AssetError, Diagnostic, native_exception
from .ir import file_hash


def read_image(ref, resolve):
    from PIL import Image

    path = resolve(ref)
    try:
        with Image.open(path) as img:
            return img.copy()
    except (OSError, ValueError) as exc:
        raise AssetError('Cannot bake material texture', (Diagnostic(
            'error', 'TEXTURE_READ', str(exc), str(path), hint='Supply a readable local texture.',
            native=native_exception('Pillow', exc)),)) from exc


def lower_texture_samples(material, geom, resolve, limited):
    """Materialize sampled channels in their common UV chart before editing PBR fields."""
    from ._texture_sampling import sample_images

    images = sample_images(material, geom, lambda ref: read_image(ref, resolve), limited)
    paths = {}
    for field, image in images.items():
        digest = sha256(f"{image.mode}:{image.size}:".encode() + image.tobytes()).hexdigest()
        paths[field] = str(derived_file('materials', digest, '.png',
                                       lambda path: image.save(path, format='PNG', compress_level=1)))
    return replace(material, texture_samples=(), **paths)


def _linear(x):
    return np.where(x <= .04045, x / 12.92, ((x + .055) / 1.055)**2.4)


def _srgb(x):
    return np.where(x <= .0031308, x * 12.92, 1.055 * np.maximum(x, 0.)**(1 / 2.4) - .055)


def _pixels(img):
    return np.asarray(img, dtype=np.float64) / 255.


def scalar_average(ref, resolve, channel):
    return float(_pixels(read_image(ref, resolve).convert('RGB').getchannel(channel)).mean())


def compose_base(material, resolve, *, ao=False, emissive=(), opacity=False, cutoff=False):
    from PIL import Image

    keys = (('base_color_texture', True), ('occlusion_texture', ao), ('emissive_texture', 'emissive_texture' in emissive),
            ('opacity_texture', opacity))
    src = {key: read_image(ref, resolve) for key, enabled in keys if enabled and (ref := getattr(material, key))}
    size = next((img.size for img in src.values()), (1, 1))

    def raster(key, mode, channel=None):
        img = src.get(key)
        if img is None:
            return 1.
        img = img.convert(mode)
        if channel:
            img = img.getchannel(channel)
        return _pixels(img.resize(size, Image.Resampling.BILINEAR))

    base = raster('base_color_texture', 'RGBA')
    rgb = np.broadcast_to(np.asarray(material.base_color[:3], dtype=float), (*size[::-1], 3)).copy()
    alpha = np.full(size[::-1], material.base_color[3], dtype=float)
    if not np.isscalar(base):
        rgb *= _linear(base[..., :3])
        if material.alpha_mode != 'opaque':
            alpha *= base[..., 3]
    if ao and 'occlusion_texture' in src:
        rgb *= raster('occlusion_texture', 'RGB', 'R')[..., None]
    if emissive:
        # Either add the term in full, or bake the unsupported texture with
        # its factor. An emissive map with a zero factor emits no light.
        emission = np.asarray(material.emissive, dtype=float)
        texture = raster('emissive_texture', 'RGB')
        rgb += emission * _linear(texture)
    if opacity:
        alpha *= raster('opacity_texture', 'RGB', 'R')
    if cutoff:
        alpha = (alpha >= material.alpha_cutoff).astype(float)
    return np.clip(rgb, 0, 1), np.clip(alpha, 0, 1)


def _store_image(image, material, channels, rule, resolve, refs):
    from PIL import __version__ as pillow_version

    # Only pixel-affecting inputs, including provenance-independent file bytes.
    scalar = (material.base_color, material.metallic, material.roughness, material.emissive,
              material.alpha_mode, material.alpha_cutoff)
    content = [(key, file_hash(resolve(ref))) for key in refs if (ref := getattr(material, key))]
    payload = ['1', pillow_version, sorted(channels), rule, scalar, content]
    digest = sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    def write(path):
        image().save(path, format='PNG', compress_level=1)
        if content != [(key, file_hash(resolve(ref))) for key in refs if (ref := getattr(material, key))]:
            raise OSError('A material texture changed during baking; retry with stable inputs.')

    return str(derived_file('materials', digest, '.png', write))


def base_image(material, channels, resolve, *, linear=False, ao=False, emissive=(), opacity=False, cutoff=False):
    from PIL import Image

    def image():
        rgb, alpha = compose_base(material, resolve, ao=ao, emissive=emissive, opacity=opacity, cutoff=cutoff)
        data = np.concatenate((rgb if linear else _srgb(rgb), alpha[..., None]), axis=-1)
        return Image.fromarray(np.uint8(np.clip(data, 0, 1) * 255 + .5))

    refs = ('base_color_texture', *(('occlusion_texture',) if ao else ()),
            *(('emissive_texture',) if 'emissive_texture' in emissive else ()), *(('opacity_texture',) if opacity else ()))
    return _store_image(image, material, channels, ('linear_base' if linear else 'base', ao, emissive, opacity, cutoff), resolve, refs)


def repack(material, channels, resolve):
    from PIL import Image

    def image():
        images = {name: read_image(ref, resolve).convert('RGB') for name in refs if (ref := getattr(material, name))}
        size = next(iter(images.values())).size
        plane = Image.new('L', size, 255)
        packed = images.get(refs[0])
        red, green, blue = packed.split() if packed else (plane, plane, plane)

        def src(name, fallback):
            img = images.get(name)
            return img.getchannel('R').resize(size, Image.Resampling.BILINEAR) if img else fallback

        return Image.merge('RGB', (red, src(refs[1], green), src(refs[2], blue)))

    refs = ('metallic_roughness_texture', 'roughness_texture', 'metallic_texture')
    return _store_image(image, material, channels, ('repack',), resolve, refs)


def repack_exact(material, resolve):
    # Only a header read; don't decode pixels or persist anything while ranking.
    from PIL import Image

    sizes = set()
    for key in ('metallic_roughness_texture', 'roughness_texture', 'metallic_texture'):
        if ref := getattr(material, key):
            path = resolve(ref)
            try:
                with Image.open(path) as image:
                    sizes.add(image.size)
            except (OSError, ValueError) as exc:
                raise AssetError('Cannot read material texture dimensions', (Diagnostic(
                    'error', 'TEXTURE_READ', str(exc), str(path), native=native_exception('Pillow', exc)),)) from exc
    return len(sizes) <= 1
