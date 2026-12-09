"""Generate asset-library/index.md, one card per asset package (mkdocs-gen-files).

The cards render a committed snapshot only: ``docs/asset-library/packages.json``,
written by ``scripts/render_asset_previews.py --export-docs`` (which sanitizes
links and text). Its media entries are ``https://huggingface.co/`` URLs pinned to a
commit of the renders dataset (not checked), or paths relative to
``docs/asset-library`` (checked). The build reads no asset repo, render store or
network.

A local media file the snapshot names but the folder lacks, a local one no card names,
or a published package without a render for every class or without licence data
logs a warning, so ``mkdocs build --strict`` fails. With no snapshot, or an empty
one, the page shows an empty state.
"""

from __future__ import annotations

import json
import logging
import re
from html import escape
from pathlib import Path

import mkdocs_gen_files

log = logging.getLogger("mkdocs.plugins.unienv.asset_viewer")
HERE = Path(__file__).resolve().parent
LIBRARY = HERE / "asset-library"
SNAPSHOT, MEDIA = LIBRARY / "packages.json", LIBRARY / "renders"
OUT = Path("asset-library/index.md")
MATRIX = HERE / "backends" / "data" / "collection-matrix.json"
REPROS = HERE / "backends" / "upstream" / "repros"
RESOLUTION = (640, 480)
#: Media entries are relative paths under docs/asset-library (checked) or pinned Hub URLs (not checked).
HUB_MEDIA = "https://huggingface.co/"
BACKENDS = {"mujoco": "MuJoCo", "mjwarp": "MJWarp", "mjx": "MJX", "genesis": "Genesis",
            "isaaclab": "Isaac Lab", "isaaclab-newton": "Isaac Newton", "ovphysx": "OvPhysX"}
#: Collection matrix rows (keyed by work package) that exercise an assembled robot.
MATRIX_ROWS = {"robots/assembled/fr3__franka_hand": "E1", "robots/assembled/fr3__robotiq_2f85": "E2",
               "robots/assembled/fr3__allegro": "E3_allegro", "robots/assembled/fr3__dex3": "E3_dex3",
               "robots/assembled/fr3__aloha_gripper": "E3_aloha_gripper", "robots/assembled/fr3__leap_v1": "E3_leap_v1"}
SECTIONS = (("assembled", "Assembled robots", "Arm and end-effector compositions; load them as an `Embodiment`."),
            ("part", "Robot parts", "Arms and end effectors that the assembled robots are built from."),
            ("object", "Objects", "Rigid objects from the object catalogue."),
            ("hdri", "Environment maps", "HDRIs for dome lighting and backgrounds, shown as tonemapped panoramas."),
            ("texture", "Textures", "Surface textures, shown as swatches."),
            ("test", "Test assets", "Reference assets for testing simulators and controllers, separate from the asset catalogue."))
#: Kinds without geometry: a compact card with the package's own image (class ``preview``), no parity (G7-exempt).
MEDIA_KINDS = {"hdri", "texture"}
GRID = {"assembled": " av-grid--wide", "hdri": " av-grid--media", "texture": " av-grid--media av-grid--swatch"}
TIER_TEXT = {"public": ("Public", "Redistributable for any use"),
             "nc": ("Non-commercial", "At least one file or part is licensed for non-commercial use only")}
INTRO = ("Every asset package in three rendering classes: a classic rasterizer without PBR (MuJoCo GL), a PBR "
         "rasterizer (MuJoCo Filament) and a PBR ray tracer (OVRTX), with its licences and its per-backend loaded "
         "parity. Robots play a short kinematic showcase when in view. The Frame tab draws the package's declared "
         "coordinate frame (G13) on its home pose: up, front and origin, and for end effectors the mount frame, "
         "approach and opening axes and palm and thumb landmarks. Environment maps and textures show their own image.")
EMPTY = ("No asset package has been exported to the docs yet. Run "
         "`python scripts/render_asset_previews.py --export-docs` after rendering.")
FOOTER = ("Renders are keyed by the exact package digest, renderer and renderer `render_epoch`; once a version is "
          "published its renders never change, though a missing rendering class may be added. The docs carry the latest version's renders, exported by "
          "`scripts/render_asset_previews.py`.")
