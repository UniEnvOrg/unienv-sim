"""Generate asset-library/index.md, one card per asset package (mkdocs-gen-files).

Cards come from package metadata only (no simulator is imported): id, exact
version, tier, per-file and per-part licences, the G7 ``parity`` rows, the
collection matrix row for assembled robots, and a load snippet. Images and videos
are keyed on (content hash, renderer, render_epoch); see
scripts/render_asset_previews.py. They are copied into the built site only and
never committed.

Inputs, from ``extra.asset_viewer`` in mkdocs.yml (each defaults to an environment variable):

- ``published``: published asset repos (``UNIENV_SIM_ASSETS_PUBLISHED``), as ``dir://PATH``
  roots in A4's layout: ``index.json`` and ``packages/<id>/<version>/sidecar.json``.
  The latest unyanked version of each package is listed; tier, licences,
  attribution and parity come from its sidecar, renders from its ``renders/``
  directory or the render store;
- ``staged``: local package roots (``UNIENV_SIM_ASSETS_LOCAL``), shown as staged, not published;
- ``render_store``: the render store (``UNIENV_SIM_ASSET_RENDERS``).

A published package without a still for every renderer, or without licence data,
logs a warning, so ``mkdocs build --strict`` fails. Staged packages are tolerated.
"""

from __future__ import annotations

import json
import logging
import os
import re
import sys
import zipfile
from html import escape
from pathlib import Path

import mkdocs_gen_files
from unienv_sim.assets.manifest import license_labels, package_tier
from unienv_sim_assets.ref import AssetRef, Version, parse_ref

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
try:
    import render_asset_previews as previews
finally:
    sys.path.pop(0)

log = logging.getLogger("mkdocs.plugins.unienv.asset_viewer")
OUT = Path("asset-library/index.md")
MEDIA = Path("asset-library/renders")
MATRIX = Path("docs/backends/data/collection-matrix.json")
BACKENDS = {"mujoco": "MuJoCo", "mjwarp": "MJWarp", "mjx": "MJX", "genesis": "Genesis",
            "isaaclab": "Isaac Lab", "isaaclab-newton": "Isaac Newton", "ovphysx": "OvPhysX"}
#: Collection matrix rows (keyed by work package) that exercise an assembled robot.
MATRIX_ROWS = {"robots/assembled/fr3__franka_hand": "E1", "robots/assembled/fr3__robotiq_2f85": "E2",
               "robots/assembled/fr3__allegro": "E3_allegro", "robots/assembled/fr3__dex3": "E3_dex3",
               "robots/assembled/fr3__aloha_gripper": "E3_aloha_gripper", "robots/assembled/fr3__leap_v1": "E3_leap_v1"}
SECTIONS = (("assembled", "Assembled robots", "Arm and end-effector compositions; load them as an `Embodiment`."),
            ("part", "Robot parts", "Arms and end effectors that the assembled robots are built from."),
            ("object", "Objects", "Rigid objects from the object catalogue."))
REPOS = {"public": "UniEnvOrg/unienv-sim-assets", "nc": "UniEnvOrg/unienv-sim-assets-nc"}
TIER_TEXT = {"public": ("Public", "Redistributable for any use"),
             "nc": ("Non-commercial", "At least one file or part is licensed for non-commercial use only")}
INTRO = ("Every asset package in three rendering classes: a classic rasterizer without PBR (MuJoCo GL), a PBR "
         "rasterizer (MuJoCo Filament) and a PBR ray tracer (OVRTX), with its licences and its per-backend loaded "
         "parity. Robots play a short kinematic showcase when in view.")
EMPTY = ("No asset package is published or staged in this build. Set `UNIENV_SIM_ASSETS_LOCAL` to "
         "staged package roots and `UNIENV_SIM_ASSET_RENDERS` to a render store to preview them.")
FOOTER = ("Renders are made once per package content hash, renderer and renderer `render_epoch`, and never "
          "regenerated; see `scripts/render_asset_previews.py`. They are not stored in git.")
GOOD = {"passed", "pass"}
PLAIN = {"light.angle": "hard key shadow", "dome.texture": "HDRI reduced to ambient and a key",
         "dome.visibility": "HDRI visible as the background", "background.color": "background colour dropped"}
APPROXIMATE = {"approximated", "baked", "dropped", "refused"}  # "mapped" (EV100 exposure) matches exactly
#: Bakes the core reports that change no pixel: RTX's dome orientation is a lossless texel reindex.
EXACT_BAKES = {"output.isaac.dome_latlong_orientation"}
QUALIFIED = {"passed_with_approximation", "passed_with_documented_gaps", "approximated"}


