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

import argparse
from dataclasses import asdict, dataclass
import hashlib
import json
from multiprocessing import get_context
from multiprocessing.connection import wait
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic
from typing import Literal, Mapping, Optional, Sequence, Tuple
from xml.etree import ElementTree as ET

from ._corpus_exports import run_export, run_reimport
from .convert import AssetError, Diagnostic, get_importer
from .validate import validate_ir

Stage = Literal["import", "validate", "export", "reimport", "load"]


@dataclass(frozen=True)
class CorpusSource:
    """A local directory/file or a Git collection fetched into the corpus cache."""
    name: str
    #: A path, "local:<path>", or "git:<url>[@<branch-or-tag>]".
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
    #: Stage of each diagnostic, in order. Older reports may omit this field.
    diagnostic_stages: Tuple[Stage, ...] = ()


@dataclass(frozen=True)
class CorpusReport:
    outcomes: Tuple[AssetOutcome, ...]

    def summary(self) -> Mapping[str, Mapping[str, int]]:
        """Stage -> passed / failed assets and counts by diagnostic code."""
        counts: dict[str, dict[str, int]] = {}

        def count(stage, key):
            row = counts.setdefault(stage, {"passed": 0, "failed": 0})
            row[key] = row.get(key, 0) + 1

        for outcome in self.outcomes:
            if outcome.passed:
                for stage in _STAGE_ORDER[:_STAGE_ORDER.index(outcome.passed) + 1]:
                    count(stage, "passed")
            if outcome.failed:
                count(outcome.failed, "failed")
            for i, diagnostic in enumerate(outcome.diagnostics):
                stage = (outcome.diagnostic_stages[i] if i < len(outcome.diagnostic_stages)
                         else outcome.failed or outcome.passed or "import")
                count(stage, diagnostic.code)
        return counts

    def compare(self, previous: "CorpusReport") -> Mapping[str, Tuple[str, ...]]:
        """Compare overall outcomes on common assets; list changed failure stages separately."""
        now = {(o.source, o.path): o.failed for o in self.outcomes}
        then = {(o.source, o.path): o.failed for o in previous.outcomes}

        def keys(items):
            return tuple(f"{source}:{path}" for source, path in sorted(items))

        common = now.keys() & then.keys()
        return {
            "newly_fail": keys(k for k in common if now[k] is not None and then[k] is None),
            "newly_pass": keys(k for k in common if now[k] is None and then[k] is not None),
            "changed_stage": keys(k for k in common if now[k] and then[k] and now[k] != then[k]),
            "added": keys(now.keys() - then.keys()),
            "removed": keys(then.keys() - now.keys()),
        }

    def to_json(self, path: Path) -> None:
        data = {"version": 1, "summary": self.summary(), "outcomes": [asdict(o) for o in self.outcomes]}
        Path(path).write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    @classmethod
    def from_json(cls, path: Path) -> "CorpusReport":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if data.get("version") != 1:
            raise ValueError("unsupported corpus report version")
        return cls(tuple(AssetOutcome(**{**o, "diagnostics": tuple(Diagnostic(**d) for d in o["diagnostics"]),
                                        "diagnostic_stages": tuple(o.get("diagnostic_stages", ()))})
                         for o in data["outcomes"]))


def _import(path, ir):
    result = get_importer(path.suffix).load(path)
    return result.ir, result.diagnostics


def _validate(path, ir):
    return ir, validate_ir(ir, source=path)


_STAGE_ORDER = ("import", "validate", "export", "reimport", "load")
_STAGE_RUNNERS = {"import": _import, "validate": _validate, "export": run_export, "reimport": run_reimport}


def _worker(path, stages, channel, scratch=None):
    with channel:
        ir, results = None, {}
        for stage in stages:
            try:
                runner = _STAGE_RUNNERS[stage]
                if stage == "export":
                    results, diagnostics = runner(path, ir, Path(scratch))
                elif stage == "reimport":
                    diagnostics = runner(path, ir, results)
                else:
                    ir, diagnostics = runner(path, ir)
                ok = not any(d.severity == "error" for d in diagnostics)
            except AssetError as exc:
                ok = False
                diagnostics = exc.diagnostics or (Diagnostic("error", "CORPUS_ASSET_ERROR", str(exc),
                                                             hint="See the importer error for this asset."),)
            except Exception as exc:
                ok = False
                diagnostics = (Diagnostic("error", "CORPUS_STAGE_EXCEPTION", f"{type(exc).__name__}: {exc}",
                                          hint="Report this asset and exception to the stage maintainer."),)
            diagnostics = tuple(d if d.file else Diagnostic(d.severity, d.code, d.message, str(path),
                                                             d.line, d.element, d.hint) for d in diagnostics)
            channel.send((stage, ok, diagnostics))
            if not ok:
                break


