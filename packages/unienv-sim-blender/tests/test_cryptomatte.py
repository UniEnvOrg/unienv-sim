from unienv_sim_blender.cryptomatte import object_hash


def test_blender_object_hashes():
    # Values emitted by Blender 5.3 in the CryptoObject00 pass.
    assert object_hash('ue_1') == 0x81C97B1C
    assert {object_hash('UniEnvVisual00000000'), object_hash('UniEnvVisual00000001')} == {2941594813, 3589849898}
