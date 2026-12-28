"""Build the site navigation and the API reference pages (mkdocs-gen-files).

Hand-written pages are placed and titled by NAV. API pages are generated for every public module of the packages in PACKAGES.
"""

from pathlib import Path
import re
import sys

import mkdocs_gen_files

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
try:
    from _repo import native_option_snapshots
finally:
    sys.path.pop(0)


#: (source root, package) pairs; modules are rendered from their docstrings by mkdocstrings.
PACKAGES = (
    (Path("packages/unienv-sim/src"), "unienv_sim"),
    (Path("packages/unienv-sim-mujoco/src"), "unienv_sim_mujoco"),
)
DOCS_DIR = Path("docs")
INDEX_PATH = Path("api", "index.md")
SUMMARY_PATH = Path("SUMMARY.md")
BACKEND_NAMES = {
    "blender": "Blender", "genesis": "Genesis", "isaaclab-newton": "Isaac Lab (Newton)", "mjwarp": "MuJoCo Warp",
    "mjx": "MJX", "mujoco": "MuJoCo", "ovphysx": "Isaac Lab (OvPhysX)",
}
REPO_BLOB = "https://github.com/UniEnvOrg/unienv-sim/blob/main/"
#: Generated native option tables, and upstream reproductions titled by their own headings.
NATIVE_OPTIONS = [(BACKEND_NAMES.get(name, name), f"backends/native-options/{name}.md", [])
                  for name in (path.stem.removeprefix("native_options_") for path in native_option_snapshots())]
REPROS = [(page.read_text(encoding="utf-8").split("\n", 1)[0].removeprefix("# "),
           page.relative_to(DOCS_DIR).as_posix(), [])
          for page in sorted((DOCS_DIR / "backends/upstream/repros").glob("*.md"))]
