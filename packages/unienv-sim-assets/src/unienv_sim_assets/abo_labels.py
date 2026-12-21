"""Offline checks for public Amazon Berkeley Objects instruction labels."""
from collections.abc import Mapping
import re

# Hyphenated words count as one. An apostrophe can mark a possessive,
# not a quoted product name (e.g. the existing noun "banker's lamp").
_WORD = r"[a-z]+(?:-[a-z]+)*(?:'s)?"
_LABEL = re.compile(rf"{_WORD}(?: {_WORD})*")
# Recurring listing language, not a substitute for checking the photograph.
_LISTING = re.compile(
    r"\b(?:amazon(?:basics)?|rivet|stone (?:and|&) beam|movian|alkove|solimo|eono|ravenna|"
    r"ball & cast|civet home|lifestyle newport|movie indre|long lasting|"
    r"brand|collection|model|faux|imported|premium|luxury|stylish|durable|comfortable|"
    r"perfect|ideal|warranty|assembly|easy to|care instructions|dry clean|spot clean|"
    r"machine wash(?:able)?|wipe clean|inches|pounds|centimeters|centimetres)\b"
)
# Category headings, not plural details such as "desk with two drawers".
_CATEGORY = re.compile(
    r"sofas & couches|canapés et divans|benchs|chaises|tischlampen|lampes de table|mesas|"
    r"juegos de muebles|categories|esszimmerstühle|sovrumsmöbler|"
    r"(?:(?!(?:with|and|of) )[a-z]+ ){0,3}(?:chairs|armchairs|sofas|couches|ottomans|stools|barstools|beds|"
    r"tables|desks|rugs|lamps|lights|vases|pillows|planters|nightstands|bookcases|dressers|"
    r"benches|wardrobes|canisters|sideboards|cabinets|clocks|mirrors|pads|notebooks)"
)


def lint_abo_labels(metadata: Mapping) -> tuple[str, ...]:
    """Return unique violations in one package's metadata, or () on success.

    Reviewers still check the type, branding, visible details and provenance
    against the published still. This check needs no Hub or simulator.
    """
    noun = metadata.get('noun')
    labels = metadata.get('language_annotations')
    if not isinstance(labels, (list, tuple)) or not all(isinstance(s, str) for s in labels):
        return ('expected a list of strings',)
    issues = []
    if len(labels) not in (2, 3):
        issues.append('expected two or three labels')
    if len(set(labels)) != len(labels):
        issues.append('duplicate label')
    if not labels or labels[0] != noun or not noun:
        issues.append('first label must equal the noun')
    if len(labels) in (2, 3) and not any(
        f' {term} ' in f' {labels[-1]} ' for term in (noun, *labels[1:-1]) if term
    ):
        issues.append('last label must contain the noun or type')
    is_set = any(label.startswith('set of ') for label in labels)
    for label in labels:
        if len(label.split()) > 8:
            issues.append('over eight words')
        if any(ch.isdigit() for ch in label):
            issues.append('digits')
        if not _LABEL.fullmatch(label):
            issues.append('expected lowercase ASCII words')
        if _LISTING.search(label.lower()):
            issues.append('listing language')
        if not is_set and label != noun and _CATEGORY.fullmatch(label):
            issues.append('plural category')
    return tuple(dict.fromkeys(issues))