GOOD = {"passed", "pass"}
QUALIFIED = {"passed_with_approximation", "passed_with_documented_gaps", "approximated"}
PLACEHOLDER = ('<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M21 17H7V3h14m0-2H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 '
               '2h14a2 2 0 0 0 2-2V3a2 2 0 0 0-2-2M3 5H1v16a2 2 0 0 0 2 2h16v-2H3m12.96-10.71-2.75 3.54-1.96-2.36L8.5 '
               '15h11l-3.54-4.71Z"/></svg>')
COPY = ('<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M19 21H8V7h11m0-2H8a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h11a2 '
        '2 0 0 0 2-2V7a2 2 0 0 0-2-2m-3-4H4a2 2 0 0 0-2 2v14h2V3h12V1Z"/></svg>')


def _media_ref(value):
    """A snapshot media entry if it is a plain relative path or a Hub URL, else None."""
    if not isinstance(value, str) or not value:
        return None
    if value.startswith(HUB_MEDIA):
        return value
    parts = Path(value).parts
    if ":" in value or value.startswith(("/", "\\")) or ".." in parts:
        return None
    return value


def _section(card):
    if card.get("group") == "test":
        return "test"
    if card["kind"] in MEDIA_KINDS:
        return card["kind"]
    if card["kind"] == "assembled":
        return "assembled"
    return "part" if card["id"].startswith("robots/") else "object"


INSPECTION_LABEL = "inspection coverage"
INSPECTION_PAGES = {"genesis": "genesis", "isaaclab": "isaac-lab", "isaaclab-newton": "isaac-lab", "ovphysx": "isaac-lab"}
INSPECTION_EXPLANATIONS = {
    "collision_geometry": "The audit could not compare the collision shapes the simulator actually uses.",
    "collision_filter": "The audit could not verify which pairs of shapes the simulator allows to collide.",
    "equality_parameters": "The audit could not verify the solver settings for constraints that tie parts together.",
    "actuator_response.impedance": "The drive response was measured, but the audit could not inspect the solver's resistance at that pose.",
    "kinematics": "The older OvPhysX harness could not read back the loaded link poses to compare them.",
}


def _cause_text(value):
    return INSPECTION_LABEL if value == "coverage" else str(value)


def _inspection(row, backend):
    """Expandable note body for passed readback-only gaps, or for a legacy incomplete coverage diagnosis."""
    if not row.get("inspection_notes") and row.get("cause") != "coverage":
        return ""
    notes = row.get("inspection_notes") or row.get("coverage_gaps") or []
    if row.get("inspection_notes") and _status_class(row)[0] == "ok":
        intro = ("The checks that could be inspected were measured and passed. The checks below could not be inspected; "
                 "no pass is claimed for them.")
    elif notes:
        intro = "This result remains incomplete. The recorded gaps are listed below."
    else:
        intro = "This result remains incomplete. No per-check inspection notes were recorded."
    items = []
    for note in notes:
        check, detail = note["check"], note["detail"]
        key = note.get("ledger_key")
        page = INSPECTION_PAGES.get(backend)
        if page and isinstance(key, str) and re.fullmatch(r"[a-z0-9_.-]+", key):
            ref = f'<a href="../backends/{page}/#inspection-{backend}-{key}">Sharp bits: <code>{escape(key)}</code></a>'
        else:
            ref = '<span class="av-muted">No Sharp bits reference recorded for this check.</span>'
        plain = INSPECTION_EXPLANATIONS.get(check, "The backend did not expose enough information to inspect this check.")
        items.append(f'<li><code>{escape(check)}</code><span>{escape(detail)}</span><span>{escape(plain)}</span>{ref}</li>')
    listed = f'<ul class="av-inspection-list">{"".join(items)}</ul>' if items else ""
    return f'<div class="av-inspection-body"><p>{intro}</p>{listed}</div>'


def _status_class(row):
    row = row or {}
    status = row.get("status", "")
    if status == "incomplete" and row.get("cause") == "coverage" and row.get("inspection_notes"):
        return "ok", "passed"  # legacy display only; the published row and snapshot stay unchanged
    if not status:
        return "none", "not run"
    if status == "not_verified":  # admissible but outside the release gate's checks: neutral, not a failure
        return "none", "Not verified"
    if status in GOOD:
        return "ok", status.replace("_", " ")
    if status in QUALIFIED:
        return "qualified", status.replace("_", " ")
    if status == "unexplained":
        return "bad", status
    return "refused", status.replace("_", " ")


