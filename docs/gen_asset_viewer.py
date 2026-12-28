"""Build versioned static shells for the live Asset Library (no network at build time)."""
import json
from html import escape
from pathlib import Path

import mkdocs_gen_files
from unienv_sim import __version__

HERE = Path(__file__).resolve().parent
MATRIX = HERE / "backends" / "data" / "collection-matrix.json"
REPROS = HERE / "backends" / "upstream" / "repros"
SECTIONS = {
    "robots": "Robots", "objects": "Objects",
    "fixtures": "Fixtures and props", "scenes": "Scenes", "hdri": "HDRI", "textures": "Textures",
    "tests": "Test assets",
}
LEGEND = (("ok", "passed"), ("qualified", "passed with approximation or documented gaps"),
          ("ok", "passed with inspection notes"), ("refused", "refused with evidence"),
          ("bad", "unexplained"), ("none", "not run or not verified"))


def _shell(section=""):
    root = "./" if not section else "../"
    data = f'data-av-catalogue data-section="{section}" data-library="{root}" data-loader="{escape(__version__)}" data-spec="1"'
    return (f'<div {data}>'
            '<p data-av-status role="status">Loading the live asset catalogue from Hugging Face…</p>'
            '<noscript><p>The live asset catalogue requires JavaScript and access to Hugging Face.</p></noscript>'
            '<div data-av-content></div></div>')


def main():
    legend = "".join(f'<span class="av-chip av-chip--{css}"><span class="av-dot"></span>{text}</span>'
                     for css, text in LEGEND)
    with mkdocs_gen_files.open("asset-library/index.md", "w") as out:
        out.write("---\nhide:\n  - toc\n---\n\n# Asset library\n\nBrowse the latest published assets, with exact render "
                  "and package versions. Each card has code that loads the pinned package; see "
                  "[Hosted packages and cache](../guides/hosted-assets.md) for how loading works. "
                  "Restricted packages require Hugging Face access. "
                  "Previews appear only where they can be shared publicly.\n\n" + _shell() + "\n")
    for section, title in SECTIONS.items():
        with mkdocs_gen_files.open(f"asset-library/{section}/index.md", "w") as out:
            out.write(f"---\nhide:\n  - toc\n---\n\n# {title}\n\n"
                      "<details class=\"av-details av-help\"><summary>How to read the parity results in Details</summary>"
                      f'<div class="av-legend" aria-label="Parity legend">{legend}</div>'
                      "<p>Inspection coverage describes what a backend could not inspect. A passed row with inspection "
                      "notes passed the measured checks; the listed gaps were not checked.</p></details>\n\n"
                      + _shell(section) + "\n")
    repros = {}
    for page in sorted(REPROS.glob("*.md")):
        for candidate in REPROS.iterdir():
            if candidate.is_file() and candidate.suffix != ".md" and f"]({candidate.name})" in page.read_text():
                repros.setdefault(candidate.name, []).append(page.stem)
    matrix = json.loads(MATRIX.read_bytes())
    targets = {"E1", "E2", "E3_allegro", "E3_dex3", "E3_aloha_gripper", "E3_leap_v1"}
    fields = {"status", "variant", "rung", "cause", "tracking", "references", "give_up", "inspection_notes", "coverage_gaps"}
    matrix = {key: {backend: {f: value for f, value in row.items() if f in fields}
                    for backend, row in rows.items()} for key, rows in matrix.items() if key in targets}
    with mkdocs_gen_files.open("asset-library/viewer-context.json", "w") as out:
        json.dump({"matrix": matrix,
                   "repros": {name: pages[0] for name, pages in repros.items() if len(pages) == 1}}, out,
                  separators=(",", ":"))


main()
