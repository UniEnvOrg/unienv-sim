"""Inspect native UsdLux power and exposure without starting either renderer."""
import math

import pytest


@pytest.mark.parametrize("ev", [8., 10.])
def test_rtx_lights_share_physical_exposure(ev):
    pytest.importorskip("torch")
    pytest.importorskip("pxr.UsdLux")
    from pxr import Usd, UsdLux

    from unienv_sim import DiskLight, DistantLight, DomeLight, Lighting, PointLight, RectLight, SpotLight
    from unienv_sim.scene.lighting_math import spot_solid_angle
    from unienv_sim_isaaclab._cameras import author_direct_lights, author_dome

    # Each source is 100 nits (finite types) or 100 lux (distant) before
    # compensating for the native camera's exposure. A 0.2 m sphere presents
    # pi*r^2 area, regardless of whether the flux is distributed in a cone.
    sphere_area = math.pi * .2**2
    lights = [DistantLight("sun", illuminance=100.),
              PointLight("bulb", radius=.2, power=100. * sphere_area * 4*math.pi),
              SpotLight("spot", radius=.2, cone_angle=40., cone_softness=.5,
                        power=100. * sphere_area * spot_solid_angle(40., .5)),
              DiskLight("disk", radius=.2, power=100. * sphere_area * math.pi),
              RectLight("rect", size=(.2, .3), power=100. * .2*.3 * math.pi)]
    rig = Lighting(lights=lights, dome=DomeLight(intensity=100.), exposure_ev100=ev)
    stage = Usd.Stage.CreateInMemory()
    author_dome(stage, rig, None)
    author_direct_lights(stage, rig, 0, partitioned=False, ovrtx=True)
    camera_response = .02 * 1.10267091 / 25  # 20ms, f/5, ISO100, zero EV offset
    expected_signal = 100. / (1.2 * 2**ev)
    dome = UsdLux.DomeLight.Get(stage, "/World/UniEnvDome")
    assert dome.GetIntensityAttr().Get() * camera_response == pytest.approx(expected_signal)
    for spec in lights:
        prim = stage.GetPrimAtPath(f"/World/UniEnvOvrtxLights/light_{spec.name.encode().hex()}")
        light = UsdLux.LightAPI(prim)
        assert light.GetIntensityAttr().Get() * camera_response == pytest.approx(expected_signal)
        assert light.GetNormalizeAttr().Get() is isinstance(spec, DistantLight)
        if isinstance(spec, (DistantLight, SpotLight)):
            assert prim.GetAttribute("omni:rtx:usdluxVersion").Get() == 2505
        if isinstance(spec, SpotLight):
            assert UsdLux.ShapingAPI(prim).GetShapingConeSoftnessAttr().Get() == pytest.approx(.5)
