"""B7: reset-only clutter and floating props from a small local catalogue."""
from contextlib import closing
from functools import wraps
import json
from math import cos, sin

import numpy as np
import pytest

from unienv_sim import Pose, SceneSpec, make_env, make_world
from unienv_sim.conformance.scenes import host
from unienv_sim.errors import UnsupportedError
from unienv_sim.scene import Choice, Fixed, PhysicsSpec
from unienv_sim.state import fields as f
from unienv_sim_collection.objects import ObjectSet
from unienv_sim_collection.scenes import Clutter, Footprint, Region, VisualProps


def _objects(tmp_path, monkeypatch, *, native_mjcf=False):
    monkeypatch.setenv("UNIENV_SIM_ASSETS_LOCAL", str(tmp_path))
    monkeypatch.setenv("UNIENV_SIM_ASSETS_POLICY", "public-only")
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    for i, (x, y) in enumerate(((.06, .05), (.075, .04), (.05, .065))):
        pkg = f"objects/fixture/box_{i}"
        part = tmp_path / pkg
        part.mkdir(parents=True)
        (part / "package.json").write_text(json.dumps({"id": pkg, "version": "1.0.0", "licenses": {"**": "MIT"},
            "metadata": {"obb": [[.02, -.01, 0], [x, y, .04], [1, 0, 0, 0]], "radius": np.hypot(x, y) / 2}}))
        if native_mjcf and i == 0:
            # Match native GSO-style MJCF transport and exercise a shared
            # visual/collider on the verbatim path.
            (part / "manifest.json").write_text('{"sources":{"*":"model.xml"}}')
            (part / "model.xml").write_text('<mujoco model="box"><worldbody><body name="base"><freejoint/>'
                f'<geom name="shape" pos=".02 -.01 0" size="{x/2} {y/2} .02" type="box" mass=".05"/>'
                '</body></worldbody></mujoco>')
        else:
            (part / "manifest.json").write_text('{"sources":{"*":"model.urdf"}}')
            (part / "model.urdf").write_text(f'<robot name="box"><link name="base">'
                '<inertial><mass value=".05"/><inertia ixx=".001" ixy="0" ixz="0" iyy=".001" iyz="0" izz=".001"/></inertial>'
                f'<visual name="shape"><origin xyz=".02 -.01 0"/><geometry><box size="{x} {y} .04"/></geometry></visual>'
                f'<collision name="shape"><origin xyz=".02 -.01 0"/><geometry><box size="{x} {y} .04"/></geometry></collision>'
                '</link></robot>')
    return ObjectSet.from_catalog("fixture")


def _world(backend, count):
    return make_world(SceneSpec(.02, physics=PhysicsSpec(gravity=(0., 0., 0.))), physics=backend,
                      num_envs=count, device=None if backend == "mujoco" else "cuda:0", seed=3133)


def _write_counter(world, monkeypatch):
    # Core restores initial state separately. Count exactly the public writes
    # issued by the node's placement hook without replacing the actual writer.
    native = world.write_state
    reset = world.write_initial_state
    writes = []
    restoring = False

    @wraps(reset)
    def initial(*args, **kwargs):
        nonlocal restoring
        restoring = True
        try:
            return reset(*args, **kwargs)
        finally:
            restoring = False

    def counted(patch, mask=None):
        if not restoring:
            writes.append(mask)
        return native(patch, mask=mask)

    monkeypatch.setattr(world, "write_initial_state", initial)
    monkeypatch.setattr(world, "write_state", counted)
    return writes


