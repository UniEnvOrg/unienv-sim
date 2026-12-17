from importlib import metadata

import pytest

from unienv_sim.errors import UnienvSimError
from unienv_sim_mujoco.family_spec import require_matching_minor


@pytest.mark.parametrize('engine', ['mujoco-warp', 'mujoco-mjx'])
def test_family_requires_matching_minor(engine, monkeypatch):
    versions = {'mujoco': '4.1.0', engine: '4.1.2'}
    monkeypatch.setattr(metadata, 'version', versions.__getitem__)
    require_matching_minor(engine)
    for mismatch in ('4.2.0', '5.1.0'):
        versions[engine] = mismatch
        with pytest.raises(UnienvSimError, match=f'{engine} {mismatch} and mujoco 4.1.0'):
            require_matching_minor(engine)