def _directory(source, cache):
    if source.location.startswith("git:"):
        url = source.location[4:]
        # Preserve the optional user@ in SSH URLs; an @ after the repository denotes a ref.
        ref = None
        if "@" in url.rsplit("/", 1)[-1]:
            url, ref = url.rsplit("@", 1)
        key = hashlib.sha256(source.location.encode()).hexdigest()[:16]
        cache.mkdir(parents=True, exist_ok=True)
        root = cache / f"git-{key}"
        if not root.exists():
            args = ["git", "clone", "--depth", "1"]
            if ref:
                args.extend(("--branch", ref))
            subprocess.run([*args, "--", url, str(root)], check=True)
    else:
        root = Path(source.location.removeprefix("local:")).expanduser()
    return root.absolute()


def _select_xml(path):
    # XML files in mesh directories include COLLADA metadata and MJCF include
    # fragments. Only standalone models belong in default source discovery.
    try:
        with path.open("rb") as file:
            _, root = next(ET.iterparse(file, events=("start",)))
            return root.tag == "mujoco"
    except (StopIteration, ET.ParseError, OSError):
        return True  # report malformed model candidates instead of hiding them


def _assets(sources, cache):
    names = set()
    for source in sources:
        if not source.name or source.name in names:
            raise ValueError(f"corpus source names must be unique and nonempty: {source.name!r}")
        names.add(source.name)
        root = _directory(source, cache)
        if root.is_file():
            yield source.name, root.name, root
        elif root.is_dir():
            patterns = source.patterns or ("**/*.urdf", "**/*.xml", "**/*.mjcf")
            for path in sorted({p for pattern in patterns for p in root.glob(pattern) if p.is_file()}):
                if ".git" in path.relative_to(root).parts:
                    continue
                if path.suffix.lower() == ".xml" and not _select_xml(path):
                    continue
                yield source.name, path.relative_to(root).as_posix(), path
        else:
            raise FileNotFoundError(f"{source.name}: {root}")


class _Running:
    def __init__(self, job, process, channel, started, scratch=None):
        self.job, self.process, self.channel, self.started = job, process, channel, started
        self.scratch = scratch
        self.diagnostics = []
        self.diagnostic_stages = []
        self.passed = None
        self.failed = None
        self.finished = 0

    def record(self, stage, ok, diagnostics):
        self.diagnostics.extend(diagnostics)
        self.diagnostic_stages.extend([stage] * len(diagnostics))
        if ok:
            self.passed = stage
        else:
            self.failed = stage
        self.finished += 1

    def outcome(self):
        source, relative, _ = self.job
        return AssetOutcome(source, relative, self.passed, self.failed, tuple(self.diagnostics),
                            monotonic() - self.started, tuple(self.diagnostic_stages))