def _parity(rows, label, note=""):
    if not isinstance(rows, dict) or not rows:
        return ""
    chips = []
    for key, name in BACKENDS.items():
        row = rows.get(key) or {}
        css, text = _status_class(row)
        detail = [f"{name}: {text}"]
        if row.get("variant") not in (None, "*"):
            detail.append(f"variant {row['variant']}")
        for field in ("rung", "cause", "tracking"):
            if row.get(field):
                value = _cause_text(row[field]) if field == "cause" else row[field]
                detail.append(f"{field} {value}")
        detail += [f"reference {reference}" for reference in _references(row)]
        if isinstance(row.get("give_up"), dict) and row["give_up"].get("reference"):
            detail.append(f"reference {row['give_up']['reference']}")
        chip = (f'<span class="av-dot" aria-hidden="true"></span>{escape(name)}'
                f'<span class="av-sr"> {escape(text)}</span>')
        tooltip = escape("; ".join(detail))
        if inspection := _inspection(row, key):
            badge = f'{chip}<span class="av-inspection-tag">{escape(text)} · inspection notes</span>'
            chips.append(f'<li class="av-inspection-chip"><details class="av-inspection"><summary class="av-chip av-chip--{css}"'
                         f' title="{tooltip}">{badge}</summary>{inspection}</details></li>')
        else:
            chips.append(f'<li class="av-chip av-chip--{css}" title="{tooltip}">{chip}</li>')
    note = f' <span class="av-muted">{escape(note)}</span>' if note else ""
    return (f'<div class="av-parity"><div class="av-label">{escape(label)}{note}</div><ul>{"".join(chips)}</ul>'
            f'{_notes(rows)}</div>')


def _repro_page(name):
    """The upstream repro page that links ``name``, a bare file name among the repro files (e.g. a log a give-up
    row cites), as a docs path; None unless exactly one page links it."""
    if "/" in name or "\\" in name or ":" in name or not (REPROS / name).is_file():
        return None
    pages = [page for page in sorted(REPROS.glob("*.md")) if f"]({name})" in page.read_text(encoding="utf-8")]
    return f"docs/{pages[0].relative_to(HERE).as_posix()}" if len(pages) == 1 else None


def _tracking(value):
    """A tracking reference as a link when it is a web URL or a page of these docs (or a repro file its repro
    page links), else as code."""
    if value.startswith(("https://", "http://")):
        return f'<a href="{escape(value)}">{escape(value)}</a>'
    path, _, anchor = value.partition("#")
    if path.startswith("docs/") and path.endswith(".md") and ".." not in path and ":" not in path:
        page = path.removeprefix("docs/").removesuffix(".md")
        page = page.removesuffix("index") if page == "index" or page.endswith("/index") else page + "/"
        return f'<a href="../{escape(page)}{"#" + escape(anchor) if anchor else ""}">{escape(value)}</a>'
    if page := _repro_page(value):
        return _tracking(page)
    return f"<code>{escape(value)}</code>"


def _references(row):
    """A parity row's named triage references, each with the checks (and their subjects) it explains:
    {reference: {check: [subject, ...]}}, in snapshot order. A legacy reference names no check."""
    grouped = {}
    for entry in row.get("references") or ():
        if isinstance(entry, dict) and isinstance(entry.get("reference"), str) and entry["reference"]:
            checks = grouped.setdefault(entry["reference"], {})
            if entry.get("check"):
                subjects = checks.setdefault(str(entry["check"]), [])
                if entry.get("subject") and str(entry["subject"]) not in subjects:
                    subjects.append(str(entry["subject"]))
    return grouped


def _reference(reference, checks):
    """One triage reference as a link, followed by the checks it explains."""
    explained = "; ".join(f"{check}: {', '.join(subjects)}" if subjects else check for check, subjects in checks.items())
    return (f'<span class="av-muted">reference</span> {_tracking(reference)}'
            + (f' <span class="av-muted">({escape(explained)})</span>' if explained else ""))