#: Site navigation. Each entry is (title, page or None, children); a page with children is that
#: section's landing page. A group without a page must not start with an index.md: the section-index
#: plugin would turn that page into the group's own link. URLs follow the file paths, so moving an entry never breaks a link.
#: Pages missing here are added after their folder's last listed page.
NAV = [
    ("Home", "index.md", []),
    ("Getting started", "getting-started.md", [
        ("Installation", "installation.md", []),
    ]),
    ("Concepts", "concepts/index.md", [
        ("Scenes", None, [
            ("Scene description", "concepts/scene-description.md", []),
            ("Scene composition", "concepts/scene-composition.md", []),
            ("The asset model", "concepts/assets.md", []),
            ("Procedural objects", "concepts/procedural-objects.md", []),
            ("Lighting and alternatives", "concepts/lighting-and-alternatives.md", []),
        ]),
        ("Simulation", None, [
            ("Worlds and renderers", "concepts/worlds-and-renderers.md", []),
            ("State", "concepts/state.md", []),
            ("Batching", "concepts/batching.md", []),
            ("Feature parity", "concepts/feature-parity.md", []),
        ]),
        ("Nodes and control", None, [
            ("Nodes and components", "concepts/nodes-and-components.md", []),
            ("Sensor nodes", "concepts/sensors.md", []),
            ("Controllers", "concepts/controllers.md", []),
            ("Native elements", "concepts/native-elements.md", []),
        ]),
        ("Tools and extension", None, [
            ("Visualization", "concepts/visualization.md", []),
            ("Plugins", "concepts/plugins.md", []),
            ("Conformance", "concepts/conformance.md", []),
        ]),
    ]),
    ("Guides", "guides/index.md", [
        ("Control and planning", None, [
            ("End-effector control", "guides/eef-control.md", []),
            ("Collision-aware motion planning", "guides/motion-planning.md", []),
            ("Workstation keep-outs", "guides/keep-outs.md", []),
        ]),
        ("Recording and viewing", None, [
            ("Debug drawing and the viewer", "guides/debug-drawing-and-viewer.md", []),
            ("Recording and replay", "guides/recording.md", []),
            ("Edit a recording in Blender", "guides/blender-recording-export.md", []),
        ]),
        ("Performance and deployment", None, [
            ("Improving performance", "guides/performance.md", []),
            ("Native simulator options", "guides/native-options.md", []),
            ("Remote hosting", "guides/remote-hosting.md", []),
        ]),
    ]),
    ("Backends", "backends/index.md", [
        ("Support matrix", "backends/support-matrix.md", []),
        ("Simulators", None, [
            ("MuJoCo", "backends/mujoco.md", []),
            ("MuJoCo Warp", "backends/mujoco-warp.md", []),
            ("MJX", "backends/mjx.md", []),
            ("Genesis", "backends/genesis.md", [
                ("Startup and performance", "backends/genesis/performance.md", []),
            ]),
            ("Isaac Lab", "backends/isaac-lab.md", [
                ("Newton physics", "backends/isaac-lab/newton.md", []),
                ("OvPhysX physics", "backends/isaac-lab/ovphysx.md", []),
                ("Rendering", "backends/isaac-lab/rendering.md", []),
                ("Deformables", "backends/isaac-lab/deformables.md", []),
            ]),
        ]),
        ("Render only", None, [
            ("Blender", "backends/blender.md", []),
        ]),
        ("Testing", None, [
            ("Reference backend", "backends/reference.md", []),
        ]),
    ]),
    ("Assets", "asset-library/index.md", [
        ("Robots", "asset-library/robots/index.md", []),
        ("Objects", "asset-library/objects/index.md", []),
        ("Fixtures and props", "asset-library/fixtures/index.md", []),
        ("Scenes", "asset-library/scenes/index.md", []),
        ("HDRI", "asset-library/hdri/index.md", []),
        ("Textures", "asset-library/textures/index.md", []),
        ("Test assets", "asset-library/tests/index.md", []),
        ("Use assets", None, [
            ("Hosted packages and cache", "guides/hosted-assets.md", []),
            ("Importing assets", "guides/importing-assets.md", []),
            ("Asset overrides", "guides/asset-overrides.md", []),
            ("Exporting assets and scenes", "guides/exporting.md", []),
        ]),
        ("Robot notes", "robots/index.md", [
            ("UR5e", "robots/universal_robots_ur5e.md", []),
            ("KUKA LBR iiwa 14 R820", "robots/kuka_iiwa_14.md", []),
            ("UFACTORY xArm7", "robots/ufactory_xarm7.md", []),
            ("Kinova Gen3 7-DoF", "robots/kinova_gen3_7dof.md", []),
            ("Unitree R1-A7-D", "robots/unitree_r1_a7_d.md", []),
            ("Tianji Marvin CCS 696", "robots/marvin_ccs_696.md", []),
        ]),
    ]),
    ("Reference", "api/index.md", [   # the API modules follow these entries
        ("Changelog", "changelog.md", []),
        ("Native options", None, NATIVE_OPTIONS),
    ]),
    ("Contributing", "contributing/index.md", [
        ("Backends", None, [
            ("Writing a backend plugin", "guides/writing-a-backend.md", []),
            ("Running the conformance kit", "guides/running-conformance.md", []),
            ("Checking upstream releases", "contributing/upstream-releases.md", []),
            ("Upstream reproductions", None, REPROS),
        ]),
        ("Assets", None, [
            ("Asset package naming", "contributing/asset-naming.md", []),
            ("Running the asset corpus", "guides/asset-corpus.md", []),
            ("Publishing asset cards", "contributing/asset-catalogue.md", []),
        ]),
        ("Docs", None, [
            ("Contributing to the docs", "contributing/docs.md", []),
            ("Docs versions", "contributing/docs-versions.md", []),
        ]),
        ("Design notes", "design/index.md", [
            ("Adapter API", "design/adapter-api.md", []),
            ("Cache ownership", "design/caches.md", []),
            ("Core performance", "design/core-performance.md", []),
            ("Control validation", "design/control-validation.md", []),
            ("Reference policy benchmarks", "design/reference-policy-benchmarks.md", []),
            ("Genesis deformable measurements", "design/genesis-deformables.md", []),
        ]),
    ]),
]


def nav_pages(entries):
    for _, page, children in entries:
        if page:
            yield page
        yield from nav_pages(children)


def add_unlisted(entries, pages):
    """Put each page missing from NAV after the last listed page of the same folder."""
    for rel in sorted(pages - set(nav_pages(entries))):
        folder = str(Path(rel).parent)
        title = Path(rel).stem.replace("-", " ").replace("_", " ").capitalize()

        def last(level):
            found = None
            for i, (_, page, children) in enumerate(level):
                if page and page not in ("index.md", "api/index.md") and str(Path(page).parent) == folder:
                    found = (level, i + 1) if not page.endswith("/index.md") else (children, len(children))
                found = last(children) or found
            return found
        level, at = last(entries) or (entries[-1][2], len(entries[-1][2]))
        level.insert(at, (title, rel, []))


def nav_lines(entries, depth=0):
    # 4 spaces: Python-Markdown nests a list item only at 4+ spaces of indent.
    for title, page, children in entries:
        yield f"{'    ' * depth}* {f'[{title}]({page})' if page else title}\n"
        yield from nav_lines(children, depth + 1)