def run_corpus(sources: Sequence[CorpusSource], *, stages: Sequence[Stage] = ("import", "validate"),
               backends: Sequence[str] = (), workers: int = 8, cache_dir: Optional[Path] = None,
               timeout: float = 120.0) -> CorpusReport:
    """Evaluate each file in a fresh process with a wall-clock timeout (seconds).

    Use the usual multiprocessing ``if __name__ == '__main__'`` guard in scripts.
    ``backends`` and the native ``load`` stage are reserved for later work.
    """
    stages = tuple(stages)
    ordered = tuple(s for s in _STAGE_ORDER if s in stages)
    if not stages or stages != ordered or ordered != _STAGE_ORDER[:len(ordered)]:
        raise ValueError("stages must be a nonempty prefix of the pipeline in canonical order")
    if backends or any(stage not in _STAGE_RUNNERS for stage in stages):
        raise ValueError("native backend load stages are not implemented")
    if workers < 1 or not (0 < timeout < float("inf")):
        raise ValueError("workers and timeout must be positive, and timeout finite")
    cache = Path(cache_dir) if cache_dir is not None else Path.home() / ".cache/unienv_sim/corpus"
    jobs = iter(_assets(sources, cache))
    context = get_context("spawn")
    pending = {}
    outcomes = []
    exhausted = False
    try:
        while pending or not exhausted:
            while len(pending) < workers and not exhausted:
                job = next(jobs, None)
                if job is None:
                    exhausted = True
                    break
                if "export" in stages:
                    cache.mkdir(parents=True, exist_ok=True)
                    scratch = TemporaryDirectory(prefix="export-", dir=cache)
                else:
                    scratch = None
                reader, writer = context.Pipe(duplex=False)
                process = context.Process(target=_worker, args=(job[2], stages, writer, scratch.name if scratch else None))
                started = monotonic()
                try:
                    process.start()
                except BaseException:
                    reader.close()
                    process.close()
                    if scratch:
                        scratch.cleanup()
                    raise
                finally:
                    writer.close()
                pending[reader] = _Running(job, process, reader, started, scratch)
            if not pending:
                continue
            delay = min(max(0., timeout - (monotonic() - r.started)) for r in pending.values())
            ready = set(wait(pending, timeout=min(delay, 0.1)))
            for channel, running in tuple(pending.items()):
                closed = False
                if channel in ready:
                    try:
                        while running.finished < len(stages) and not running.failed and channel.poll():
                            running.record(*channel.recv())
                    except (EOFError, OSError):
                        closed = True
                complete = running.failed or running.finished == len(stages)
                expired = monotonic() - running.started >= timeout
                if not (complete or expired or closed):
                    continue
                process = running.process
                if not complete:
                    if closed:
                        process.join(0.05)
                    else:
                        process.kill()
                    code = "CORPUS_WORKER_CRASH" if closed else "CORPUS_TIMEOUT"
                    message = (f"worker exited without a stage result (exit code {process.exitcode})" if closed
                               else f"asset did not complete within {timeout:g} seconds")
                    running.record(stages[running.finished], False, (Diagnostic(
                        "error", code, message, str(running.job[2]),
                        hint="Run this asset in isolation and inspect the stage, its inputs and native dependencies.",
                    ),))
                process.join(0.05)
                if process.is_alive():
                    process.kill()
                    process.join()
                process.close()
                channel.close()
                if running.scratch:
                    running.scratch.cleanup()
                del pending[channel]
                outcomes.append(running.outcome())
    finally:
        for running in pending.values():
            if running.process.is_alive():
                running.process.kill()
            running.process.join()
            running.process.close()
            running.channel.close()
            if running.scratch:
                running.scratch.cleanup()
    return CorpusReport(tuple(sorted(outcomes, key=lambda o: (o.source, o.path))))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    parser.add_argument("--source", required=True, action="append", metavar="[NAME=]LOCATION",
                        help="repeatable local path or git:<url>[@<branch-or-tag>]")
    parser.add_argument("--pattern", action="append", default=[], metavar="NAME=GLOB",
                        help="select files under a named source (repeatable)")
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--compare", type=Path)
    parser.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1))
    parser.add_argument("--timeout", type=float, default=120.)
    parser.add_argument("--cache-dir", type=Path)
    parser.add_argument("--through", choices=_STAGE_ORDER[:-1], default="validate",
                        help="last corpus stage (default: validate)")
    args = parser.parse_args(argv)
    patterns: dict[str, list[str]] = {}
    for arg in args.pattern:
        name, sep, pattern = arg.partition("=")
        if not (sep and name and pattern):
            parser.error("--pattern needs NAME=GLOB")
        patterns.setdefault(name, []).append(pattern)
    sources = []
    for arg in args.source:
        name, sep, location = arg.partition("=")
        if not sep:
            location = name
            name = Path(location.rstrip("/")).name
        sources.append(CorpusSource(name, location, tuple(patterns.pop(name, ()))))
    if patterns:
        parser.error(f"patterns for unknown sources: {', '.join(patterns)}")
    try:
        previous = CorpusReport.from_json(args.compare) if args.compare else None
        report = run_corpus(sources, workers=args.workers, timeout=args.timeout, cache_dir=args.cache_dir,
                            stages=_STAGE_ORDER[:_STAGE_ORDER.index(args.through)+1])
        report.to_json(args.out)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
    print(json.dumps(report.summary(), indent=2, sort_keys=True))
    if previous is not None:
        print(json.dumps(report.compare(previous), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
