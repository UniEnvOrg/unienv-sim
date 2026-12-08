"""B7: a fixed table choice is per row, and only that table supports a probe."""

from contextlib import closing
from math import cos, sin

import numpy as np
import pytest

from unienv_sim import Asset, ObjectSpec, Pose, SceneSpec, make_world
from unienv_sim.assets.ir import AssetIR, CollisionGeom, Link, Sphere
from unienv_sim.conformance.scenes import host, initialize
from unienv_sim.errors import UnsupportedError
from unienv_sim.scene import SceneSampler
from unienv_sim.state import fields as f
from unienv_sim_collection.scenes import TableRecipe, TableSet, table


@pytest.mark.b7
def test_fixed_table_choices(collection_backend, record_property):
    small = TableRecipe((.60, .65, .60))
    wide = TableRecipe((1.20, .65, .60))
    pose = Pose((.1, -.2, .1), (cos(.2), 0., 0., sin(.2)))
    surface = .70
    radius = .04
    xy = (.1 + .42 * cos(.4), -.2 + .42 * sin(.4))  # over the wide table only
    link = Link('base', collisions=(CollisionGeom('ball', Sphere(radius)),))
    obj = ObjectSpec('probe', Asset(AssetIR('probe', 'base', (link,))), pose=Pose((*xy, .92)), mass=.1)
    seed, n = 51, 6

    def world(rows):
        return make_world(SceneSpec(.01, objects=[obj]), physics=collection_backend, num_envs=rows, seed=seed,
                          device=None if collection_backend == 'mujoco' else 'cuda:0')

    def drop(w):
        for _ in range(round(.45 / w.world_timestep)):
            w.step()
        return host(w.state()['probe'][f.ROOT_POSE])[:, 2]

    with closing(world(n)) as w:
        tables = TableSet(w, 'support', (small, wide), pose)
        if collection_backend == 'mjx':
            with pytest.raises(UnsupportedError) as refused:
                initialize(w)
            assert [(item.rule_id, item.subject) for item in refused.value.items] == [('slot.unsupported', 'support')]
            record_property('park_refusal', 'slot.unsupported')
        else:
            sampler = SceneSampler(w.scene.snapshot(), n, seed)
            initialize(w)
            generation = w._native_build_generation
            assert w.slot_modes[tables.entity] == 'park'
            w.reset()
            before = host(w.state()[tables.entity][f.SLOT_CHOICE]).copy()
            expected = sampler.sample('reset').values[tables.entity]['choice']
            np.testing.assert_array_equal(before, expected)
            mask = np.array([True, False, True, False, True, False])
            w.reset(mask=mask)
            expected[mask] = sampler.sample('reset', mask).values[tables.entity]['choice']
            state = w.state()[tables.entity]
            after = host(state[f.SLOT_CHOICE])
            np.testing.assert_array_equal(after, expected)
            np.testing.assert_array_equal(after[~mask], before[~mask])
            assert set(after) == {0, 1} and np.any(after[mask] != before[mask])
            assert w._native_build_generation is generation
            np.testing.assert_allclose(host(state[f.ROOT_POSE]), np.tile((*pose.position, *pose.quat), (n, 1)), atol=1e-6)
            assert [v.top.size for v in tables.variants] == [small.size[:2], wide.size[:2]]
            height = drop(w)
            np.testing.assert_allclose(height[after == 1], surface + radius, atol=.022)
            assert np.all(height[after == 0] < surface - .14), height
            record_property('slot_mode', 'park')
            record_property('choice_before_mask', before.tolist())
            record_property('choice_after_mask', after.tolist())
            record_property('settled_z_m', height.tolist())
            return

    # A typed refusal must be actionable: a fresh S1 world with a single
    # fixed table can run normally, with the same support and starting pose.
    with closing(world(1)) as w:
        table(w, 'support', wide, pose)
        initialize(w)
        w.reset()
        height = drop(w)
        np.testing.assert_allclose(height, surface + radius, atol=.022)
        record_property('fresh_world_z_m', float(height[0]))