#: Shown at the top of the API reference.
PACKAGE_MAP = """## Package map

| Area | What it covers | Module |
| --- | --- | --- |
| Scene | `SceneSpec`, entity specs, distributions, slots, the scene sampler | [`unienv_sim.scene`](unienv_sim/scene/index.md) |
| Assets | Asset IR, importers, exporters, overrides, diagnostics, the asset corpus | [`unienv_sim.assets`](unienv_sim/assets/index.md) |
| State | Field names, levels, state spaces, the compatibility rule, forward kinematics | [`unienv_sim.state`](unienv_sim/state/index.md) |
| Worlds | `SimWorld`, `Renderer`, capabilities, `make_world`, `make_env`, the render pipeline | [`unienv_sim.world`](unienv_sim/world/index.md) |
| Nodes | Joint state, link poses, joint targets, cameras, tasks | [`unienv_sim.nodes`](unienv_sim/nodes/index.md) |
| Control | The standard end-effector controller and IK solvers | [`unienv_sim.controllers`](unienv_sim/controllers/index.md) |
| Components | Versioned contracts for backend-only features (contacts, body properties, ...) | [`unienv_sim.components`](unienv_sim/components/index.md) |
| Visualization | Debug drawing, the depth-aware overlay, the browser viewer, remote frames | [`unienv_sim.viz`](unienv_sim/viz/index.md) |
| Plugins | `BackendSpec`, discovery and resolution | [`unienv_sim.plugins`](unienv_sim/plugins/index.md) |
| Conformance | The pytest conformance kit and its JSON report | [`unienv_sim.conformance`](unienv_sim/conformance/index.md) |

"""

def should_skip(path: Path) -> bool:
    name = path.name
    if name == "__main__.py":
        return True
    if any(part.startswith("_") and part != "__init__.py" for part in path.parts):
        return True
    return False


api_navs = {package: mkdocs_gen_files.Nav() for _, package in PACKAGES}

for root, package in PACKAGES:
    for source_path in sorted((root / package).rglob("*.py")):
        rel_source = source_path.relative_to(root)
        if should_skip(rel_source):
            continue
        module_parts = list(rel_source.with_suffix("").parts)
        if module_parts[-1] == "__init__":
            module_parts = module_parts[:-1]
            doc_path = Path("api", *module_parts, "index.md")
        elif module_parts[-1] == "index":
            # A module named `index` (unienv_sim.world.index) must not take its package's index.md.
            doc_path = Path("api", *module_parts[:-1], "index-module.md")
        else:
            doc_path = Path("api", *module_parts).with_suffix(".md")
        identifier = ".".join(module_parts)
        api_navs[package][tuple(module_parts)] = doc_path.relative_to("api").as_posix()
        with mkdocs_gen_files.open(doc_path, "w") as fd:
            fd.write(f"# `{identifier}`\n\n::: {identifier}\n")


with mkdocs_gen_files.open(INDEX_PATH, "w") as index_file:
    index_file.write("# API reference\n\n")
    index_file.write("These pages are generated from the public modules of `unienv_sim` and "
                     "`unienv_sim_mujoco` and rendered from their docstrings with `mkdocstrings`. "
                     "Modules whose name starts with an underscore are private and left out.\n\n")
    index_file.write("Use the [concepts](../concepts/index.md) and [guides](../guides/index.md) for how the "
                     "pieces fit together, then come here for class- and function-level details.\n\n")
    index_file.write(PACKAGE_MAP)
    for _, package in PACKAGES:
        index_file.write(f"## `{package}`\n\n")
        index_file.writelines(api_navs[package].build_literate_nav())
        index_file.write("\n")


add_unlisted(NAV, {p.relative_to(DOCS_DIR).as_posix() for p in DOCS_DIR.rglob("*.md")})
with mkdocs_gen_files.open(SUMMARY_PATH, "w") as summary_file:
    for title, page, children in NAV:
        summary_file.writelines(nav_lines([(title, page, children)]))
        if page == INDEX_PATH.as_posix():
            for _, package in PACKAGES:
                for module in api_navs[package].build_literate_nav():
                    summary_file.write("    " + module.replace("](", "](api/", 1))

# The changelog's links are relative to the repository root so that they work on GitHub.
changelog = Path("CHANGELOG.md").read_text().replace("](docs/", "](")
changelog = re.sub(r"\]\((?=(?:scripts|packages|examples|library)/)", f"]({REPO_BLOB}", changelog)
with mkdocs_gen_files.open("changelog.md", "w") as f:
    f.write(changelog)
