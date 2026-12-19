"""IDs and depth must come from a single sample even on multisampled RGB cameras."""
from contextlib import nullcontext
from types import SimpleNamespace

import mujoco as mj
import numpy as np
import pytest

from unienv_sim_mujoco._classic import ClassicRenderer
from unienv_sim_mujoco._image_passes import classic_geometry


@pytest.mark.parametrize('count', [9, 260])
def test_gl_intersecting_boxes(count):
    # Two intersecting surfaces, separated in ID space by off-camera geoms.
    # At 9 geoms a blend can masquerade as a valid but invisible object.
    filler = '<geom type="sphere" size=".01" pos="4 0 0"/>' * (count - 2)
    model = mj.MjModel.from_xml_string(f'''<mujoco><worldbody>
      <camera name="cam" pos="0 0 2"/><geom type="box" size="4 4 .1"/>{filler}
      <geom type="box" euler="3 8 23" size=".39 .24 .1"/></worldbody></mujoco>''')
    data = mj.MjData(model)
    mj.mj_forward(model, data)
    labels = np.arange(1, count + 1, dtype=np.int32)

    def draw(samples):
        model.vis.quality.offsamples = samples
        renderer = ClassicRenderer(model, count, SimpleNamespace(as_current=nullcontext))
        try:
            renderer.resize(320, 240)
            renderer.update_scene(data, camera=0, scene_option=mj.MjvOption())
            before = np.empty((240, 320, 3), np.uint8)
            renderer.render(out=before)
            result = classic_geometry(renderer, {'seg', 'depth'}, model, labels)
            after = np.empty_like(before)
            renderer.render(out=after)
            np.testing.assert_array_equal(after, before)
            return result
        finally:
            renderer.close()

    if not hasattr(mj, 'GLContext'):
        pytest.skip('MuJoCo GL disabled')
    gl = mj.GLContext(320, 240)
    try:
        gl.make_current()
        reference, actual = draw(0), draw(4)
        assert set(np.unique(actual['seg'])) == {1, count}
        for key in ('seg', 'depth'):
            np.testing.assert_array_equal(actual[key], reference[key])
    finally:
        gl.free()
