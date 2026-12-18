import pytest

from unienv_sim import ContactPairsSpec, SceneSpec, UnsupportedError, make_world
from unienv_sim.scene._codec import encode


def test_pairs_are_opt_in_and_lossless():
    scene = SceneSpec(.02)
    assert 'contact_pairs' not in encode(scene)
    assert 'contact_pairs' not in scene.to_dict()
    scene.contact_pairs = ContactPairsSpec(8, False)
    encoded = scene.to_dict()
    assert encoded['contact_pairs'] == {'capacity': 8, 'union': False}
    assert SceneSpec.from_dict(encoded).contact_pairs == scene.contact_pairs
    with pytest.raises(UnsupportedError, match='contact_pairs'):
        make_world(scene, physics='reference', render=False).freeze_scene()


@pytest.mark.parametrize('capacity', [0, -1, 3.5, True])
def test_bad_capacity(capacity):
    with pytest.raises(ValueError, match='capacity'):
        ContactPairsSpec(capacity)


def test_optional_union_forces():
    assert ContactPairsSpec().union_forces is True
    with pytest.raises(ValueError, match='union_forces'):
        ContactPairsSpec(union_forces=1)
    scene = SceneSpec(.02, contact_pairs=ContactPairsSpec(union_forces=False))
    assert SceneSpec.from_dict(scene.to_dict()).contact_pairs == scene.contact_pairs