@pytest.mark.b7
def test_clutter_reset(tmp_path, collection_backend, monkeypatch, record_property):
    objects = _objects(tmp_path, monkeypatch)
    heading = .6
    region = Region(Pose((.2, -.1, .5), (cos(heading/2), 0., 0., sin(heading/2))), (.95, .7))
    avoid = Footprint((.2, -.1), (.08, .06), .17)
    weights = [.1, .2, .3, .4]
    with closing(_world(collection_backend, 64)) as world:
        node = Clutter(world, "clutter", objects, region, slots=3, count=Choice((0, 1, 2, 3), weights), avoid=(avoid,))
        if collection_backend == "mjx":
            with pytest.raises(UnsupportedError) as refused:
                make_env(world, [node])
            assert [item.rule_id for item in refused.value.items] == ["slot.unsupported"] * 3
            record_property("clutter_refusal", "slot.unsupported")
            return
        with make_env(world, [node], render_mode=None) as env:
            env.reset()
            record_property("slot_mode", world.slot_modes["clutter0"])
            writes = _write_counter(world, monkeypatch)
            counts = np.zeros(4, dtype=int)
            names = [f"clutter{i}" for i in range(3)]
            state = None
            for _ in range(1000):
                env.reset()
                state = world.state()
                choices = np.stack([host(state[name][f.SLOT_CHOICE]) for name in names], axis=1)
                footprints = host(node.footprints())
                active = choices >= 0
                counts += np.bincount(active.sum(axis=1), minlength=4)
                np.testing.assert_array_equal(footprints[..., 2] > 0, active)
                for i, j in ((0, 1), (0, 2), (1, 2)):
                    used = active[:, i] & active[:, j]
                    assert np.all(choices[used, i] != choices[used, j])
                    dist = np.linalg.norm(footprints[used, i, :2] - footprints[used, j, :2], axis=1)
                    assert np.all(dist + 1e-6 >= footprints[used, i, 2] + footprints[used, j, 2] + .01)
                # The fixture has an off-center OBB: verify the footprint
                # tracks the actual geometry, not the written root alone.
                roots = np.stack([host(state[name][f.ROOT_POSE]) for name in names], axis=1)[active]
                yaw = footprints[..., 4][active]
                c, s = np.cos(yaw), np.sin(yaw)
                centers = roots[:, :2] + np.stack((.02 * c + .01 * s, .02 * s - .01 * c), axis=-1)
                np.testing.assert_allclose(centers, footprints[..., :2][active], atol=2e-5)
                np.testing.assert_allclose(roots[:, 2], .52, atol=2e-5)
                for center, angle, half in ((avoid.center, avoid.yaw, avoid.half), (region.pose.position[:2], heading, (.475, .35))):
                    d = footprints[..., :2][active] - center
                    c, s = cos(angle), sin(angle)
                    local = np.abs(d @ np.array([[c, -s], [s, c]]))
                    radius = footprints[..., 2][active]
                    if angle == avoid.yaw:
                        assert np.all(np.linalg.norm(np.maximum(local - half, 0.), axis=-1) + 1e-6 >= radius + .01)
                    else:
                        assert np.all(local + radius[:, None] <= np.array(half) + 1e-6)
            assert len(writes) == 1000
            np.testing.assert_allclose(counts / counts.sum(), weights, atol=.008, rtol=0.)
            record_property("count_histogram", counts.tolist())
            mask = np.arange(64) % 3 == 1
            before = {name: {k: host(state[name][k]).copy() for k in (f.SLOT_CHOICE, f.ROOT_POSE)} for name in names}
            previous = host(node.footprints()).copy()
            env.reset(mask=world.backend.asarray(mask, device=world.device))
            after = world.state()
            assert len(writes) == 1001
            for name in names:
                for field in before[name]:
                    np.testing.assert_array_equal(host(after[name][field])[~mask], before[name][field][~mask])
            np.testing.assert_array_equal(host(node.footprints())[~mask], previous[~mask])
            assert np.any(host(node.footprints())[mask] != previous[mask])
            record_property("resets", 1000)


@pytest.mark.b7
def test_visual_props(tmp_path, collection_backend, monkeypatch, record_property):
    objects = _objects(tmp_path, monkeypatch, native_mjcf=True)
    with closing(_world(collection_backend, 4)) as world:
        # Props accompany a physics scene; MJX cannot scan a zero-DoF model.
        world.scene.add_object(objects.spec(0, "physical_anchor", pose=Pose((2., 2., 1.))))
        props = VisualProps(world, "prop", objects, Region(Pose((0., 0., .5)), (1., .8)), slots=2,
                            count=Fixed(2))
        with make_env(world, [props], render_mode=None) as env:
            env.reset()
            for name in ('prop0', 'prop1', 'prop2'):
                ir = world.asset_ir(name)
                assert not any(link.collisions for link in ir.links) and any(link.visuals for link in ir.links)
                if collection_backend in ("mujoco", "mjwarp", "mjx"):
                    model = world._host  # compiled native model, not just the patched IR
                    prefix = world._ordinary[name].prefix
                    geoms = [i for i in range(model.ngeom) if model.geom(i).name.startswith(prefix)]
                    # The headless MJX physics model can discard noncontact
                    # visuals; a missing geom is also collision-free there.
                    assert geoms or collection_backend == "mjx"
                    assert not np.any(model.geom_contype[geoms] | model.geom_conaffinity[geoms])
            writes = _write_counter(world, monkeypatch)
            env.reset()
            assert len(writes) == 1
            state = world.state()
            poses = np.stack([host(state[name][f.ROOT_POSE]) for name in ('prop0', 'prop1', 'prop2')], axis=1)
            on = poses[..., 2] > 0
            np.testing.assert_array_equal(on.sum(axis=1), [2] * 4)
            np.testing.assert_allclose(np.linalg.norm(poses[..., 3:][on], axis=-1), 1., atol=1e-6)
            assert np.all(poses[..., 2][on] > .6) and np.all(poses[..., 2][on] < 1.2)
            assert np.any(np.abs(poses[..., 4:6][on]) > .1)
            mask = world.backend.asarray([True, False, True, False], device=world.device)
            env.reset(mask=mask)
            assert len(writes) == 2
            for i, name in enumerate(('prop0', 'prop1', 'prop2')):
                np.testing.assert_array_equal(host(world.state()[name][f.ROOT_POSE])[[1, 3]], poses[[1, 3], i])
            env.step(None)
            assert len(writes) == 2  # no placement in the control-step path
            record_property("fixed_collision_free_props", True)
