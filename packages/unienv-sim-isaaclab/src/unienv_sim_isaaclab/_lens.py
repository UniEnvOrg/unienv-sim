"""Renderer lens selection. Must also work on a simulator-free orchestration host."""
from functools import lru_cache

import numpy as np
from unienv_sim.cameras.lens import angular_limit, limited_camera, rays


def ftheta_coefficients(camera, variant):
    """Return USD f-theta coefficients (or None for OpenCV) and KB4 fit error in pixels."""
    k = camera.intrinsics
    if variant not in ('ovrtx', 'rtx') or abs(k.fx - k.fy) > 1e-9 * k.fx:
        return None, None
    lens = camera.distortion
    if not any(lens.coefficients):
        return (0., 1. / k.fx, 0., 0., 0.), None
    return _fit(camera, k, lens)


def lens_profile(camera, variant):
    """Effective valid domain and calibration provenance for one equidistant route."""
    coeff, error = ftheta_coefficients(camera, variant)
    if coeff is None and variant in ('ovrtx', 'rtx'):
        camera, info = limited_camera(camera, 'front' if variant == 'ovrtx' else 'horizontal_radius')
    else:
        info = {'clipped_pixels': 0, 'clipped_fraction': 0.}
    info['backend_lens_path'] = 'ftheta' if coeff is not None else 'opencv_fisheye'
    if error is not None:
        info['backend_lens_fit_error_px'] = error
        if coeff is None:
            info['backend_lens_warning'] = f'FTheta fit error {error:.4g} px exceeds 0.3 px; using OpenCV fisheye'
    return camera, info


def _fit(camera, k, lens):
    # Fit over the entire radius interval covered by valid pixel centres, not the
    # usually much larger circle extending to the lens's mathematical limit.
    _, valid = rays(camera.resolution, k, lens)
    w, h = camera.resolution
    r2 = (np.arange(w) - k.cx)**2 + (np.arange(h)[:, None] - k.cy)**2
    radius = float(np.sqrt(r2.max(where=valid, initial=0)))
    if radius == 0.:
        return (0., 1. / k.fx, 0., 0., 0.), 0.
    return _fit_inverse(k.fx, lens.coefficients, angular_limit(lens), radius)


@lru_cache(maxsize=32)
def _fit_inverse(f, coefficients, limit, radius):
    """Fit theta(pixel radius) with a zero-intercept inverse quartic.

    Use a normalized radius and iteratively reweighted least squares (Lawson)
    on the radial pixel error. Verify the *published float32* polynomial at
    both endpoints and every interior extremum before accepting it.
    """
    from numpy.polynomial import Chebyshev, Polynomial

    kb = Polynomial([0., 1., 0., coefficients[0], 0., coefficients[1], 0., coefficients[2], 0., coefficients[3]])
    x = np.linspace(0., 1., 2049)
    lo, hi = np.zeros_like(x), np.full_like(x, limit)
    for _ in range(48):
        mid = (lo + hi) / 2
        less = f * kb(mid) < x * radius
        lo, hi = np.where(less, mid, lo), np.where(less, hi, mid)
    theta = (lo + hi) / 2
    design = np.vander(x, 5, increasing=True)[:, 1:]
    slope = kb.deriv()(theta)
    weights = np.ones_like(x)
    for _ in range(32):
        scale = slope * np.sqrt(weights)
        fit = np.linalg.lstsq(design * scale[:, None], theta * scale, rcond=None)[0]
        residual = np.abs(f * kb(design @ fit) - radius * x)
        if residual.max() < 1e-8:
            break
        weights *= np.maximum(residual / residual.max(), 1e-8)
        weights /= weights.max()

    powers = radius ** np.arange(1, 5)
    authored = (fit / powers).astype(np.float32).astype(float)
    # In the Chebyshev basis on [-1,1] the extrema of this degree-36
    # composition can be located without taking roots in pixel coordinates.
    u = Chebyshev([.5, .5])
    approx = Polynomial(np.r_[0., authored * powers])(u)
    error = f * kb(approx) - radius * u
    roots = error.deriv().roots()
    interior = roots.real[(np.abs(roots.imag) < 1e-8) & (np.abs(roots.real) < 1)]
    maximum = float(np.max(np.abs(error(np.r_[-1., interior, 1.]))))
    return ((0., *authored.tolist()) if maximum <= .3 else None), maximum
