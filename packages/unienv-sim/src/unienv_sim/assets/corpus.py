"""Corpus validation: run published assets through the asset pipeline at scale and report what breaks.

The regression gate for importers and exporters. A corpus is a list of sources (local folders or
downloadable collections: MuJoCo Menagerie, robot_descriptions, Google Scanned Objects, YCB, ...)
resolved to 1000-2000 asset files. For each asset the runner does, in order, stopping at the first
failing stage:

1. ``import``    file -> IR, collecting diagnostics;
2. ``validate``  IR invariants (tree connected, unique names, positive mass / valid inertia, limits
                 ordered, referenced meshes and textures exist);
3. ``export``    IR -> every registered exporter target (per role);
4. ``reimport``  each export -> IR again, compared with the first IR (names, tree, joint types and
                 limits, inertia, forward kinematics at random configurations);
5. ``load``      optionally, each export loaded into each installed backend (asset parity checks).

The report groups results by stage and diagnostic code, so a change to an importer can be judged by
"failures before vs after" on the same corpus.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, Mapping, Optional, Sequence, Tuple

from .convert import Diagnostic

Stage = Literal["import", "validate", "export", "reimport", "load"]


@dataclass(frozen=True)
class CorpusSource:
    """A collection of assets: a local directory, or a known collection fetched into the cache."""
    name: str
    #: "local:<dir>", "git:<url>[@<rev>]", "robot_descriptions", "hf:<repo>" ...
    location: str
    #: Glob patterns of asset files within it (e.g. ("**/*.urdf", "**/scene.xml")).
    patterns: Tuple[str, ...] = ()
    license_note: str = ""


@dataclass(frozen=True)
class AssetOutcome:
    source: str
    path: str
    #: The last stage passed; ``None`` if import failed.
    passed: Optional[Stage]
    failed: Optional[Stage]
    diagnostics: Tuple[Diagnostic, ...] = ()
    seconds: float = 0.0


@dataclass(frozen=True)
class CorpusReport:
    outcomes: Tuple[AssetOutcome, ...]

    def summary(self) -> Mapping[str, Mapping[str, int]]:
        """stage -> diagnostic code -> count."""
        raise NotImplementedError

    def compare(self, previous: "CorpusReport") -> Mapping[str, Tuple[str, ...]]:
        """Assets that newly fail / newly pass relative to ``previous``."""
        raise NotImplementedError

    def to_json(self, path: Path) -> None:
        raise NotImplementedError


def run_corpus(sources: Sequence[CorpusSource], *, stages: Sequence[Stage] = ("import", "validate", "export", "reimport"),
               backends: Sequence[str] = (), workers: int = 8, cache_dir: Optional[Path] = None) -> CorpusReport:
    """Run every asset of ``sources`` through ``stages`` (in parallel processes, each asset isolated so a
    crash in one can't stop the run) and return the report."""
    raise NotImplementedError