def _notes(rows):
    """Each backend's status and notes as readable text, in a block that starts closed. Plain passes, and
    plain ``not_verified`` rows, with nothing to add are each listed on one line."""
    items, plain, unverified = [], [], []
    for key, name in BACKENDS.items():
        row = rows.get(key) or {}
        css, text = _status_class(row)
        fields = [(field, _cause_text(row[field]) if field == "cause" else str(row[field]))
                  for field in ("variant", "rung", "cause", "tracking")
                  if row.get(field) and not (field == "variant" and row[field] == "*")]
        references = _references(row)
        give_up = row.get("give_up") if isinstance(row.get("give_up"), dict) else {}
        inspection = _inspection(row, key)
        if css == "ok" and not fields and not references and not give_up and not inspection:
            plain.append(name)
            continue
        if row.get("status") == "not_verified" and not fields and not references and not give_up:
            unverified.append(name)
            continue
        detail = " · ".join([*(f'<span class="av-muted">{field}</span> '
                               f'{_tracking(value) if field == "tracking" else escape(value)}' for field, value in fields),
                             *(_reference(reference, checks) for reference, checks in references.items()),
                             *([f'<span class="av-muted">gave up</span> {escape(str(give_up["detail"]))}']
                               if give_up.get("detail") else []),
                             *([_reference(str(give_up["reference"]), {})] if give_up.get("reference") else [])])
        detail = f'<span class="av-note-detail">{detail}</span>' if detail else ""
        more = (f'<details class="av-inspection av-note-inspection"><summary>Inspection notes</summary>{inspection}</details>'
                if inspection else "")
        items.append(f'<li class="av-note--{css}"><span class="av-note-head"><span class="av-dot" aria-hidden="true">'
                     f'</span><span class="av-note-name">{escape(name)}</span> {escape(text)}</span>{detail}{more}</li>')
    passed = (f'<p class="av-note--ok av-notes-plain"><span class="av-dot" aria-hidden="true"></span>'
              f'Passed, no notes: {escape(", ".join(plain))}</p>' if plain else "")
    passed += (f'<p class="av-note--none av-notes-plain"><span class="av-dot" aria-hidden="true"></span>'
               f'Not verified: {escape(", ".join(unverified))}</p>' if unverified else "")
    listed = f'<ul class="av-notes-list">{"".join(items)}</ul>' if items else ""
    return f'<details class="av-details av-notes"><summary>Notes per backend</summary>{listed}{passed}</details>'


def _snippet(card):
    snippet, assembled = card["snippet"], card["kind"] == "assembled"
    # Split the ref over two string literals so it fits a card; Python joins them.
    call, name = ("Embodiment.from_assembled", "robot") if assembled else ("Asset.load", "asset")
    lines = ["from unienv_sim_collection.embodiments import Embodiment" if assembled else "from unienv_sim import Asset",
             "", f"{name} = {call}(", f'    "hf://{snippet["repo"]}/"', f'    "{snippet["ref"]}"', ")"]
    code = "\n".join(lines)
    try:
        from pygments import highlight
        from pygments.formatters import HtmlFormatter
        from pygments.lexers import PythonLexer

        body = highlight(code, PythonLexer(), HtmlFormatter(nowrap=True))
    except ImportError:
        body = escape(code)
    note = (f'<p class="av-note">Not published yet; until then load <code>{escape(snippet["local"])}</code>.</p>'
            if snippet.get("local") else "")
    return (f'<div class="av-snippet highlight"><pre><code>{body}</code></pre>'
            f'<button type="button" class="av-copy" data-av-copy aria-label="Copy snippet" title="Copy snippet">{COPY}'
            f'</button></div>{note}')


def _licences(card):
    rows = [(f"<code>{escape(row['file'])}</code>" if "file" in row else f'<span class="av-part">{escape(row["part"])}</span>',
             row["license"] or "—") for row in card["license_rows"]]
    if not rows:
        return '<p class="av-missing-data">No licence data</p>'
    body = "".join(f'<tr><th scope="row">{key}</th><td>{escape(label)}</td></tr>' for key, label in rows)
    return f'<table class="av-licences"><caption class="av-label">Licences</caption><tbody>{body}</tbody></table>'


def _filament_deferral(snapshot):
    """Allow only an explicitly recorded, content-pinned Filament deferral."""
    row = (snapshot.get("media_deferrals") or {}).get("filament") or {}
    keys = row.get("render_keys")
    if (row.get("reason") != "Vulkan GPU pinning is unverified"
            or row.get("until") != "a verified GPU1 Filament path exists"
            or not isinstance(keys, list) or not keys
            or any(not isinstance(k, str) or not re.fullmatch(r"[0-9a-f]{64}", k) for k in keys)):
        return set()
    return set(keys)


