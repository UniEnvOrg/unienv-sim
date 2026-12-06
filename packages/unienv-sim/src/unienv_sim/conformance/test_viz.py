"""Debug drawing must be a free no-op even on a backend with a native debug pass."""

from unienv_sim import SceneSpec


def test_disabled_viz_does_not_touch_arguments(create_world, physics):
    class Unreadable:
        def __array__(self, *args, **kwargs):
            raise AssertionError("disabled visualization tried to convert drawing data")

    world = create_world(SceneSpec(.02))
    arg = Unreadable()
    assert not world.viz.enabled
    world.viz.arrow(arg, arg, mask=arg)
    world.viz.points(arg, mask=arg)
    world.viz.mesh(arg, arg, mask=arg)
    assert not world.viz.primitives()
