"""Corpus validation: run published assets through the asset pipeline at scale and report what breaks.

The regression gate for importers and exporters. A corpus is a list of sources (local folders or
downloadable collections: MuJoCo Menagerie, robot_descriptions, Google Scanned Objects, YCB, ...)
resolved to 1000-2000 asset files. For each asset the runner does, in order, stopping at the first
failing stage:

1. ``import``    file -> IR, collecting diagnostics;
2. ``ir-json``   optional exact round trip through JSON primitives;
3. ``validate``  IR invariants (tree connected, unique names, positive mass / valid inertia, limits
                 ordered, referenced meshes and textures exist);
4. ``export``    IR -> every registered exporter target (per role);
5. ``reimport``  each export -> IR again, compared with the first IR (names, tree, joint types and
                 limits, inertia, forward kinematics at random configurations);
6. ``load``      optionally, each export loaded into each installed backend (asset parity checks).

The report groups results by stage and diagnostic code, so a change to an importer can be judged by
"failures before vs after" on the same corpus.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass, field, replace
from functools import partial
import hashlib
import json
from multiprocessing import get_all_start_methods, get_context, set_forkserver_preload
from multiprocessing.connection import wait
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic
from typing import Any, Callable, Literal, Mapping, Optional, Sequence, Tuple
from xml.etree import ElementTree as ET

from ._corpus_exports import run_export, run_reimport
from ._corpus_load import NATIVE_TARGETS, run_load
from .asset import _read
from .convert import AssetError, Diagnostic
from .validate import validate_ir

Stage = str  # Built-in names are ordered by _STAGE_ORDER; callers can insert their own.
StageRunner = Callable[[Path, Any], tuple[Any, Sequence[Diagnostic]]]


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
    passed_stages: Tuple[Stage, ...] = ()
    stage_seconds: Mapping[Stage, float] = field(default_factory=dict)
    failed_stages: Tuple[Stage, ...] = ()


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
                legacy_order = tuple(s for s in _STAGE_ORDER if s != "ir-json")
                inferred = legacy_order[:legacy_order.index(outcome.passed) + 1] if outcome.passed in legacy_order else ("import", "ir-json")
                for stage in outcome.passed_stages or inferred:
                    count(stage, "passed")
            for stage in outcome.failed_stages or ((outcome.failed,) if outcome.failed else ()):
                count(stage, "failed")
            for i, diagnostic in enumerate(outcome.diagnostics):
                stage = (outcome.diagnostic_stages[i] if i < len(outcome.diagnostic_stages)
                         else outcome.failed or outcome.passed or "import")
                count(stage, diagnostic.code)
        return counts

    def target_summary(self) -> dict[str, dict[str, dict[str, int]]]:
        """Stage -> target/role -> attempted statuses (crashes/timeouts are asset-level)."""
        out: dict[str, dict[str, dict[str, int]]] = {}
        for outcome in self.outcomes:
            for stage, d in zip(outcome.diagnostic_stages, outcome.diagnostics):
                if d.code != "CORPUS_TARGET_RESULT" or not d.element:
                    continue
                status = d.message.split()[0]
                row = out.setdefault(stage, {}).setdefault(d.element, {})
                row[status] = row.get(status, 0) + 1
        return out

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
        data = {"version": 1, "summary": self.summary(), "targets": self.target_summary(), "outcomes": [asdict(o) for o in self.outcomes]}
        Path(path).write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    @classmethod
    def from_json(cls, path: Path) -> "CorpusReport":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if data.get("version") != 1:
            raise ValueError("unsupported corpus report version")
        return cls(tuple(AssetOutcome(**{**o, "diagnostics": tuple(Diagnostic(**d) for d in o["diagnostics"]),
                                        "diagnostic_stages": tuple(o.get("diagnostic_stages", ())),
                                        "passed_stages": tuple(o.get("passed_stages", ())),
                                        "failed_stages": tuple(o.get("failed_stages", ()))})
                         for o in data["outcomes"]))


def _import(path, ir, *, repair=None):
    result = _read(path)
    if repair == "inertia":
        from .repair import repair_inertia

        patched, diagnostics = repair_inertia(result.ir)
        return patched, (*result.diagnostics, *diagnostics)
    return result.ir, result.diagnostics


def _ir_json(path, ir):
    from .ir import AssetIR

    try:
        document = ir.to_dict()
        round_trip = AssetIR.from_dict(json.loads(json.dumps(document, allow_nan=False)))
        if round_trip == ir and round_trip.to_dict() == document:
            return round_trip, ()
        message = "IR differs after JSON round trip"
    except (TypeError, ValueError, KeyError) as exc:
        message = f"cannot round-trip IR JSON: {exc}"
    return ir, (Diagnostic("error", "CORPUS_IR_JSON_MISMATCH", message, str(path),
                           hint="Check the asset JSON codec and the types of the IR fields."),)


def _validate(path, ir):
    return ir, validate_ir(ir, source=path)


_STAGE_ORDER = ("import", "ir-json", "validate", "export", "reimport", "load")
_STAGE_RUNNERS = {"import": _import, "ir-json": _ir_json, "validate": _validate,
                  "export": run_export, "reimport": run_reimport, "load": run_load}


def _worker(path, stages, runners, channel, continue_partial_exports):
    with channel:
        ir = None
        for stage in stages:
            started = monotonic()
            returned = False
            try:
                ir, diagnostics = runners[stage](path, ir)
                returned = True
                ok = not any(d.severity == "error" for d in diagnostics)
            except AssetError as exc:
                ok = False
                diagnostics = exc.diagnostics or (Diagnostic("error", "CORPUS_ASSET_ERROR", str(exc),
                                                             hint="See the importer error for this asset."),)
            except Exception as exc:
                ok = False
                diagnostics = (Diagnostic("error", "CORPUS_STAGE_EXCEPTION", f"{type(exc).__name__}: {exc}",
                                          hint="Report this asset and exception to the stage maintainer."),)
            diagnostics = tuple(replace(d, stage=stage, file=d.file or str(path)) for d in diagnostics)
            # Continuing after a partial result is useful. Continuing with the
            # *previous* stage's state after an exception would cause spurious failures.
            stop = not ok and not (continue_partial_exports and stage in ("export", "reimport") and returned)
            channel.send((stage, ok, diagnostics, monotonic() - started, stop))
            if stop:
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
            patterns = source.patterns or ("**/*.urdf", "**/*.xml", "**/*.mjcf", "**/*.usd", "**/*.usda", "**/*.usdc", "**/*.usdz", "**/*.glb", "**/*.gltf", "**/*.ir.json")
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
        self.passed_stages = []
        self.stage_seconds = {}
        self.failed = None
        self.failed_stages = []
        self.stopped = False
        self.finished = 0

    def record(self, stage, ok, diagnostics, seconds=None, stopped=False):
        self.stopped = stopped
        if seconds is not None:
            self.stage_seconds[stage] = seconds
        self.diagnostics.extend(diagnostics)
        self.diagnostic_stages.extend([stage] * len(diagnostics))
        if ok:
            self.passed = stage
            self.passed_stages.append(stage)
        else:
            self.failed = self.failed or stage
            self.failed_stages.append(stage)
        self.finished += 1

    def outcome(self):
        source, relative, _ = self.job
        return AssetOutcome(source, relative, self.passed, self.failed, tuple(self.diagnostics),
                            monotonic() - self.started, tuple(self.diagnostic_stages), tuple(self.passed_stages), self.stage_seconds, tuple(self.failed_stages))


def run_corpus(sources: Sequence[CorpusSource], *, stages: Sequence[Stage] = ("import", "validate"),
               backends: Sequence[str] = (), workers: int = 8, cache_dir: Optional[Path] = None,
               timeout: float = 120.0, stage_functions: Optional[Mapping[Stage, StageRunner]] = None,
               repair: Optional[Literal["inertia"]] = None, start_method: str = "spawn",
               combined_only: bool = False, strict_features: bool = False, continue_partial_exports: bool = False,
               journal: Optional[Path] = None) -> CorpusReport:
    """Evaluate each file in a fresh process with a wall-clock timeout (seconds).

    Use the usual multiprocessing ``if __name__ == '__main__'`` guard in scripts.
    ``stage_functions`` supplies picklable functions (or callable objects) for
    overriding built-ins or inserting named stages. A stage receives the source path
    and the previous stage's state (None for import), and returns the next state and its
    diagnostics. State stays in the worker. Built-ins must retain their relative order.
    Backend-specific configuration belongs on the supplied stage functions.
    """
    stages = tuple(stages)
    ordered = tuple(s for s in _STAGE_ORDER if s in stages)
    if (not stages or stages[0] != "import" or len(set(stages)) != len(stages)
        or tuple(s for s in stages if s in _STAGE_ORDER) != ordered):
        raise ValueError("stages must be unique, start with import and preserve built-in pipeline order")
    if repair not in (None, "inertia"):
        raise ValueError(f"unknown repair option {repair!r}")
    runners = {**_STAGE_RUNNERS, **(stage_functions or {})}
    if repair:
        if stage_functions and "import" in stage_functions:
            raise ValueError("custom import stages must apply their own repair settings")
        runners["import"] = partial(_import, repair=repair)
    missing = [s for s in stages if s not in runners]
    if missing:
        raise ValueError(f"no function supplied for corpus stages: {', '.join(missing)}")
    if backends:
        if "load" not in stages or runners["load"] is not run_load:
            raise ValueError("backends configures the built-in load stage only")
        if unknown := set(backends) - set(NATIVE_TARGETS.values()):
            raise ValueError(f"unknown corpus load backends: {sorted(unknown)}")
        runners["load"] = partial(run_load, backends=tuple(backends))
    runners = {stage: runners[stage] for stage in stages}
    if "export" not in stages and ((runners.get("reimport") is run_reimport) or "load" in stages):
        raise ValueError("the reimport and native load stages require an export stage")
    if workers < 1 or not (0 < timeout < float("inf")):
        raise ValueError("workers and timeout must be positive, and timeout finite")
    from ._cache_store import cache_home

    cache = Path(cache_dir) if cache_dir is not None else cache_home() / "corpus"
    use_scratch = runners.get("export") is run_export
    if strict_features and runners.get("reimport") is run_reimport:
        runners["reimport"] = partial(run_reimport, strict_features=True)
    if use_scratch:
        cache.mkdir(parents=True, exist_ok=True)
    jobs = iter(_assets(sources, cache))
    context = get_context(start_method)
    pending = {}
    outcomes = []
    exhausted = False
    events = Path(journal).open("w", buffering=1, encoding="utf-8") if journal is not None else None
    try:
        while pending or not exhausted:
            while len(pending) < workers and not exhausted:
                job = next(jobs, None)
                if job is None:
                    exhausted = True
                    break
                scratch = TemporaryDirectory(dir=cache, prefix="export-work-") if use_scratch else None
                local = {**runners, "export": partial(run_export, scratch=Path(scratch.name), combined_only=combined_only)} if scratch else runners
                reader, writer = context.Pipe(duplex=False)
                process = context.Process(target=_worker, args=(job[2], stages, local, writer, continue_partial_exports))
                started = monotonic()
                try:
                    process.start()
                except BaseException:
                    reader.close()
                    process.close()
                    if scratch is not None:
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
                        while running.finished < len(stages) and not running.stopped and channel.poll():
                            running.record(*channel.recv())
                    except (EOFError, OSError):
                        closed = True
                complete = running.stopped or running.finished == len(stages)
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
                        "error", code, message, str(running.job[2]), stage=stages[running.finished],
                        hint="Run this asset in isolation and inspect the stage, its inputs and native dependencies.",
                    ),))
                process.join(0.05)
                if process.is_alive():
                    process.kill()
                    process.join()
                process.close()
                channel.close()
                del pending[channel]
                if running.scratch is not None:
                    running.scratch.cleanup()
                outcome = running.outcome()
                outcomes.append(outcome)
                if events is not None:
                    events.write(json.dumps(asdict(outcome), separators=(",", ":")) + "\n")
    finally:
        if events is not None:
            events.close()
        for running in pending.values():
            if running.process.is_alive():
                running.process.kill()
            running.process.join()
            running.process.close()
            running.channel.close()
            if running.scratch is not None:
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
    parser.add_argument("--through", choices=_STAGE_ORDER, default="validate",
                        help="last corpus stage (default: validate)")
    parser.add_argument("--ir-json", action="store_true", help="check the lossless JSON round trip before validation")
    parser.add_argument("--repair", choices=("inertia",))
    parser.add_argument("--backend", action="append", choices=tuple(NATIVE_TARGETS.values()),
                        help="native loader to run with --through load (repeatable; default: all)")
    parser.add_argument("--combined-only", action="store_true", help="check all targets but only their combined role")
    parser.add_argument("--strict-features", action="store_true", help="also compare drive, joint slice, collision and PBR properties")
    parser.add_argument("--continue-partial-exports", action="store_true", help="reimport successful targets even when other target exports fail")
    parser.add_argument("--journal", type=Path, help="append each completed asset outcome to a new JSON Lines report")
    parser.add_argument("--start-method", choices=get_all_start_methods(), default="spawn")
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
        if args.start_method == "forkserver":
            # Preload only when the package lives in ordinary files. With wheel /
            # zip imports, inherited archive readers can race on the shared file
            # offset in different children (BadZipFile / zlib data errors).
            preload = ["unienv_sim.assets"] if Path(__file__).is_file() else []
            set_forkserver_preload(preload)
        stages = tuple(stage for stage in _STAGE_ORDER[:_STAGE_ORDER.index(args.through)+1]
                       if stage != "ir-json" or args.ir_json or args.through == "ir-json")
        report = run_corpus(sources, stages=stages, workers=args.workers, timeout=args.timeout,
                            cache_dir=args.cache_dir, repair=args.repair, start_method=args.start_method,
                            backends=args.backend or (), combined_only=args.combined_only,
                            strict_features=args.strict_features, continue_partial_exports=args.continue_partial_exports,
                            journal=args.journal)
        report.to_json(args.out)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
    print(json.dumps(report.summary(), indent=2, sort_keys=True))
    if previous is not None:
        print(json.dumps(report.compare(previous), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