def _media(card, classes, slug, filament_deferrals=()):
    tabs, frames, missing = [], [], []
    for i, klass in enumerate(classes):
        entry = card["media"].get(klass["key"])
        pending = (entry is None and klass.get("route") == "mujoco.filament"
                   and klass["key"] == "raster-pbr" and card.get("render_key") in filament_deferrals)
        if entry and _media_ref(entry.get("still")) is None:
            entry = None
        note = (entry or {}).get("note", "")
        active = ' aria-selected="true" tabindex="0"' if i == 0 else ' aria-selected="false" tabindex="-1"'
        mark = '<span class="av-approx" aria-hidden="true">≈</span>' if note else ""
        tabs.append(f'<button type="button" role="tab" id="{slug}-{i}" aria-controls="{slug}-p{i}" '
                    f'title="{escape(klass["renderer"] + (f" · {note}" if note else ""))}"{active}>'
                    f'<span class="av-tab-class">{escape(klass["label"])}{mark}</span>'
                    f'<span class="av-tab-name">{escape(klass["renderer"])}</span></button>')
        if entry:
            body = (f'<img src="{escape(entry["still"])}" loading="lazy" decoding="async" width="{RESOLUTION[0]}" '
                    f'height="{RESOLUTION[1]}" alt="{escape(card["title"])} '
                    f'{"frame sheet" if klass["key"] == "frame" else "rendered with " + escape(klass["renderer"])}">')
            if _media_ref(entry.get("motion")):
                body += (f'<video muted loop playsinline preload="none" disablepictureinpicture aria-hidden="true" '
                         f'data-src="{escape(entry["motion"])}" data-poster="{escape(entry["still"])}"></video>'
                         f'<span class="av-motion-badge" aria-hidden="true">Motion</span>')
        else:
            if not pending:
                missing.append(klass["label"])
            label = "Filament preview pending" if pending else "Not rendered yet"
            reason = ('<code>Vulkan GPU pinning is unverified</code>' if pending else
                      f'<code>{escape(klass["renderer"])}</code>')
            body = f'<div class="av-placeholder">{PLACEHOLDER}<span>{label}</span>{reason}</div>'
        frames.append(f'<div class="av-frame" role="tabpanel" id="{slug}-p{i}" aria-labelledby="{slug}-{i}"'
                      f'{"" if i == 0 else " hidden"}>{body}</div>')
    poses = []
    by_pose = {entry["keyframe"]: entry for entry in card["media"].values() if "keyframe" in entry}
    for name in card.get("keyframes") or []:
        entry = by_pose.get(name) or {}
        if (still := _media_ref(entry.get("still"))) is None:
            continue
        i = len(frames)
        note = entry.get("note") or ""
        poses.append(f'<button type="button" role="tab" id="{slug}-{i}" aria-controls="{slug}-p{i}" aria-selected="false" '
                     f'tabindex="-1" title="{escape(f"Keyframe {name} · MuJoCo Filament" + (f" · {note}" if note else ""))}">'
                     f'{escape(name)}</button>')
        frames.append(f'<div class="av-frame" role="tabpanel" id="{slug}-p{i}" aria-labelledby="{slug}-{i}" hidden>'
                      f'<img src="{escape(still)}" loading="lazy" decoding="async" width="{RESOLUTION[0]}" '
                      f'height="{RESOLUTION[1]}" alt="{escape(card["title"])} in its {escape(name)} keyframe pose"></div>')
    pose_row = (f'<div class="av-poses" role="presentation"><span class="av-label" aria-hidden="true">Pose</span>'
                f'{"".join(poses)}</div>' if poses else "")
    label = "Rendering class or keyframe pose" if poses else "Rendering class"
    html = (f'<div class="av-media" data-av-media><div class="av-stage">{"".join(frames)}</div>'
            f'<div role="tablist" aria-label="{label}"><div class="av-tabs" role="presentation">{"".join(tabs)}</div>'
            f'{pose_row}</div></div>')
    return html, missing


