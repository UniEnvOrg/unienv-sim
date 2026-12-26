"""Exact historical stills known to be wrong, not a runtime eligibility list.

These keys' old portable stills remain archived but are not current evidence.
This protects sidecar-only consumers, which cannot inspect a resolved USD tree.
"""
NATIVE_VISUAL_CORRECTIONS = frozenset({
    '68dd803f97675c1397a6b4a382bc8ff856d8bec10500c78683f781a9e45e6430',  # bodypart_door_rear_a01
    'b2054637dd1d16cf429a7a6e9b317f69701e0a772958cafce26167df27abef73',  # bodypart_trunk_lid_a01
    '94332681ce2cae5720a8da96b0d507b3ae03fd3c766f8c17f84b582e67d6c4e1',  # box_flat_a07
    '615d2ae5a6e64e749178a88d8c7296c2aaa26bb7d94fac169f0244c97d8b1495',  # box_flat_a16
    '1f493f64ff1aed7470bbe15864285b77a31013ea2d4954e45f39dee4b9d2bfc8',  # box_printer_brown_b01
    '21d12c5a5cfb1a5944723623a9a292dbed03eec831f6af48155c6e797e77a15e',  # box_printer_brown_b02
    '193800efe5aa0148039c6d522ac1db4f025bf54eadbbd6f153e08a48f8f36dd0',  # box_printer_brown_b04
    '753c741f08ed5fe6bd8a4660bef8593feba3935b9c715f45c95b63bf3a6b4891',  # box_printer_brown_b06
    'dc4d62578befa104a7ca60dc340d43cc5aa48c0cc3c21c9b76f3f9c96bf9be08',  # box_printer_brown_b09
    '62aee525bb13f3f39a9ef312fbee57a01f9bbb961bc45d74b54dadf1f8d7744e',  # box_printer_brown_b10
    'fd3ae388e7502fec39a7c38b9faf156cfb0704820812f71e8416d0302af7c745',  # box_printer_white_b01
    '62d3fc87b3c83657d06d97c7ff5279b16f49128edceea7f472a0564f44ab8c9f',  # box_printer_white_b02
    'c6a8699c51b96e6ba7d784f121dfe45e845ad9e7d5d078861e21f62180c15f44',  # box_printer_white_b04
})

# Stills captured before Isaac traversed visuals below direct link children.
# Correct only the original renderer on the exact affected package keys.
NESTED_VISUAL_CORRECTIONS = {
    'b2d6358fdb526ce3efbb32b2507b634c17cd42693117e0321f63258967252a44': 'isaaclab-newton.ovrtx',  # cupboard_2@0.1.0
    'b571fc4451cbe11871155dd465ec60280f7bb838ac50bb2cddb092307d15a905': 'isaaclab-newton.ovrtx',  # oven_3@0.1.0
    '8d1d490b1aa767639007e22121382ec7b81a653b925c0eaf5fbd5e7f9fce24ac': 'ovphysx.ovrtx',  # range_hood_extractor_007@0.2.0
    'bff0606f2e15d88da6b9a2c9c096cd64f34eb505b6add696008f71134366e832': 'isaaclab-newton.ovrtx',  # range_hood_extractor_010@0.1.0
    '524bf0cbe7512ce031538ad6c9c2d1740b40208775d692fab84f3b3f59c5002c': 'ovphysx.ovrtx',  # refrigerator_1@0.2.0
    'f06ad426a4621debdfd755d4381021738960a41906fead7fccd9ab61a1c8128f': 'isaaclab-newton.ovrtx',  # refrigerator_6@0.1.0
    '14b1e91d5bed066f94dbd65aa98b6770b97f68c76265d7ea747d97b3cb696894': 'isaaclab-newton.ovrtx',  # refrigerator_7@0.1.0
    '8eda6a466f8e7b46f802f302925656523b808aad7cf9cfbb3b021305ce81aafc': 'ovphysx.ovrtx',  # refrigerator_8@0.1.1
    '9db998a7dd4c147a8379190fba46b705bde7da32abb58c0e04297852bde30a04': 'isaaclab-newton.ovrtx',  # shoe_cabinet_2@0.1.0
    '6985a8646a71139226d881e3df3e8fe473d9df7eacef50d0c6e469bab47c90d4': 'isaaclab-newton.ovrtx',  # wardrobe_21@0.1.0
    '131791bca67072ca32bf9ad431723f2ddae991fc4a6012b3cc9a5abbe1041c84': 'isaaclab-newton.ovrtx',  # washing_machine_3@0.1.0
    'b83f6687ace4d53f772d2955140bbb82b459a306273ae60aef1c47069a4bfe11': 'isaaclab-newton.ovrtx',  # washing_machine_rolling_washer_5@0.1.0
    'a58c5d1d7b63100f759e6ecddbe4060b249338d168c2d6f705cb742d2fa7b659': 'isaaclab-newton.ovrtx',  # laptop_computer_9@0.1.0
    '0198518f5f0638f876fcdc80bd82aefc6857728944e142035a0963c2232e7d97': 'isaaclab-newton.ovrtx',  # bottle_laboratory_a03@0.1.0
    '916213c843d1637220b29ba4fedabcdbb9bfb8016b9819ce382c7922210fb4a6': 'isaaclab-newton.ovrtx',  # bottle_laboratory_a04@0.1.0
}


def nested_still(key, route):
    """Static-only proof. Newton epochs 4 and 5 already identify motion and native alignment."""
    if key in NESTED_VISUAL_CORRECTIONS and NESTED_VISUAL_CORRECTIONS[key] == route:
        return {'render_epoch': 6 if route == 'isaaclab-newton.ovrtx' else 3, 'isaac_nested_visuals': 'v1'}
    return {}


# Static only. Epochs 6/7 already identify nested Newton stills and motion.
TRANSMISSION_STILLS = {
    'isaaclab-newton.ovrtx': {'render_epoch': 8, 'ovrtx_transmission': 'v1'},
    'ovphysx.ovrtx': {'render_epoch': 4, 'ovrtx_transmission': 'v1'},
}


def transmissive(asset):
    """A material on a visual, not an unused shader in the source library."""
    return any(visual.material is not None and visual.material.transmission > 0
               for link in getattr(getattr(asset, 'ir', None), 'links', ()) for visual in link.visuals)
