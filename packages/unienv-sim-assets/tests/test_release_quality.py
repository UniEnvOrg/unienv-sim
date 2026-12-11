import pytest

from unienv_sim._quality import simplifier, validate_quality
from unienv_sim_assets.publish import release, verify


@pytest.mark.parametrize('module, name', [(verify, 'verify'), (release, 'publish')])
def test_release_rejects_lossy_preset_and_proxies(module, name):
    class Checked:
        tier = "public"
        transports = {tier: object()}

        def snapshot(self, tier):
            validate_quality('lossless', 'lossless')
            with pytest.raises(ValueError, match='require lossless'):
                validate_quality('low', 'lossless')
            with pytest.raises(ValueError, match='proxy visuals'):
                simplifier('lossless', 'lossless', proxy_visuals=True)
            raise RuntimeError('checked guard')

    with pytest.raises(RuntimeError, match='checked guard'):
        getattr(module, name)(None, catalog=Checked())
    validate_quality('low', 'lossless')  # The guard cannot leak out to callers.