def _config():
    extra = (mkdocs_gen_files.config.extra or {}).get("asset_viewer") or {}
    pick = lambda key, env: (extra.get(key) or os.environ.get(env) or "")
    roots = lambda value: [p for p in re.split(rf"{re.escape(os.pathsep)}(?!//)", str(value)) if p]  # keeps dir://
    return (roots(pick("staged", "UNIENV_SIM_ASSETS_LOCAL")), roots(pick("published", "UNIENV_SIM_ASSETS_PUBLISHED")),
            previews.store_root(pick("render_store", previews.STORE_ENV)))


def _published(roots):
    """{(id, version): (Package, sidecar)} for the latest unyanked version in each A4 repo."""
    found = {}
    for root in roots:
        base = Path(root.removeprefix("dir://")).expanduser()
        index = json.loads((base / "index.json").read_text(encoding="utf-8"))
        for pid, versions in sorted(index["packages"].items()):
            live = [v for v, row in versions.items() if row.get("yanked") is None]
            if not live:
                continue
            version = max(live, key=lambda v: Version.parse(v).precedence)
            folder = base / "packages" / pid / version
            sidecar = json.loads((folder / "sidecar.json").read_text(encoding="utf-8"))
            if sidecar["digest"] != versions[version]["digest"]:
                log.warning("asset viewer: %s@%s sidecar digest differs from %s", pid, version, base / "index.json")
                continue
            metadata = {**_archived_metadata(folder, sidecar), "licenses": sidecar["file_licenses"],
                        **{key: sidecar[key] for key in ("id", "version", "kind", "attribution", "parity")}}
            ref = str(AssetRef(pid, version, REPOS[sidecar["tier"]], sidecar["digest"]))
            found.setdefault((pid, version), (previews.Package(ref, folder, metadata), sidecar))
    return found


def _archived_metadata(folder, sidecar):
    """The package's own package.json (name, description, annotations), read from its archive."""
    for archive in sidecar.get("archives") or []:
        with zipfile.ZipFile(folder / archive["name"]) as bundle:
            if "package.json" in bundle.namelist():
                return json.loads(bundle.read("package.json"))
    return {}


def _key(ref):
    parsed = parse_ref(ref)
    return parsed.id, (parsed.spec or "").removeprefix("=")


def _title(metadata):
    """An explicit name or description; for an opaque catalogue code, its annotations' shared phrase."""
    extra = metadata.get("metadata") or {}
    for value in (metadata.get("name"), extra.get("name"), metadata.get("description"), extra.get("description")):
        if isinstance(value, str) and value.strip():
            return value.strip()[0].upper() + value.strip()[1:]
    slug = metadata["id"].rsplit("/", 1)[-1]
    if "_" not in slug and any(c.isdigit() for c in slug) and (phrase := _shared_phrase(extra.get("language_annotations") or [])):
        return phrase[0].upper() + phrase[1:]
    pretty = lambda w: " ".join(t.upper() if any(c.isdigit() for c in t) else t.capitalize() for t in w.split("_"))
    return " × ".join(map(pretty, slug.split("__")))


def _shared_phrase(annotations):
    """The longest run of two or more words that appears in at least two annotations."""
    seen, best = {}, ""
    for i, text in enumerate(annotations):
        words = text.lower().split()
        for n in range(2, len(words) + 1):
            for k in range(len(words) - n + 1):
                seen.setdefault(" ".join(words[k:k + n]), set()).add(i)
    for phrase, where in seen.items():
        if len(where) > 1 and (len(phrase.split()), len(phrase)) > (len(best.split()), len(best)):
            best = phrase
    return best


def _section(metadata):
    kind = metadata.get("kind", "")
    if kind == "assembled":
        return "assembled"
    return "part" if metadata["id"].startswith("robots/") else "object"


def _status_class(row):
    status = (row or {}).get("status", "")
    if not status:
        return "none", "not run"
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
                detail.append(f"{field} {row[field]}")
        chips.append(f'<li class="av-chip av-chip--{css}" title="{escape("; ".join(detail))}">'
                     f'<span class="av-dot" aria-hidden="true"></span>{escape(name)}'
                     f'<span class="av-sr"> {escape(text)}</span></li>')
    note = f' <span class="av-muted">{escape(note)}</span>' if note else ""
    return f'<div class="av-parity"><div class="av-label">{escape(label)}{note}</div><ul>{"".join(chips)}</ul></div>'


