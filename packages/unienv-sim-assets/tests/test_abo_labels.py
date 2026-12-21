import pytest

from unienv_sim_assets.abo_labels import lint_abo_labels


@pytest.mark.parametrize('labels', [
    ['desk', 'writing desk', 'grey oak desk with bronze metal legs'],
    ['sofa', 'three-seat sofa'],
    ["banker's lamp", "green banker's lamp"],
    ['rug', 'runner', 'long grey runner'],
    ['chest of drawers', 'white chest of drawers'],
    ['table', 'nesting tables', 'set of three nesting tables'],
])
def test_short_labels(labels):
    assert not lint_abo_labels({'noun': labels[0], 'language_annotations': labels})


@pytest.mark.parametrize('labels', [
    None, 'desk', [], ['desk'], ['desk', None], ['desk', 'desk'], ['table', 'white desk'],
    ['desk', 'writing desk', 'table', 'white desk'], ['desk', 'black desktop'],
    ['desk', 'writing desk', 'white legs'], ['desk', 'Blue desk'], ['desk', 'blué desk'],
    ['desk', 'blue desk.'], ['desk', '"blue" desk'], ['desk', "'blue' desk"],
    ['desk', 'desk with 2 legs'], ['desk', 'long white desk with four grey square metal legs'],
    ['desk', 'amazon basics desk'], ['desk', 'rivet writing desk'], ['desk', 'faux wood desk'],
    ['desk', 'home office desks', 'black desk'], ['desk', 'easy to assemble desk'],
])
def test_listing_or_malformed_labels(labels):
    assert lint_abo_labels({'noun': 'desk', 'language_annotations': labels})
