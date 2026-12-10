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