def _caret(version):
    """The widest compatible selector: ``^0.<minor>`` before 1.0 (minors may break), else ``^<major>``."""
    parsed = Version.parse(version)
    return f"^0.{parsed.minor}" if parsed.major == 0 else f"^{parsed.major}"


def _snippet(package, tier, published):
    pid, version = package.metadata["id"], package.metadata["version"]
    assembled = package.metadata.get("kind") == "assembled"
    head, tail = f"hf://{REPOS[tier]}/", f"{pid}@{_caret(version)}"
    note = "" if published else f"Not published yet; until then load <code>local://{escape(pid)}@{escape(version)}</code>."
    # Split the ref over two string literals so it fits a card; Python joins them.
    call, name = ("Embodiment.from_assembled", "robot") if assembled else ("Asset.load", "asset")
    lines = ["from unienv_sim_collection.embodiments import Embodiment" if assembled else "from unienv_sim import Asset",
             "", f"{name} = {call}(", f'    "{head}"', f'    "{tail}"', ")"]
    code = "\n".join(lines)
    try:
        from pygments import highlight
        from pygments.formatters import HtmlFormatter
        from pygments.lexers import PythonLexer

        body = highlight(code, PythonLexer(), HtmlFormatter(nowrap=True))
    except ImportError:
        body = escape(code)
    return (f'<div class="av-snippet highlight"><pre><code>{body}</code></pre>'
            f'<button type="button" class="av-copy" data-av-copy aria-label="Copy snippet" title="Copy snippet">'
            f'<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M19 21H8V7h11m0-2H8a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h11a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2m-3-4H4a2 2 0 0 0-2 2v14h2V3h12V1Z"/></svg>'
            f'</button></div>' + (f'<p class="av-note">{note}</p>' if note else ""))


def _licences(package, parts):
    rows = [(f"<code>{escape(pattern)}</code>", label) for pattern, label in (package.metadata.get("licenses") or {}).items()]
    for part in parts:
        labels = license_labels(part.metadata.get("licenses")) if part else ()
        ref = f"{part.metadata['id']}@{part.metadata['version']}" if part else "missing part"
        rows.append((f'<span class="av-part">{escape(ref)}</span>', ", ".join(labels) or "—"))
    if not rows:
        return '<p class="av-missing-data">No licence data</p>'
    body = "".join(f'<tr><th scope="row">{key}</th><td>{escape(label)}</td></tr>' for key, label in rows)
    return f'<table class="av-licences"><caption class="av-label">Licences</caption><tbody>{body}</tbody></table>'


def _media(package, digest, roots, slug):
    """Renderer tabs; each renderer's files come from the first root (a version's renders/, the store) holding a still."""
    title = _title(package.metadata)
    tabs, frames, missing = [], [], []
    for i, (name, renderer) in enumerate(previews.VIEWER.items()):
        found = [previews.outputs(previews.render_dir(root, name), animated=True) for root in roots]
        files = next((f for f in found if f["still"].is_file()), found[0] if found else {})
        still, motion = files.get("still"), files.get("motion")
        active = ' aria-selected="true" tabindex="0"' if i == 0 else ' aria-selected="false" tabindex="-1"'
        note = renderer.note or (_lighting_note(still.with_suffix(".json")) if still is not None else "")
        hover = renderer.label + (f" · {note}" if note else "")
        mark = '<span class="av-approx" aria-hidden="true">≈</span>' if note else ""
        tabs.append(f'<button type="button" role="tab" id="{slug}-{i}" aria-controls="{slug}-p{i}" title="{escape(hover)}"{active}>'
                    f'<span class="av-tab-class">{escape(renderer.tab)}{mark}</span>'
                    f'<span class="av-tab-name">{escape(renderer.label)}</span></button>')
        hidden = "" if i == 0 else " hidden"
        if still is not None and still.is_file():
            rel = MEDIA / (digest or slug) / still.parent.relative_to(next(r for r in roots if still.is_relative_to(r)))
            _copy(still, rel / still.name)
            body = (f'<img src="{_url(rel / still.name)}" loading="lazy" decoding="async" width="{previews.RESOLUTION[0]}" '
                    f'height="{previews.RESOLUTION[1]}" alt="{escape(title)} rendered with {escape(renderer.label)}">')
            if motion is not None and motion.is_file():
                _copy(motion, rel / motion.name)
                body += (f'<video muted loop playsinline preload="none" disablepictureinpicture aria-hidden="true" '
                         f'data-src="{_url(rel / motion.name)}" data-poster="{_url(rel / still.name)}"></video>'
                         f'<span class="av-motion-badge" aria-hidden="true">Motion</span>')
        else:
            missing.append(name)
            body = (f'<div class="av-placeholder"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M21 17H7V3h14m0-2H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V3a2 2 0 0 0-2-2M3 5H1v16a2 2 0 0 0 2 2h16v-2H3m12.96-10.71-2.75 3.54-1.96-2.36L8.5 15h11l-3.54-4.71Z"/></svg>'
                    f'<span>No {escape(renderer.label)} render yet</span>'
                    f'<code>epoch {renderer.render_epoch}</code></div>')
        frames.append(f'<div class="av-frame" role="tabpanel" id="{slug}-p{i}" aria-labelledby="{slug}-{i}"{hidden}>{body}</div>')
    html = (f'<div class="av-media" data-av-media><div class="av-stage">{"".join(frames)}</div>'
            f'<div class="av-tabs" role="tablist" aria-label="Rendering class">{"".join(tabs)}</div></div>')
    return html, missing