def _media_card(card, slug):
    """A compact card for an image package: its image, id, version, licences and source."""
    pid, entry = card["id"], card["media"].get("preview") or {}
    still = _media_ref(entry.get("still"))
    if card["published"] and still is None:
        log.warning("asset viewer: published package %s@%s has no preview image", pid, card["version"])
    if card["published"] and not card["license_complete"]:
        log.warning("asset viewer: published package %s@%s lacks licence data", pid, card["version"])
    size = (640, 320) if card["kind"] == "hdri" else (512, 512)
    image = (f'<img src="{escape(still)}" loading="lazy" decoding="async" width="{size[0]}" height="{size[1]}" '
             f'alt="{escape(card["title"])}">' if still else
             f'<div class="av-placeholder">{PLACEHOLDER}<span>No preview yet</span></div>')
    note = f' title="{escape(entry["note"])}"' if entry.get("note") else ""
    badges = ("" if card["published"] else
              '<span class="av-badge av-badge--staged" title="Staged locally; not on the Hub yet">Staged</span>')
    licences = (f'<span class="av-label">Licence</span> {escape(", ".join(card["licenses"]))}' if card["licenses"]
                else '<span class="av-missing-data">No licence data</span>')
    if source := card.get("source"):
        host = source["url"].split("//", 1)[1].split("/", 1)[0].removeprefix("www.")
        licences += f' · <a href="{escape(source["url"])}">{escape(host)}</a>'
    search = " ".join([pid, card["title"], *card["annotations"]]).lower()
    return (f'<article class="av-card av-card--media" id="{slug}" data-av-card data-kind="{_section(card)}" '
            f'data-search="{escape(search)}"><div class="av-thumb av-thumb--{card["kind"]}"{note}>{image}</div>'
            f'<div class="av-body"><header class="av-head"><h3 class="av-title">{escape(card["title"])}</h3>'
            f'<span class="av-version" title="Exact version">v{escape(card["version"])}</span></header>'
            f'<code class="av-id">{escape(pid)}</code><p class="av-licence-line">{licences}</p>{badges}</div></article>')


def _card(card, classes, matrix, filament_deferrals=()):
    pid, tier = card["id"], card["tier"]
    slug = "av-" + pid.replace("/", "-").replace("_", "-")
    if card["kind"] in MEDIA_KINDS:
        return _media_card(card, slug)
    media, missing = _media(card, classes, slug, filament_deferrals)
    if card["published"]:
        if missing:
            log.warning("asset viewer: published package %s@%s has no render for %s", pid, card["version"], ", ".join(missing))
        if not card["license_complete"]:
            log.warning("asset viewer: published package %s@%s lacks licence data", pid, card["version"])
    tier_name, tier_help = TIER_TEXT[tier]
    badges = [f'<span class="av-badge av-badge--{tier}" title="{escape(tier_help)}">{tier_name}</span>']
    if card["nc"] and tier != "nc":
        badges.append('<span class="av-badge av-badge--nc" title="A part is licensed for non-commercial use only">NC</span>')
    badges.append('<span class="av-badge av-badge--published">Published</span>' if card["published"] else
                  '<span class="av-badge av-badge--staged" title="Staged locally; not on the Hub yet">Staged · not published</span>')
    subtitle = f'<p class="av-sub">{escape(card["subtitle"])}</p>' if card["subtitle"] else ""
    if source := card.get("source"):
        rev = f' @ <code>{escape(source["rev"])}</code>' if source.get("rev") else ""
        subtitle += (f'<p class="av-sub">Source <a href="{escape(source["url"])}">'
                     f'{escape(source["url"].split("//", 1)[1])}</a>{rev}</p>')
    matrix_row = MATRIX_ROWS.get(pid)
    parity = _parity(card["parity"], "Loaded parity (G7)") or (
        '<div class="av-parity"><div class="av-label">Loaded parity (G7)</div><p class="av-empty">No parity rows recorded yet.</p></div>')
    collection = (_parity(matrix[matrix_row], "Collection checks", matrix_row.replace("_", " "))
                  if matrix_row and matrix_row in matrix else "")
    summary = (f'<p class="av-licence-line"><span class="av-label">Licences</span> {escape(", ".join(card["licenses"]))}</p>'
               if card["licenses"] else '<p class="av-missing-data">No licence data</p>')
    has_inspection = any(r.get("inspection_notes") or r.get("cause") == "coverage" for r in card["parity"].values())
    search = " ".join([pid, card["title"], *card["annotations"], tier_name,
                       INSPECTION_LABEL if has_inspection else ""]).lower()
    return (f'<article class="av-card" id="{slug}" data-av-card data-kind="{_section(card)}" data-search="{escape(search)}">'
            f'{media}<div class="av-body"><header class="av-head"><h3 class="av-title">{escape(card["title"])}</h3>'
            f'<span class="av-version" title="Exact version">v{escape(card["version"])}</span></header>'
            f'<code class="av-id">{escape(pid)}</code>{subtitle}<div class="av-badges">{"".join(badges)}</div>'
            f'{_snippet(card)}{summary}{parity}'
            f'<details class="av-details"><summary>Licences per file and part{" · collection checks" if collection else ""}</summary>'
            f'{_licences(card)}{collection}</details>'
            f'</div></article>')


