import pytest

from unienv_sim_assets.abo_labels import lint_abo_labels


@pytest.mark.parametrize('labels', [
    ['desk', 'writing desk', 'grey oak desk with bronze metal legs'],
    ['desk', 'L-shaped desk with a curved edge'],
    ['sofa', 'U-shaped sofa'],
    ['vase set', 'rounded vases in black, white and gray'],
    ['office chair', 'black office chair', 'chair with a broad back and five-spoke base'],
    ['sofa', 'three-seat sofa'],
    ["banker's lamp", "green banker's lamp"],
    ['rug', 'runner', 'long grey runner'],
    ['chest of drawers', 'white chest of drawers'],
    ['table', 'nesting tables', 'set of three nesting tables'],
])
def test_short_labels(labels):
    assert not lint_abo_labels({'noun': labels[0], 'language_annotations': labels})


@pytest.mark.parametrize('labels', [
    None, 'desk', [], ['desk'], ['desk', None], ['desk', 'desk'],
    ['desk', 'writing desk', 'table', 'white desk'],
    ['ottoman', 'ottoman', 'padded footstool'], ['desk', 'Blue desk'], ['desk', 'blué desk'],
    ['desk', 'blue desk.'], ['desk', '"blue" desk'], ['desk', "'blue' desk"],
    ['desk', 'desk with 2 legs'], ['desk', 'long white desk with four grey square metal legs'],
    ['desk', 'amazon basics desk'], ['desk', 'rivet writing desk'], ['desk', 'faux wood desk'],
    ['desk', 'home office desks', 'black desk'], ['desk', 'easy to assemble desk'],
])
def test_listing_or_malformed_labels(labels):
    assert lint_abo_labels({'noun': 'desk', 'language_annotations': labels})


def test_everyday_synonym_first():
    assert not lint_abo_labels({'noun': 'armchair', 'language_annotations': [
        'chair', 'recliner', 'chair with armrests and a raised back',
    ]})