def _lighting_note(record):
    """Approximations the core reported when it built this renderer's lighting, if any."""
    if not record.is_file():
        return ""
    lighting = json.loads(record.read_text(encoding="utf-8")).get("lighting") or {}
    parts = []
    if (lighting.get("selection") or {}).get("option") not in (None, "studio"):
        parts.append("uniform sky in place of the HDRI environment")
    for item in lighting.get("fallbacks") or []:
        if item.get("category") in APPROXIMATE and item.get("rule_id") not in EXACT_BAKES:
            parts.append(PLAIN.get(item.get("feature"), f"{item.get('feature')}: {item.get('action')}"))
    return "approx. lighting: " + "; ".join(dict.fromkeys(parts)) if parts else ""


def _url(path):
    return path.relative_to("asset-library").as_posix()


def _copy(source, target):
    with mkdocs_gen_files.open(target.as_posix(), "wb") as out:
        out.write(source.read_bytes())


def _part_refs(package, sidecar):
    return list(sidecar["parts"].values()) if sidecar else previews.part_refs(package)


def _render_key(package, sidecar, packages):
    """The render store key: the resolver digest for a staged package, the sidecar digest when published."""
    if sidecar is None:
        return previews.content_hash(package.ref)
    parts = [packages[_key(ref)] for ref in _part_refs(package, sidecar)]
    return previews.combine(sidecar["digest"].removeprefix("sha256:"), (_render_key(*part, packages) for part in parts))