def _check_media(cards):
    """Every named local media file exists, every entry is a local path or Hub URL, and every media file is named."""
    named = {entry[kind] for card in cards for entry in card["media"].values() for kind in ("still", "motion") if entry.get(kind)}
    for rel in sorted(named):
        if _media_ref(rel) is None:
            log.warning("asset viewer: media entry %r is neither a relative path nor a %s URL", rel, HUB_MEDIA)
        elif not rel.startswith(HUB_MEDIA) and not (LIBRARY / rel).is_file():
            log.warning("asset viewer: %s is named by packages.json but missing", rel)
    present = {path.relative_to(LIBRARY).as_posix() for path in MEDIA.rglob("*") if path.is_file()} if MEDIA.is_dir() else set()
    for rel in sorted(present - named):
        log.warning("asset viewer: %s is not named by packages.json (orphaned media)", rel)


def main():
    snapshot = json.loads(SNAPSHOT.read_text(encoding="utf-8")) if SNAPSHOT.is_file() else {"classes": [], "packages": []}
    cards, classes = snapshot["packages"], snapshot["classes"]
    filament_deferrals = _filament_deferral(snapshot)
    _check_media(cards)
    matrix = json.loads(MATRIX.read_text(encoding="utf-8"))
    grouped = {key: [] for key, _, _ in SECTIONS}
    for card in cards:
        grouped[_section(card)].append(card)
    filters = "".join(f'<button type="button" aria-pressed="false" data-av-filter="{key}">{title}</button>'
                      for key, title, _ in SECTIONS if key != "test" or grouped[key])
    toolbar = ('<div class="av-toolbar" data-av-toolbar><div class="av-filters" role="group" aria-label="Filter by kind">'
               f'<button type="button" aria-pressed="true" data-av-filter="all">All</button>{filters}</div>'
               '<input type="search" class="av-search" placeholder="Filter by id, name, or parity note" aria-label="Filter assets"'
               ' data-av-search></div>')
    legend = "".join(f'<span class="av-chip av-chip--{css}"><span class="av-dot"></span>{text}</span>' for css, text in (
        ("ok", "passed"), ("qualified", "passed with approximation or documented gaps"),
        ("ok", "passed with inspection notes"), ("refused", "refused with evidence"),
        ("bad", "unexplained"), ("none", "not run or not verified")))
    lines = ["---", "hide:", "  - navigation", "  - toc", "---", "", "# Asset Library", "", INTRO, "", toolbar, "",
             f'<div class="av-legend" aria-label="Parity legend">{legend}</div>', "",
             "Inspection coverage describes what a backend could not inspect. A passed row with inspection notes passed "
             "the checks that were measured; the listed gaps were not checked.", ""]
    if not cards:
        lines += ['!!! note "No packages yet"', "", f"    {EMPTY}", ""]
    for key, title, blurb in SECTIONS:
        if group := grouped[key]:
            lines += [f"## {title} {{ data-av-section=\"{key}\" }}", "", blurb, "",
                      f'<div class="av-grid{GRID.get(key, "")}" data-av-section="{key}">',
                      *(_card(card, classes, matrix, filament_deferrals) for card in group), "</div>", ""]
    lines += [FOOTER, ""]
    with mkdocs_gen_files.open(OUT.as_posix(), "w") as out:
        out.write("\n".join(lines))


main()
