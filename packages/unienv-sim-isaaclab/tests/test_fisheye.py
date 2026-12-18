"""Native fisheye alignment, independent of any simulator's projection utilities."""
import numpy as np
import pytest
from unienv_sim import CameraSpec, Distortion, Intrinsics
from unienv_sim.conformance.fisheye import alignment_scene, capture, metrics


@pytest.mark.gpu
@pytest.mark.parametrize('variant', ['warp', 'optix', 'ovrtx', 'rtx'])
@pytest.mark.parametrize('scale,focal,distorted', [
    (.5, None, False), (1., None, False), (1., None, True),
    (.5, 300., False), (1., 400., False), (1., 300., False), (1., 400., True), (1., 300., True),
], ids=['small', 'nominal', 'kb4', 'small-rear', '400', '300', '400-kb4', '300-kb4'])
def test_fisheye_alignment(isaac_backend, variant, scale, focal, distorted, request, record_property):
    """Five checker poses, plane and triangle-mesh range, Z and object IoU."""
    from unienv_sim.conformance.pytest_plugin import probed_variants
    from unienv_sim.plugins import get_backend
    from unienv_sim_isaaclab._lens import lens_profile

    route = f"{isaac_backend}.{variant}"
    paths = request.config.getoption('--graphics-path')
    if paths and not any(p.startswith(route + '/') for p in paths):
        pytest.skip('not the requested graphics path')
    if variant not in probed_variants(get_backend(isaac_backend).render.capabilities):
        pytest.skip('not installed for this backend')
    coefficients = (.05, -.01, 0., 0.) if distorted else (0.,)*4
    scene = alignment_scene(route, scale, coefficients, focal)
    frames, labels = capture(scene, isaac_backend)
    camera, info = lens_profile(scene.cameras[0], variant)
    m = {**info, **metrics(camera, frames, labels)}
    if focal is not None:
        fallback = distorted and focal == 300. and variant in ('rtx', 'ovrtx')
        if variant in ('rtx', 'ovrtx'):
            assert m['backend_lens_path'] == ('opencv_fisheye' if fallback else 'ftheta')
            if distorted:
                assert (m['backend_lens_fit_error_px'] > .3) == fallback
        if not fallback:
            assert m['rear'] > 100 and m['iou']['rear'] >= .98, m
    print(route, scale, focal, coefficients, m)
    record_property('alignment', m)
    assert m['corners'] >= 75 and m['median_px'] <= .3 and m['max_px'] <= 1, m
    assert np.linalg.norm(m['offset']) <= .05, m
    assert m['median_mm'] <= 1 and m['p99_mm'] <= 5 and m['z_relative'] <= 1e-4, m
    assert min(m['iou'].values()) >= .98 and m['masked'], m


def test_ftheta_selection_and_calibrated_radius():
    """Check the published float coefficients and that a vendor mask bounds the fit."""
    from unienv_sim_isaaclab._lens import ftheta_coefficients, lens_profile

    camera = CameraSpec('eye', (640, 360), Intrinsics(150., 150., 319.5, 179.5),
                        distortion=Distortion('equidistant', (0.,) * 4))
    assert ftheta_coefficients(camera, 'ovrtx') == ((0., 1. / 150, 0., 0., 0.), None)
    camera.intrinsics.fy += 1e-5
    assert ftheta_coefficients(camera, 'ovrtx') == (None, None)
    camera.intrinsics.fy = 150.
    camera.distortion.coefficients = (.05, -.01, 0., 0.)
    _, info = lens_profile(camera, 'ovrtx')
    assert info['backend_lens_fit_error_px'] > .3 and info['clipped_pixels'] > 0
    assert '0.3 px' in info['backend_lens_warning']
    y, x = np.mgrid[:360, :640]
    radius = np.hypot(x - 319.5, y - 179.5)
    camera.distortion.mask = radius < 240.
    coefficients, error = ftheta_coefficients(camera, 'ovrtx')
    assert error <= .3
    r = np.linspace(0., radius[camera.distortion.mask].max(), 10001)
    theta = np.polynomial.polynomial.polyval(r, coefficients)
    projected = 150. * theta * (1. + .05 * theta**2 - .01 * theta**4)
    assert np.max(abs(projected - r)) == pytest.approx(error, abs=1.e-6)
    assert lens_profile(camera, 'rtx')[1]['backend_lens_path'] == 'ftheta'
    assert lens_profile(camera, 'warp')[1]['backend_lens_path'] == 'opencv_fisheye'