def _card(package, sidecar, packages, store, matrix):
    meta, pid = package.metadata, package.metadata["id"]
    published = sidecar is not None
    parts = [packages.get(_key(ref), (None,))[0] for ref in _part_refs(package, sidecar)]
    labels = set(license_labels(meta.get("licenses")))
    for part in parts:
        labels |= set(license_labels(part.metadata.get("licenses")) if part else ())
    tier = sidecar["tier"] if published else package_tier(labels)
    nc = any(package_tier(license_labels(p.metadata.get("licenses"))) == "nc" for p in [package, *filter(None, parts)])
    slug = "av-" + pid.replace("/", "-").replace("_", "-")
    try:
        digest = _render_key(package, sidecar, packages)
    except (OSError, ValueError, KeyError) as exc:  # a broken package still gets a card, without renders
        log.info("asset viewer: cannot hash %s: %s", package.ref, exc)
        digest = None
    roots = [*([package.path / "renders"] if published else []), *([store / digest] if store and digest else [])]
    media, missing = _media(package, digest, roots, slug)
    if published:
        if missing:
            log.warning("asset viewer: published package %s has no render for %s", package.ref, ", ".join(missing))
        if not license_labels(meta.get("licenses")) or None in parts or any(
                not license_labels(p.metadata.get("licenses")) for p in parts):
            log.warning("asset viewer: published package %s lacks licence data", package.ref)
    tier_name, tier_help = TIER_TEXT[tier]
    badges = [f'<span class="av-badge av-badge--{tier}" title="{escape(tier_help)}">{tier_name}</span>']
    if nc and tier != "nc":
        badges.append('<span class="av-badge av-badge--nc" title="A part is licensed for non-commercial use only">NC</span>')
    badges.append('<span class="av-badge av-badge--published">Published</span>' if published else
                  '<span class="av-badge av-badge--staged" title="Staged locally; not on the Hub yet">Staged · not published</span>')
    annotations = (meta.get("metadata") or {}).get("language_annotations") or []
    title = _title(meta)
    short = [a for a in annotations if len(a) <= 48 and a.lower() != title.lower()]
    note = next((a for a in reversed(short) if title.lower() in a.lower()), short[-1] if short else "")
    subtitle = f'<p class="av-sub">{escape(note)}</p>' if note else ""
    attribution = meta.get("attribution") or {}
    if attribution.get("url"):
        rev = attribution.get("rev", "")
        subtitle += (f'<p class="av-sub">Source <a href="{escape(attribution["url"])}">{escape(attribution["url"].split("//")[-1])}</a>'
                     f'{" @ <code>" + escape(rev[:8]) + "</code>" if rev else ""}</p>')
    matrix_row = MATRIX_ROWS.get(pid)
    parity = _parity(meta.get("parity"), "Loaded parity (G7)")
    collection = (_parity(matrix[matrix_row], "Collection checks", matrix_row.replace("_", " "))
                  if matrix_row and matrix_row in matrix else "")
    if not parity:
        parity = '<div class="av-parity"><div class="av-label">Loaded parity (G7)</div><p class="av-empty">No parity rows recorded yet.</p></div>'
    summary = (f'<p class="av-licence-line"><span class="av-label">Licences</span> {escape(", ".join(sorted(labels)))}</p>'
               if labels else '<p class="av-missing-data">No licence data</p>')
    search = " ".join([pid, title, *annotations, tier_name]).lower()
    return (f'<article class="av-card" id="{slug}" data-av-card data-kind="{_section(meta)}" data-search="{escape(search)}">'
            f'{media}<div class="av-body"><header class="av-head"><h3 class="av-title">{escape(title)}</h3>'
            f'<span class="av-version" title="Exact version">v{escape(meta["version"])}</span></header>'
            f'<code class="av-id">{escape(pid)}</code>{subtitle}<div class="av-badges">{"".join(badges)}</div>'
            f'{_snippet(package, tier, published)}{summary}{parity}'
            f'<details class="av-details"><summary>Licences per file and part{" · collection checks" if collection else ""}</summary>'
            f'{_licences(package, parts)}{collection}</details>'
            f'</div></article>')


def main():
    staged_roots, published_roots, store = _config()
    packages = _published(published_roots)
    for package in previews.discover(staged_roots) if staged_roots else []:
        packages.setdefault(_key(package.ref), (package, None))
    # content_hash resolves staged parts through the local resolver.
    os.environ["UNIENV_SIM_ASSETS_LOCAL"] = os.pathsep.join(staged_roots)
    matrix = json.loads(MATRIX.read_text(encoding="utf-8"))
    filters = "".join(f'<button type="button" aria-pressed="false" data-av-filter="{key}">{title}</button>'
                      for key, title, _ in SECTIONS)
    toolbar = ('<div class="av-toolbar" data-av-toolbar><div class="av-filters" role="group" aria-label="Filter by kind">'
               f'<button type="button" aria-pressed="true" data-av-filter="all">All</button>{filters}</div>'
               '<input type="search" class="av-search" placeholder="Filter by id or name" aria-label="Filter assets"'
               ' data-av-search></div>')
    legend = "".join(f'<span class="av-chip av-chip--{css}"><span class="av-dot"></span>{text}</span>' for css, text in (
        ("ok", "passed"), ("qualified", "passed with approximation or documented gaps"),
        ("refused", "refused with evidence"), ("bad", "unexplained"), ("none", "not run")))
    lines = ["---", "hide:", "  - navigation", "  - toc", "---", "", "# Asset Library", "", INTRO, "", toolbar, "",
             f'<div class="av-legend" aria-label="Parity legend">{legend}</div>', ""]
    listed = sorted(packages.values(), key=lambda entry: entry[0].metadata["id"])
    if not listed:
        lines += ['!!! note "No packages yet"', "", f"    {EMPTY}", ""]
    for key, title, blurb in SECTIONS:
        group = [entry for entry in listed if _section(entry[0].metadata) == key]
        if not group:
            continue
        lines += [f"## {title} {{ data-av-section=\"{key}\" }}", "", blurb, "",
                  f'<div class="av-grid{" av-grid--wide" if key == "assembled" else ""}" data-av-section="{key}">',
                  *(_card(package, sidecar, packages, store, matrix) for package, sidecar in group), "</div>", ""]
    lines += [FOOTER, ""]
    with mkdocs_gen_files.open(OUT.as_posix(), "w") as out:
        out.write("\n".join(lines))


main()
