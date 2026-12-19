"""Adapter for the core asset parity CLI's JSON report, and the G7 policy."""
import os
import re
import signal
import subprocess
import sys
from collections import Counter
from time import monotonic, sleep

from dataclasses import dataclass, fields, replace
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory

from ..bump import _B7, _content, _dynamics_changes, _geometry_equal
from ..external import external_files
from ..store import read_json
from .checks import scrub

BACKENDS = tuple(_B7)
RELEASE_BACKENDS = ('mujoco', 'ovphysx')
PASS = {"passed", "passed_with_approximation"}
UNSUPPORTED_PHYSICS = "unsupported_physics"
DOCUMENTED_GAPS = "passed_with_documented_gaps"
INFRA = {"infrastructure", "worker_timeout", "resource_budget", "worker_interrupted", "environment"}


def not_verified():
    return {"status": "not_verified", "admissible": True, "evidence": {}, "variant": None,
            "rung": None, "cause": None, "tracking": None, "give_up": None}


def _command(tree, output, *, interpreter=sys.executable, backends=(), host_env=(), host_python=None,
             device=None, timeout=None, ovphysx_smoke=False):
    command = [interpreter, "-m", "unienv_sim", "assets", "parity", str(tree),
               "--out", str(output), "--workers", "1"]
    if backends:
        command.extend(("--backends", ",".join(backends)))
        for value in host_env:
            command.extend(("--host-env", value))
        if host_python is not None:
            backend, = backends
            command.extend(("--host-python", f"{backend}={host_python}"))
    if ovphysx_smoke and 'ovphysx' in backends:
        command.append('--ovphysx-smoke')
    if device is not None:
        command.extend(("--device", device))
    if timeout is not None:
        command.extend(("--timeout", str(timeout)))
    return command


def custom_options(row):
    # A partial stamp must not turn a diagnostic receipt into release evidence.
    return (any(key in row for key in ("options", "physics_options", "physics_options_sha256"))
            or "physics_options" in (row.get("evidence") or {}))


def _in_memory_recipe(row):
    oracle = (row.get("evidence") or {}).get("transient_oracle") or {}
    return any(source.get("recipe_source") == "in_memory" for source in oracle.get("canonical_sources", ()))


def require_defaults(payload):
    if custom_options(payload) or any(custom_options(row) for row in payload.get("reports", ())):
        raise ValueError("Release G7 refuses custom physics options; rerun parity without --physics-options")
    if any(_in_memory_recipe(row) for row in payload.get("reports", ())):
        raise ValueError("Release G7 refuses in-memory recipe pins; rerun parity on the staged package")


def _collect(output, returncode):
    # Nonzero is allowed: G7 assesses the individual rows.
    if not output.is_file():
        raise ValueError(f"Core parity emitted no report (exit {returncode})")
    payload = read_json(output)
    require_defaults(payload)  # Before supervised collection discards the envelope.
    return payload


def run(tree, output, *, backends=(), host_env=(), ovphysx_smoke=False):
    start = monotonic()
    result = subprocess.run(_command(tree, output, backends=backends, host_env=host_env, ovphysx_smoke=ovphysx_smoke), check=False)
    if backends:
        print(f'G7 process {", ".join(backends)}: {monotonic() - start:.3f}s including imports', flush=True)
    return _collect(output, result.returncode)


@dataclass(frozen=True)
class Cell:
    """One supervised stock runner, optionally with an owned native host.

    ``interpreter`` runs the canonical audit; ``host_python`` can use a
    separate runtime so canonical USD import never initializes the host ABI.
    """
    interpreter: str
    device: str
    env: tuple[tuple[str, str], ...] = ()
    timeout: float = 120.
    retry_timeout: float | None = None
    host_python: str | None = None


class SupervisedRunner:
    """Run stock parity serially, letting the caller enforce process resource caps.

    The verifier starts and owns the exact stock subprocess. ``before(backend)``
    may wait for resources; ``observe(backend, pid)`` may raise or return True
    to stop the owned child. Neither hook receives its command, environment,
    evidence path or return code. A stopped child never yields G7 evidence.
    Hooks are trusted in-process code: the launch snapshot prevents accidental
    changes to dispatch, not deliberate tampering with the verifier.
    """
    def __init__(self, cells, *, observe, before=None):
        from math import isfinite
        from types import MappingProxyType

        for name, cell in cells.items():
            if (name not in BACKENDS or not Path(cell.interpreter).is_absolute() or not cell.device
                    or (cell.host_python is not None and (not isinstance(cell.host_python, str)
                        or not Path(cell.host_python).is_absolute() or not Path(cell.host_python).is_file()
                        or not os.access(cell.host_python, os.X_OK)))
                    or not isinstance(cell.env, tuple) or any(not isinstance(item, tuple) or len(item) != 2
                       or not all(isinstance(v, str) for v in item) for item in cell.env)
                    or any(not isfinite(t) or t <= 0 for t in (cell.timeout, cell.retry_timeout) if t is not None)):
                raise ValueError(f"Invalid supervised parity cell for {name}")
        self.cells = MappingProxyType(dict(cells))
        self.observe = observe
        self.before = before
        self._context = None

    def _snapshot(self):
        from types import MappingProxyType

        runner = SupervisedRunner(self.cells, before=self.before, observe=self.observe)
        runner._context = (Path.cwd(), MappingProxyType(dict(os.environ)))
        return runner

    def run(self, tree, output, *, backends=(), host_env=(), ovphysx_smoke=False):
        if host_env:
            raise ValueError("Supervised parity cells already specify the runtime interpreters; do not pass --host-env")
        if self._context is None:
            return self._snapshot().run(tree, output, backends=backends, ovphysx_smoke=ovphysx_smoke)
        cwd, base_env = self._context
        tree, output = cwd / tree, cwd / output
        return self._run_cells(tree, output, backends, cwd, base_env, ovphysx_smoke)

    def _run_cells(self, tree, output, backends, cwd, base_env, ovphysx_smoke):
        from unienv_sim.assets._parity_runner import _pair_timeout

        from .common import write

        if not backends:
            result = subprocess.run(_command(tree, output), cwd=cwd, env=base_env, check=False)
            return _collect(output, result.returncode)
        cells = tuple((backend, self.cells[backend]) for backend in backends)
        rows = []
        with TemporaryDirectory(prefix="g7-cells-", dir=output.parent) as tmp:
            for backend, cell in cells:
                env = {**base_env, **dict(cell.env)}

                def attempt(timeout, tag):
                    timeout = _pair_timeout(backend, timeout)
                    path = Path(tmp) / f"{backend}-{tag}.json"
                    command = _command(tree, path, interpreter=cell.interpreter, backends=(backend,),
                                       host_python=cell.host_python, device=cell.device, timeout=timeout, ovphysx_smoke=ovphysx_smoke)
                    code = self._execute(backend, command, output.with_name(f"{backend}-{tag}.log"),
                                         cwd, env, timeout)
                    return _collect(path, code)["reports"]

                measured = attempt(cell.timeout, "first")
                if any(row.get("backend") != backend for row in measured):
                    raise ValueError(f"Supervised cell returned rows for a different backend: {backend}")
                if cell.retry_timeout is not None and any(item.get("cause") == "worker_timeout" or
                        "TimeoutExpired" in item.get("detail", "") for row in measured for item in row["items"]):
                    measured = attempt(cell.retry_timeout, "retry")
                    if any(row.get("backend") != backend for row in measured):
                        raise ValueError(f"Supervised retry returned rows for a different backend: {backend}")
                rows.extend(measured)
        payload = {"schema": 1, "reports": rows, "failed": sum(row["status"] == "failed" for row in rows),
                   "incomplete": sum(row["status"] == "incomplete" for row in rows),
                   "failure_causes": dict(Counter(item.get("cause", "unexplained") for row in rows
                                                  for item in row["items"] if item["status"] == "failed"))}
        write(output, payload)
        return payload

    def _execute(self, backend, command, log_path, cwd, env, timeout):
        if self.before is not None:
            self.before(backend)
        start = monotonic()
        with log_path.open("wb") as log:
            with subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT, cwd=cwd, env=env,
                                  start_new_session=os.name == "posix") as child:
                deadline = monotonic() + timeout + 120.
                try:
                    while (code := child.poll()) is None:
                        if self.observe(backend, child.pid):
                            raise ValueError(f"{backend} G7 resource supervisor stopped its child")
                        if monotonic() >= deadline:
                            raise ValueError(f"{backend} G7 runner exceeded its dispatch deadline")
                        sleep(.5)
                finally:
                    _stop_owned(child)
            log.write(f'G7 process: {monotonic() - start:.3f}s including imports\n'.encode())
        if code < 0:
            raise ValueError(f"{backend} G7 runner was terminated by signal {-code}; discarded its output")
        return code


def run_hold(tree, output, backend, *, host_env, supervisor):
    """Isolate each support world; use the same interpreter, admission and limits as loaded parity."""
    if supervisor is None:
        cell = Cell(sys.executable, 'cpu' if backend == 'mujoco' else 'cuda:0')
    else:
        cell = supervisor.cells[backend]
    command = [cell.interpreter, '-m', 'unienv_sim_assets.publish.support_hold', str(tree), str(output),
               backend, '--device', cell.device]
    hosts = dict(value.split('=', 1) for value in host_env)
    if backend in hosts:
        command.extend(('--host-env', hosts[backend]))
    if cell.host_python:
        command.extend(('--host-python', cell.host_python))
    log_path = output.with_suffix('.log')
    if supervisor is None:
        with log_path.open('wb') as log:
            code = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, timeout=cell.timeout + 120.).returncode
    else:
        cwd, base_env = supervisor._context
        code = supervisor._execute(backend, command, log_path, cwd, {**base_env, **dict(cell.env)}, cell.timeout)
    if code or not output.is_file():
        with log_path.open('rb') as log:
            log.seek(max(0, log_path.stat().st_size - 1024))
            tail = log.read().decode(errors='replace').strip()
        raise ValueError(f'{backend} G7 support_hold failed (exit {code}): {tail}')
    return read_json(output)


def _stop_owned(child):
    if child.poll() is not None:
        return
    # Allow the runner to clean up its isolated native workers on SIGTERM.
    child.terminate()
    try:
        child.wait(timeout=15.)
    except subprocess.TimeoutExpired:
        if os.name == "posix":
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        else:
            child.kill()
        child.wait()


def _sanitize(value):
    if isinstance(value, str):
        return scrub(value)
    if isinstance(value, list):
        return [_sanitize(item) for item in value]
    if isinstance(value, dict):
        return {key: _sanitize(item) for key, item in value.items()}
    return value


def _described(value):
    return isinstance(value, str) and bool(value.strip())


def _specific_reason(value):
    # A disposition names the actual problem, not just the status or a TODO.
    return _described(value) and ' '.join(re.findall(r'\w+', value.casefold())) not in {
        '', 'failed', 'failure', 'gave up', 'unknown', 'unspecified', 'unsupported', 'not supported',
        'unavailable', 'n a', 'na', 'none', 'todo', 'tbd', 'placeholder', 'not verified', 'not tested',
        'no reason', 'not available', 'backend failed', 'check failed', 'does not work', 'did not work', 'not working',
    }


def _give_up(value, *, explicit=False):
    if not isinstance(value, dict):
        return False
    reason, attempts = value.get("reason"), value.get("attempts")
    kinds = ("upstream", "unknown", UNSUPPORTED_PHYSICS) if explicit else ("upstream", "unknown")
    return (isinstance(reason, dict) and reason.get("kind") in kinds
            and _specific_reason(reason.get("detail"))
            and (reason["kind"] != "upstream" or _described(reason.get("reference")))
            and isinstance(attempts, list) and bool(attempts)
            and all(isinstance(attempt, dict) and _described(attempt.get("remedy"))
                    and {"variant", "params", "evidence"} <= attempt.keys()
                    and _described(attempt.get("result")) and bool(attempt["evidence"])
                    and (not explicit or (_described(attempt["variant"]) and isinstance(attempt["params"], dict)
                                         and isinstance(attempt["evidence"], dict)
                                         and any(value is not None for value in attempt["evidence"].values())))
                    for attempt in attempts))


def validate_disposition(row, package):
    """Validate an administrative row, never native evidence or an infra failure."""
    if not isinstance(row, dict) or row.get("status") != "gave_up" or row.get("backend") not in BACKENDS:
        raise ValueError("Expected one gave_up row for a stock backend")
    if row.get("package") != package:
        raise ValueError("gave_up row must match the staged package id, version and digest")
    evidence = row.get("evidence", {})
    if (row.keys() - {"backend", "package", "status", "cause", "items", "evidence", "give_up",
                     "reason", "detail", "tracking", "rung"}
            or row.get("items", []) != [] or row.get("rung", "loaded") != "loaded"
            or not isinstance(evidence, dict) or evidence.keys() - {"kind", "native_measurement", "reason"}
            or evidence.get("native_measurement", False) is not False):
        raise ValueError("Administrative gave_up row must not contain loaded measurements")
    cause = row.get("cause")
    if cause is not None and (not isinstance(cause, str) or cause in INFRA):
        raise ValueError("gave_up cause must not be an infrastructure failure")
    give_up = row.get("give_up")
    if not _give_up(give_up, explicit=True):
        raise ValueError("gave_up requires a reason and evidenced attempts; the reason must be specific and non-empty")
    reason = give_up["reason"]
    if reason["kind"] == UNSUPPORTED_PHYSICS:
        feature, elements = reason.get("feature"), reason.get("elements")
        detail = reason["detail"].casefold()
        if (not _specific_reason(feature) or not isinstance(elements, list) or not elements
                or not all(_described(element) for element in elements)
                or any(name.strip().casefold() not in detail for name in (feature, *elements))):
            raise ValueError("unsupported_physics reason detail must name the feature and its source elements")
    if any(attempt.get("backend") not in BACKENDS or attempt["backend"] != row["backend"]
           for attempt in give_up["attempts"]):
        raise ValueError("Every gave_up attempt must name the same stock backend as the row")
    return give_up


def needs_raw_evidence(rows):
    """Publish independently checks exceptions, not routine normalized verdicts."""
    return any(row['status'] == 'gave_up' or 'inspection_notes' in row for row in rows.values())


def has_explicit_disposition(payload):
    return any(row.get("status") == "gave_up" and row.get("give_up") for row in payload["reports"])


def validate_disposition_matrix(payload, selected):
    """Require raw native observations beside administrative rows, before G7 policy."""
    from unienv_sim.assets.loaded_parity import _audit_status

    raw = {}
    for row in payload["reports"]:
        backend = row["backend"]
        if backend not in BACKENDS or backend in raw:
            raise ValueError(f"Unexpected or repeated backend row {backend} in raw parity")
        raw[backend] = row
    if raw.keys() != set(selected):
        raise ValueError("Raw loaded parity must contain exactly one row per backend selected for verification")

    def measured(counts):
        return isinstance(counts, dict) and any(type(count) is int and count > 0 for count in counts.values())

    for backend, row in raw.items():
        if row.get("status") == "gave_up":
            continue
        checks = row.get("checks", {})
        build = checks.get("native_build") if isinstance(checks, dict) else None
        if (build != {"passed": 1} or type(build["passed"]) is not int
                or not any(name != "native_build" and measured(counts) for name, counts in checks.items())
                or not isinstance(row.get("items"), list) or not isinstance(row.get("evidence"), dict)):
            raise ValueError(f"{backend}: expected a native measured row alongside gave_up")
        outcome = _audit_status(checks, row["items"])
        if row.get("status") != outcome:
            raise ValueError(f"{backend}: raw status {row.get('status')!r} disagrees with audit outcome {outcome!r}")
    # The normalizer still has to establish an admissible pass from the
    # native evidence; a disposition is not a candidate.
    if not any(raw.get(b, {}).get("status") in PASS | {"failed", "incomplete", DOCUMENTED_GAPS}
               for b in RELEASE_BACKENDS):
        raise ValueError("No measured backend supplied candidate raw loaded parity")
    return raw


def has_release_pass(rows):
    if any(custom_options(row) or _in_memory_recipe(row) for row in rows.values()):
        return False
    return any((row := rows.get(b, {})).get("admissible") and row.get("status") in PASS
               and (row["status"] != "passed_with_approximation" or bool(row.get("evidence")))
               for b in RELEASE_BACKENDS)


def require_measured_pass(raw, normalized):
    # Require a real native audit and the normalizer's independently checked
    # comparison or inspection notes. A disposition cannot count.
    matched = {b: normalized[b] for b in RELEASE_BACKENDS
               if raw[b]["status"] in PASS
               or (raw[b]["status"] == "failed" and normalized[b]["status"] == "passed_with_approximation")
               or (raw[b]["status"] in {"incomplete", DOCUMENTED_GAPS} and normalized[b]["status"] == "passed"
                   and normalized[b].get("inspection_notes"))}
    if not has_release_pass(matched):
        raise ValueError("No measured backend passed both raw and normalized loaded parity")


def _collider_pairs(ir):
    """Compare eligible shape pairs, not whether *any* two shapes on a link pair can touch."""
    from itertools import combinations

    from unienv_sim.assets.exporters.primitives import collision_groups_exclude, groups_for

    filt = ir.collision_filter
    excluded = {frozenset(pair) for pair in filt.exclude_pairs}
    if not filt.parent_child_collisions:
        excluded.update(frozenset((j.parent, j.child)) for j in ir.joints)
    colliders = [((link.name, geom.name), groups_for(filt, link.name, geom))
                 for link in ir.links for geom in link.collisions]
    return {frozenset((a, b)) for (a, ga), (b, gb) in combinations(colliders, 2)
            if a[0] != b[0] and frozenset((a[0], b[0])) not in excluded
            and not collision_groups_exclude(filt.group_exclusions, ga, gb)}


def _verify_compliance(mjcf, usd, config, mass, count):
    """Read back *generated* physics artifacts, not supplied native opinions."""
    import mujoco
    import numpy as np
    from pxr import Usd, UsdPhysics, UsdShade

    model = mujoco.MjModel.from_xml_path(str(mjcf))
    d = config['impedance']
    scale = -(1 - d) / mass
    expected = {'priority': config['priority'], 'solimp': (d, d, .001, .5, 2.),
                'solref': (scale * config['stiffness'], scale * config['damping'])}
    if not count or model.ngeom != count:
        raise ValueError('Unexpected compliant MJCF collider count')
    for key, value in expected.items():
        # The MJCF writer rounds floating point fields to six significant digits.
        actual = getattr(model, f'geom_{key}')
        if not np.allclose(actual, value, rtol=0. if key == 'priority' else 1e-5, atol=0.):
            raise ValueError(f'Generated MJCF compliance mismatch: {key}')
    stage = Usd.Stage.Open(str(usd))
    colliders = [p for p in stage.Traverse() if p.HasAPI(UsdPhysics.CollisionAPI)]
    if len(colliders) != count:
        raise ValueError('Unexpected compliant USD collider count')
    for prim in colliders:
        for key, value in expected.items():
            actual = prim.GetAttribute(f'mjc:{key}').Get()
            if actual is None or not np.allclose(actual, value, rtol=1e-10, atol=0.):
                raise ValueError(f'Generated USD compliance mismatch: mjc:{key}')
        mat, _ = UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial(materialPurpose='physics')
        schemas = mat.GetPrim().GetMetadata('apiSchemas') if mat else None
        if not schemas or 'PhysxMaterialAPI' not in schemas.GetAppliedItems():
            raise ValueError(f'Missing compliant PhysxMaterialAPI at {prim.GetPath()}')
        for key, value in {'physics:restitution': 0., 'physxMaterial:compliantContactAccelerationSpring': False,
                           'physxMaterial:compliantContactStiffness': config['stiffness'],
                           'physxMaterial:compliantContactDamping': config['damping']}.items():
            attr = mat.GetPrim().GetAttribute(key)
            if not attr or not attr.HasAuthoredValueOpinion() or not np.isclose(attr.Get(), value, rtol=1e-6, atol=0.):
                raise ValueError(f'Generated USD compliance mismatch: {key}')


def _compliance_evidence(spec, asset):
    if asset is None:
        raise ValueError('No canonical asset for compliance readback')
    config = spec.physics['compliance']
    link, = [link for link in asset.ir.links if link.collisions]
    with TemporaryDirectory() as tmp:
        mjcf = asset.export('mjcf', Path(tmp) / 'mjcf', role='physics')
        usd = asset.export('usd', Path(tmp) / 'usd', role='physics')
        _verify_compliance(mjcf.path, usd.path, config, link.inertial.mass, len(link.collisions))
    return {'verified_per_contact': config,
            'declared_calibration': spec.attribution.get('physics', {}).get('compliance')}


def _require_auditable_usd_contact(path):
    """Refuse vendor-native contact opinions not checked by the portable import."""
    from pxr import Usd, UsdPhysics

    stage = Usd.Stage.Open(str(path))
    if not stage:
        raise ValueError("cannot open supplied USD to inspect native collision and contact opinions")
    # These native opinions are checked as joint/rigid-body data, not contact
    # settings. The equality/shape tuning namespaces otherwise fail closed.
    mimic = {"newton:mimicCoef0", "newton:mimicCoef1", "newton:mimicJoint"}
    springs = {"mjc:stiffness", "mjc:springref", "mjc:actuatorgravcomp"}
    rigid = {"mjc:gravcomp", "physxRigidBody:disableGravity"}
    prefixes = ("mjc", "mujoco", "physx", "newton", "omni:physx")
    for prim in stage.Traverse(Usd.TraverseInstanceProxies()):
        allowed = (mimic | springs if prim.IsA(UsdPhysics.Joint) else
                   rigid if prim.HasAPI(UsdPhysics.RigidBodyAPI) else set())
        schemas = prim.GetMetadata("apiSchemas")
        # Raw composed tokens also include APIs unknown to this USD installation.
        for name in schemas.GetAppliedItems() if schemas is not None else ():
            if name.lower().startswith(prefixes) and not (name == "NewtonMimicAPI" and prim.IsA(UsdPhysics.Joint)):
                raise ValueError(f"unverified native collision/contact API {name!r} at {prim.GetPath()}")
        for prop in prim.GetAuthoredProperties():
            name = prop.GetName()
            if ((":" in name and name.lower().startswith(prefixes) and name not in allowed)
                    or name in {"physics:simulationOwner", "physics:frictionCombineMode", "physics:restitutionCombineMode"}):
                raise ValueError(f"unverified native collision/contact opinion {name!r} at {prim.GetPath()}")


def _require_exact_collision(entries):
    for entry in entries:
        if (entry.collision_exact is False or entry.category != "exact" and entry.feature.startswith(
                ("collision", "contact_parameter", "usd_collision", "usd_filtered_pair"))):
            raise ValueError(f"cannot certify collision equivalence: {entry.feature} at {entry.item}: {entry.detail}")


def _realization_finding(asset, source, declaration):
    from unienv_sim.assets._resources import native_source_hashes
    from unienv_sim.assets.asset import _read
    from unienv_sim.assets._probe_configurations import _blocking_source_losses
    from unienv_sim.assets.convert import get_exporter
    from unienv_sim.assets.export_cache import export_cached

    root = asset.manifest.path.parent
    expected = native_source_hashes(source)
    if expected != declaration["files"] or any(
            not (file := (source.parent / name).resolve()).is_relative_to(root.resolve())
            or asset.manifest.licenses.get(file.relative_to(root.resolve()).as_posix()) != declaration["license"]
            for name in expected):
        raise ValueError("declared realization files or licenses do not match the supplied USD closure")
    canonical = export_cached(asset.ir, get_exporter("usd"), "physics", False)
    # The reference is the canonical *USD transport*: native MJCF contact
    # tuning with no UsdPhysics counterpart is separately reported as loss.
    _require_exact_collision((*_blocking_source_losses(asset), *(entry for entry in canonical.loss.entries
                              if entry.feature != "contact_parameter" or entry.collision_exact is False)))
    _require_auditable_usd_contact(source)
    imported = tuple(_read(path, cached=True) for path in (canonical.path, source))
    for result in imported:
        _require_exact_collision(result.loss.entries)
    a, b = (result.ir for result in imported)
    left = {(link.name, g.name): g for link in a.links for g in link.collisions}
    right = {(link.name, g.name): g for link in b.links for g in link.collisions}
    if (left.keys() != right.keys() or _collider_pairs(a) != _collider_pairs(b)
            or any(not _geometry_equal(a, b, geom, right[key]) or geom.contact != right[key].contact
                   for key, geom in left.items())):
        raise ValueError("supplied USD changes canonical collider geometry, contact parameters, or pair eligibility")
    return {"realization": declaration, "files": expected, "changed": False, "links": [], "geometry_only": False}


def _variant_findings(declarations, asset, locked):
    from unienv_sim.assets._resources import replace_ir
    from unienv_sim.assets.asset import _read

    def without_collisions(ir):
        return replace_ir(ir, links=tuple(replace(link, collisions=()) for link in ir.links))

    def contact_policy_changed(a, b):
        for before, after in zip(a.links, b.links):
            known = {g.name: (g.contact, g.groups) for g in before.collisions}
            choices = tuple(known.values())
            if any((g.contact, g.groups) != known[g.name] if g.name in known
                   else (g.contact, g.groups) not in choices for g in after.collisions):
                return True
        return False

    findings, errors = {}, []
    if asset is None:
        return findings, errors

    def with_package_controllers(ir):
        # Canonical Asset.load has applied the manifest, whereas _read imports
        # only a native source. Package defaults apply to all selected sources.
        defaults = asset.manifest.controllers
        return replace_ir(ir, controllers={**ir.controllers, **defaults}) if defaults else ir

    canonical = with_package_controllers(asset.ir)
    for key, source in asset.manifest.sources.items():
        if key == "*" or key.endswith(":render") or "." in key or key in declarations:
            continue
        from unienv_sim.scene.alternatives import Alternatives

        paths = [option.value for option in source.options] if isinstance(source, Alternatives) else [source]
        differs = any(_content(canonical, physics=True) !=
                      _content(with_package_controllers(_read(path, cached=True).ir), physics=True) for path in paths)
        if differs:
            errors.append(f"Physics source {key!r} differs from canonical without variant provenance")
    for key, provenance in declarations.items():
        source = asset.manifest.sources[key]
        if not hasattr(source, "is_file"):
            errors.append(f"Variant {key!r} must name one physics source file")
            continue
        if "realization" in provenance:
            try:
                findings[key] = _realization_finding(asset, source, provenance["realization"])
            except (ValueError, OSError) as exc:
                errors.append(f"Realization {key!r}: {exc}")
            continue
        a, b = canonical, with_package_controllers(_read(source, cached=True).ir)
        a_nc, b_nc = without_collisions(a), without_collisions(b)
        different = _content(a_nc, physics=True) != _content(b_nc, physics=True)
        changed = _content(a, physics=True) != _content(b, physics=True)
        if "generated" in provenance and (different or contact_policy_changed(a, b)):
            errors.append(f"Generated variant {key!r} changes visuals, inertials, or other non-geometry data")
        links = [left.name for left, right in zip(a.links, b.links)
                 if len(left.collisions) != len(right.collisions)
                 or any(not _geometry_equal(a, b, x, y) for x, y in zip(left.collisions, right.collisions))]
        if "found" in provenance:
            found = provenance["found"]
            relative = PurePosixPath(source.relative_to(asset.manifest.path.parent).as_posix())
            if not any(item.url == found["url"] and item.rev == found["rev"]
                       and relative.is_relative_to(item.mount)
                       and (PurePosixPath(item.path) / relative.relative_to(item.mount)).as_posix() == found["path"]
                       and any(dest == relative.as_posix() for _, dest, _ in external_files(item, lock))
                       for item, lock in locked.values()):
                errors.append(f"Found variant {key!r} does not identify a pinned external source")
            dynamics = [detail for _, detail in _dynamics_changes(a, b, 0)]
            diffs = [f"{field.name} differs from the canonical IR" for field in fields(a_nc)
                     if field.compare and field.name != "provenance" and getattr(a_nc, field.name) != getattr(b_nc, field.name)]
            if different and not diffs:
                diffs.append("Non-collision resource bytes differ from canonical")
            findings[key] = {"differences": [*diffs, *dynamics], "dynamics_changed": bool(dynamics),
                             "changed": changed, "links": links, "geometry_only": not (different or dynamics or contact_policy_changed(a, b))}
        else:
            findings[key] = {"differences": [], "dynamics_changed": False, "changed": changed, "links": links, "geometry_only": True}
    return findings, errors


_TRIAGE_REFERENCE = {"upstream": "reference", "adapter_refusal": "tracking"}
_BLOCKING_ITEM_STATUSES = ("failed", "unavailable", "incomplete")


def _item_triage(authored):
    """Index explicit attribution by check and subject, without wildcard rules."""
    rules = authored.get("items", [])
    if not isinstance(rules, list) or ("items" in authored and authored.get("check") is not None):
        raise ValueError("parity triage items must be a list, separate from the legacy single check")
    by_item = {}
    for rule in rules:
        if not isinstance(rule, dict) or not all(_described(rule.get(key)) for key in ("check", "subject", "cause")):
            raise ValueError("parity triage item requires check, subject and cause")
        field = _TRIAGE_REFERENCE.get(rule["cause"])
        if field is None or not _described(rule.get(field)):
            raise ValueError("parity triage item requires an upstream reference or adapter refusal tracker")
        key = rule["check"], rule["subject"]
        if key in by_item:
            raise ValueError(f"duplicate parity triage item {key!r}")
        by_item[key] = {k: rule[k] for k in ("check", "subject", "cause", field)}
    return by_item


def _blocking_items_complete(report, items):
    checks = report.get("checks")
    if not isinstance(checks, dict):
        return False
    expected = {}
    for check, counts in checks.items():
        if not isinstance(counts, dict):
            return False
        for status in _BLOCKING_ITEM_STATUSES:
            n = counts.get(status, 0)
            if type(n) is not int or n < 0:
                return False
            if n:
                expected[check, status] = n
    return expected == Counter((item.get("check"), item.get("status")) for item in items)


def _nonpass(status, cause, items, evidence, report, authored, item_triage):
    """Require separate triage for each blocking item; never upgrade infrastructure."""
    if status not in {"failed", "refused"}:
        return False, cause
    active = items or [{"cause": cause}]
    # An explicit row-level cause is authoritative. It can be absent in a
    # stock report with individual findings; those must still name a cause.
    can_attribute = report.get("cause") in (None, "unexplained") and cause in (None, "unexplained")
    counts = Counter((item.get("check"), item.get("subject")) for item in report.get("items", ())) if item_triage else {}
    attributed, reasons = [], set()
    for item in active:
        why = item.get("cause", cause)
        key = item.get("check"), item.get("subject")
        if (can_attribute and item.get("cause") == "unexplained" and item.get("status") == "failed"
                and (rule := item_triage.get(key))):
            if counts[key] != 1:
                return False, cause
            attributed.append(rule)
            reasons.add(rule["cause"])
            continue
        if why == "unexplained" and authored.get("check") is not None and authored["check"] == item.get("check") and (
                len(active) == 1 or authored.get("subject") is not None and authored["subject"] == item.get("subject")):
            why = authored.get("cause", why)
        kind = _TRIAGE_REFERENCE.get(why)
        if kind is None:
            return False, cause
        value = item.get(kind) or report.get(kind) or authored.get(kind) or evidence.get(kind)
        if not _described(value):
            return False, cause
        evidence[kind] = value
        reasons.add(why)
    if attributed:
        if not _blocking_items_complete(report, items):
            return False, cause
        evidence["item_triage"] = attributed
        if cause in (None, "unexplained") and len(reasons) == 1:
            cause = next(iter(reasons))
    return True, cause


# These are gaps in the checker, not a refusal to load the asset. Match the
# actual adapter/checker emissions, not arbitrary `coverage` claims.
_PHYSX_OBSERVATION_GAPS = {
    "collision_geometry": "PhysX tensor view does not expose cooked hulls",
    "collision_filter": "PhysX tensor view does not expose per-pair cooked filter state",
}


def _observation_gap(backend, raw, items, checks):
    gaps = _PHYSX_OBSERVATION_GAPS if backend in {"isaaclab", "ovphysx"} else {}
    # Core stores successful observations as counters, not in `items`.
    passed = {name for name, counts in checks.items() if counts.get("passed", 0) > 0}
    if (raw != "incomplete" or not items or "native_build" not in passed or not passed - {"native_build"}
            or any(counts.get("failed", 0) or counts.get("approximated", 0) for counts in checks.values())):
        return False

    def known(item):
        if item.get("status") != "unavailable" or item.get("cause") != "coverage":
            return False
        check, detail = item.get("check"), item.get("detail")
        if (backend == "isaaclab" and check == "collision_filter"
                and detail == "RepX contains per-shape filter data, not the eligible pair table"):
            # The terminal readback must have produced both actual cooked
            # counts and filter membership. The remainder is the same
            # unavailable eligible-pair table, not a new geometry waiver.
            return (item.get("ledger_key") == "asset_parity.cooked_collision_pair_table"
                    and {"collision_geometry.count", "collision_filter.shape_pair_membership"} <= passed)
        return (check in gaps and detail == gaps[check]
                and item.get("ledger_key") == "asset_parity.cooked_collision_readback")

    return all(map(known, items))


def _inspection_notes(backend, report, items, raw_items):
    """Promote only the inspection carve-outs already proven by evaluate."""
    from unienv_sim import _coverage_ledger

    if (not items or not _blocking_items_complete(report, items)
            or report.get("cause") not in {None, "coverage", "upstream_observation_unavailable"}
            or report["checks"].get("native_build") != {"passed": 1}
            or any(item.get("status") not in {"unavailable", "skipped"} for item in raw_items)
            or any(n for counts in report["checks"].values() for status, n in counts.items()
                   if status not in {"passed", "unavailable", "skipped"})):
        return []
    ledger = _coverage_ledger.entries(backend)
    notes = []
    for item in items:
        key = _coverage_ledger.observation_key(item, backend, ledger, legacy=True)
        if key is None:
            return []
        detail = item.get("detail")
        notes.append({"check": item["check"], "detail": detail if _described(detail) else ledger[key]["reason"],
                      "ledger_key": key})
    return notes

def _kit_sdf_pair_table_gap(backend, report, items, evidence, asset):
    """Use the exact existing RepX limitation only after every other shape check."""
    if not evidence.get("kit_sdf"):
        return True  # This restriction applies only to the locked Kit path.
    from unienv_sim import _coverage_ledger

    count = len(asset.ir.links)
    checks = report.get("checks", {})
    key = "asset_parity.cooked_collision_pair_table"
    return (backend == "isaaclab" and _blocking_items_complete(report, items)
            and checks.get("collision_geometry.count") == {"passed": count}
            and checks.get("collision_filter.shape_pair_membership") == {"passed": count}
            and len(items) == 1 and items[0].get("check") == "collision_filter"
            and items[0].get("ledger_key") == key
            and _coverage_ledger.observation_key(items[0], backend, _coverage_ledger.entries(backend), legacy=True) == key)


def _all_drives_measured(items, checks, raw_items, drive_count):
    if (not items or not drive_count or not _blocking_items_complete({"checks": checks}, items)
            or any(item.get("status") not in {"unavailable", "skipped"}
                   or item.get("check") == "actuator_response" for item in raw_items)
            or any(counts.get("failed", 0) or counts.get("approximated", 0) for counts in checks.values())):
        return False
    built = checks.get("native_build", {}).get("passed")
    response = checks.get("actuator_response", {})
    return (type(built) is int and built > 0 and type(response.get("passed")) is int
            and response == {"passed": drive_count})


def _is_impedance_gap(item, backend, ledger):
    from unienv_sim import _coverage_ledger

    return (item.get("check") == "actuator_response.impedance"
            and item.get("cause") == "upstream_observation_unavailable"
            and _coverage_ledger.observation_key(item, backend, ledger) == "asset_parity.live_constraint_rows")


def _documented_impedance_gap(backend, items, checks, raw_items, drive_count):
    """The drive response was measured; only readback of live resistance is missing."""
    from unienv_sim import _coverage_ledger

    if not _all_drives_measured(items, checks, raw_items, drive_count):
        return False
    ledger = _coverage_ledger.entries(backend)
    return all(_is_impedance_gap(item, backend, ledger) for item in items)


def _referenced_equality_gap(backend, items, checks, raw_items, evidence, asset, physics):
    from unienv_sim import _coverage_ledger
    from unienv_sim.assets._soft_equality_probe import (
        REFERENCED_EQ,
        REFERENCED_SIGNATURE,
        pinned_referenced_signature,
        referenced_signature_matches,
    )
    from unienv_sim.assets._probe_clock import ProbeClock
    from unienv_sim.assets.convert import AssetError
    from unienv_sim.assets.loaded_parity import ParityTolerances

    if (backend != "isaaclab-newton" or asset.composition is None or not asset.composition.strict
            or not _all_drives_measured(items, checks, raw_items, len(asset.ir.actuators))
            or checks.get(REFERENCED_SIGNATURE) != {"passed": 1}
            or evidence.get("realization") != {"status": "passed", "differences": [], "native_differences": []}
            or physics.get("target") != "usd" or physics.get("native") is not True or physics.get("path") is not None):
        return False
    ledger = _coverage_ledger.entries(backend)
    gaps = [item for item in items if item.get("check") == "equality_parameters"]
    if (len(gaps) != 1 or gaps[0].get("cause") != "coverage"
            or _coverage_ledger.observation_key(gaps[0], backend, ledger, legacy=True) != REFERENCED_EQ
            or any(not _is_impedance_gap(item, backend, ledger) for item in items if item is not gaps[0])):
        return False
    try:
        # Resolve this package's own route before trusting a worker's realized
        # route. The latter must additionally show that the adapter did not
        # fall back after trying the references. No simulator setup is needed.
        handle = asset.handle(backend, "physics")
        recipe = handle.composition
        if recipe.realization != "verbatim" or not recipe.strict or recipe.replaying:
            return False
        handle.prepare()
        selection = handle.provenance
        if (selection.target != "usd" or physics.get("source_key") != selection.source_key
                or not any(item.get("rule_id") == "asset.composition.verbatim" for item in physics["decisions"])):
            return False
        selections = {tuple(part["part"]): part["source_key"] for part in evidence["part_selections"]}
        if (selections != {(name,): part.source_key for name, part in recipe.parts.items()}
                or any(part.composition is not None or part.input_path is None
                       or part.input_path != part._asset._canonical_path for part in recipe.parts.values())):
            return False
        witness = evidence[REFERENCED_SIGNATURE]
        transient = evidence["transient_oracle"]
        if transient["mode"] != "hard_tangent" or transient["solver"] != "SolverMuJoCo":
            return False
        step = ProbeClock.source(asset).timestep_s
        if step is None:
            return False
        expected, sources = pinned_referenced_signature(asset, step=step)
        point_atol = ParityTolerances().position_m
        return (witness["canonical_sources"] == sources
                and referenced_signature_matches(expected, witness["expected"], point_atol=0.)
                and referenced_signature_matches(expected, witness["actual"], point_atol=point_atol))
    except (AssetError, AttributeError, ImportError, KeyError, OSError, RuntimeError, TypeError, ValueError):
        return False


def _certified_closed_chain(backend, raw, items, checks, evidence, ir):
    """Check the witnessed numbers against stock tolerances, not report labels."""
    import numpy as np

    from unienv_sim.assets._closed_chain_probe import HOLD_SECONDS, TRANSIENT_CAUSE, linked_joints
    from unienv_sim.assets.loaded_parity import ParityTolerances

    tol = ParityTolerances()
    dofs = len(ir.movable_joints)
    travel_atol = HOLD_SECONDS * tol.response_velocity

    def vector(value):
        if (not isinstance(value, list) or len(value) != dofs
                or not all(type(x) in (float, int) for x in value)):
            return None
        result = np.asarray(value, dtype=float)
        return result if np.isfinite(result).all() else None

    def bounded(value, limit):
        return type(value) in (float, int) and 0 <= value <= limit

    sustained = evidence.get("closed_chain_sustained", {})
    transients = evidence.get(TRANSIENT_CAUSE, {})
    closed = checks.get("closed_chain_sustained", {})
    linked = linked_joints(ir)
    commands = {d.name for d in ir.actuators if d.joint in linked}
    subjects = commands | ({"asset"} if any(j.stiffness for j in ir.movable_joints) else set())
    if (raw != "incomplete" or not checks.get("native_build", {}).get("passed") or not commands
            or closed != {"passed": len(subjects)} or not isinstance(sustained, dict)
            or sustained.keys() != subjects or not isinstance(transients, dict)):
        return False
    for row in sustained.values():
        if (not isinstance(row, dict) or row.get("status") != "passed" or row.get("horizon_s") != HOLD_SECONDS
                or not bounded(row.get("max_point_gap_m"), tol.position_m)
                or not bounded(row.get("max_affine_gap"), tol.limits)):
            return False
        want, got = (vector(row.get(key)) for key in ("expected_travel", "native_travel"))
        if (want is None or got is None or not np.allclose(got, want, atol=travel_atol, rtol=tol.response_rtol)
                or not np.any(abs(want) > travel_atol) or not np.any(abs(got) > travel_atol)):
            return False

    unresolved = []
    found = False
    for item in items:
        if item.get("cause") != TRANSIENT_CAUSE:
            unresolved.append(item)
            continue
        check, subject = item.get("check"), item.get("subject")
        if (item.get("status") != "unavailable" or check not in {"actuator_response", "passive_spring_preload"}
                or subject not in sustained):
            return False
        by_check = transients.get(check)
        control = by_check.get(subject) if isinstance(by_check, dict) else None
        if (not isinstance(control, dict) or control.get("matched_control") not in ("rk4", "rk4_near_hard")
                or not isinstance(control.get("controls"), dict)
                or control.get("expected") != item.get("expected") or control.get("observed") != item.get("actual")):
            return False
        want, observed = vector(item.get("expected")), vector(item.get("actual"))
        loaded = vector(control["controls"].get("loaded"))
        matched = vector(control["controls"].get(control["matched_control"]))
        if (any(v is None for v in (want, observed, loaded, matched))
                or np.allclose(observed, want, atol=tol.response_velocity, rtol=tol.response_rtol)
                or not np.allclose(loaded, observed, rtol=1e-4, atol=1e-6)
                or not np.allclose(matched, want, atol=tol.response_velocity, rtol=tol.response_rtol)):
            return False
        found = True
    return found and (not unresolved or _observation_gap(backend, raw, unresolved, checks))


def _geometry_only_items(items):
    checks = {"collision_geometry.count", "collision_geometry.volume", "collision_geometry.signed_distance",
              "collision_geometry.plane", "collision_geometry.plane_origin", "collision_geometry.plane_normal"}
    return bool(items) and all(item.get("status") == "failed" and item.get("check") in checks for item in items)


def _recipe_links(asset, links, path=()):
    """The canonical recipe owns the expected part paths and graft links."""
    if asset.composition is None:
        return
    by_part = {}
    for outer, local in links.items():
        if local in asset.composition_names:
            name, inner = asset.composition_names[local]
            by_part.setdefault(name, {})[outer] = inner
    for name, part in asset.composition.parts.items():
        child, owned = (*path, name), by_part.get(name, {})
        yield child, owned
        yield from _recipe_links(part, owned, child)


def _part_selection_errors(selections, expected):
    if not isinstance(selections, list):
        return ["Missing part_selections for the assembled recipe"]
    seen, errors = set(), []
    for row in selections:
        path = row.get("part") if isinstance(row, dict) else None
        if not isinstance(path, list) or not path or not all(isinstance(name, str) for name in path):
            errors.append("Malformed part path in part_selections")
            continue
        part = tuple(path)
        if part in seen or part not in expected:
            errors.append(f"Unexpected or repeated part_selections entry for {'/'.join(part)}")
            continue
        seen.add(part)
        if not row.get("links") or row["links"] != expected[part]:
            errors.append(f"Part selection {'/'.join(part)} must record its non-empty graft links")
        if "source_key" not in row or row["source_key"] is not None and not _described(row["source_key"]):
            errors.append(f"Malformed source key in part_selections for {'/'.join(part)}")
        if type(row.get("different")) is not bool:
            errors.append(f"Missing canonical comparison in part_selections for {'/'.join(part)}")
    if missing := expected.keys() - seen:
        errors.append("Missing part_selections for " + ", ".join("/".join(path) for path in sorted(missing)))
    return errors


def _part_variants(selections, resolve_part):
    """Use the runner's actual selections, not another round of source selection."""
    used, changed_links, errors = [], set(), []
    changed = False
    for selection in selections:
        path, key = tuple(selection["part"]), selection["source_key"]
        if key in (None, "*"):
            if selection.get("different"):
                errors.append(f"Selected part {'/'.join(path)} differs from canonical without variant provenance")
            continue
        ref, sources, declarations, findings, findings_errors = resolve_part(path)
        if key not in sources:
            errors.append(f"Selected part {'/'.join(path)} has no physics source {key!r}")
            continue
        errors.extend(f"{'/'.join(path)}: {error}" for error in findings_errors)
        if key not in findings:
            if selection.get("different") and not findings_errors:
                errors.append(f"Selected part {'/'.join(path)} source {key!r} differs from canonical without variant provenance")
            continue
        variant = findings[key]
        if "realization" in variant:
            errors.append(f"Selected nested realization {'/'.join(path)} lacks independent native proof")
            continue
        changed |= variant["changed"] or selection["different"]
        links = sorted(outer for outer, inner in selection["links"].items() if inner in variant["links"])
        used.append({"part": list(path), "ref": ref, "variant": key, "provenance": declarations[key], "links": links})
        if variant["geometry_only"]:
            changed_links.update(links)
    return used, changed, changed_links, errors


def _part_geometry_items(items, links, asset):
    if not _geometry_only_items(items):
        return False
    by_subject = {}
    for link in asset.ir.links:
        for geom in link.collisions:
            by_subject.setdefault(f"{link.name}/{geom.name}", set()).add(link.name)
    for item in items:
        subject = item.get("subject")
        owners = {subject} if item["check"] == "collision_geometry.count" else by_subject.get(subject, set())
        if len(owners) != 1 or not owners <= links:
            return False
    return True


def _kit_sdf_part_paths(asset):
    """Expected owners and colliders for Kit's generated USD part references."""
    from unienv_sim.assets.exporters.primitives import usd_identifier

    # Kit's one-entity audit instantiates each part USD at MountN/SourceN
    # in graft order. For portable exports the USD writer's /Asset/Li_name
    # owner is namespace-edited to /Asset/PartN_Li_name. Pin the entire path
    # against that recipe and the exact part IR, not a receipt-owned alias.
    parts = asset.composition.parts
    order = dict.fromkeys(asset.composition_names[link.name][0] for link in asset.ir.links)
    owners, colliders = {}, {}
    for n, name in enumerate(order):
        part = parts[name]
        if (part.composition is not None or part.has_alternatives
                or any(Path(source).suffix.lower() in {'.usd', '.usda', '.usdc', '.usdz'} for source in part.sources.values())):
            return None  # No deterministic portable-export namespace to attest.
        by_inner = {inner: outer for outer, (owner, inner) in asset.composition_names.items() if owner == name}
        for i, link in enumerate(part.ir.links):
            outer = by_inner[link.name]
            prefix = outer.removesuffix(link.name)
            relative = f'Asset/Mount{n}/Source{n}/Asset/Part{n}_L{i}_{usd_identifier(link.name)}'
            path = owners[outer] = f'/World/envs/env_0/Entity0/{relative}'
            for slot, geom in enumerate(link.collisions):
                colliders[outer, prefix + geom.name] = f'{path}/C{slot}_{usd_identifier(geom.name)}'
    return owners, colliders


def _kit_sdf_generated_paths(ir):
    """Expected owner and shape names for the portable full-graft USD export."""
    from unienv_sim.assets.exporters.primitives import usd_identifier

    owners, colliders = {}, {}
    for i, link in enumerate(ir.links):
        path = owners[link.name] = f'/World/envs/env_0/Entity0/Asset/Asset/L{i}_{usd_identifier(link.name)}'
        for slot, geom in enumerate(link.collisions):
            colliders[link.name, geom.name] = f'{path}/C{slot}_{usd_identifier(geom.name)}'
    return owners, colliders


def _kit_reference_path(path):
    return isinstance(path, str) and re.match(r"^/World/envs/env_0/Entity0/Asset/Mount\d+/Source\d+/", path)


def _kit_sdf_repx_inventory(ir, repx, expected_paths=None):
    """Join the full native shape inventory to the opaque RepX filter words."""
    from unienv_sim.assets.exporters.primitives import usd_identifier

    if expected_paths is not None:
        owners, collider_paths = expected_paths
        observed = repx['observed_owners']
        required = {owners[link.name] for link in ir.links if link.collisions}
        if not isinstance(observed, list) or len(observed) != len(set(observed)) or not required <= set(observed):
            return {}
    elif any(_kit_reference_path(path) for path in repx.get('observed_owners', ())):
        return {}  # Native references cannot use the flattened basename check.

    shapes = repx["shapes"]
    if shapes.keys() != {link.name for link in ir.links}:
        return {}
    by_path, by_slot = {}, {}
    for link in ir.links:
        native = shapes[link.name]
        if len(native) != len(link.collisions):
            return {}
        for shape in native:
            slot, path = shape.get("canonical_slot"), shape.get("shape")
            if (type(slot) is not int or not 0 <= slot < len(link.collisions)
                    or not isinstance(path, str) or not path.startswith("/") or path in by_path
                    or (link.name, slot) in by_slot):
                return {}
            geom = link.collisions[slot]
            canonical = f"C{slot}_{usd_identifier(geom.name)}"
            basename = path.rsplit("/", 1)[-1]
            # Locked overlays are articulations, not welded shapes with an
            # original_name alias. Check the native path itself.
            if expected_paths is not None:
                if path != collider_paths.get((link.name, geom.name)):
                    return {}
            elif basename != canonical or _kit_reference_path(path):
                return {}
            by_path[path] = link.name, slot
            by_slot[link.name, slot] = shape
    words_by_path, nonzero = set(), Counter()
    for row in repx["filter_words"]:
        path, slot, words = row["shape"], row["canonical_slot"], row["words"]
        if (path in words_by_path or type(slot) is not int or by_path.get(path) != (row["link"], slot)
                or not isinstance(words, list) or len(words) != 4
                or any(type(word) is not int or not 0 <= word < 2**32 for word in words)):
            return {}
        words_by_path.add(path)
        if words[1] != 0:
            nonzero[row["link"]] += 1
    exclusions = {link for pair in ir.collision_filter.exclude_pairs for link in pair}
    if (words_by_path != by_path.keys() or any(nonzero[link.name] != (len(link.collisions) if link.name in exclusions else 0)
                                              for link in ir.links)):
        return {}
    return by_slot


def _kit_sdf_evidence(backend, asset, evidence, checks):
    """An overlay is never admitted on the ordinary RepX coverage gap alone."""
    witnessed = evidence.get("kit_sdf", {})
    if backend != "isaaclab" or asset is None:
        return not witnessed
    from unienv_sim.assets._kit_sdf import authored_hulls, bounded_witness, canonical_hull, triangle_hash
    from unienv_sim.assets.loaded_parity import ParityTolerances

    try:
        locked = authored_hulls(asset)
        if not locked:
            return not witnessed
        if (not isinstance(witnessed, dict) or witnessed.keys() != {f"{a}/{b}" for a, b in locked}
                or checks.get("collision_geometry.sdf") != {"passed": len(locked)}
                or checks.get("collision_filter.stage_declarations", {}).get("passed", 0) < 1):
            return False
        tol = ParityTolerances()
        geometry = {(link.name, geom.name): (slot, geom) for link in asset.ir.links
                    for slot, geom in enumerate(link.collisions)}
        selection = evidence.get("asset_selection", {}).get("isaaclab:physics", {})
        realization = evidence.get("realization", {})
        # Bind either generated Kit route to the exact authored USD
        # namespace for every collider. Do not infer the route from paths.
        expected_paths = None
        rules = {item.get("rule_id") for item in selection.get("decisions", ())}
        reference = "asset.composition.verbatim" in rules
        generated = "asset.composition.generated" in rules
        if reference and generated:
            return False
        if (asset.composition is not None and not reference and not generated
                and not (selection.get("native") is True and selection.get("source_key") in asset.sources
                         and realization.get("supplied", {}).get("source_key") == selection.get("source_key"))):
            return False  # Missing effective route, not a checked supplied USD.
        if reference or generated:
            if (asset.composition is None or selection.get("target") != "usd" or selection.get("source_key") != "*"
                    or realization.get("supplied") is not None or realization.get("status") != "passed"
                    or realization.get("differences") != [] or realization.get("native_differences") != []):
                return False
            from unienv_sim.assets.convert import AssetError

            try:
                canonical_mode = asset.handle("isaaclab", "physics").composition.realization
            except AssetError:
                return False
        if reference:
            if canonical_mode != "verbatim" or selection.get("native") is not True or selection.get("path") is not None:
                return False
            expected_paths = _kit_sdf_part_paths(asset)
            if expected_paths is None:
                return False
        elif generated:
            path = selection.get("path")
            if (canonical_mode not in ("verbatim", "generated") or selection.get("native") is not False
                    or not isinstance(path, str) or PurePosixPath(path).suffix not in (".usd", ".usda", ".usdc")):
                return False
            expected_paths = _kit_sdf_generated_paths(asset.ir)
        inventory = _kit_sdf_repx_inventory(asset.ir, evidence.get("physx_repx", {}), expected_paths)
        for (link, name), digest in locked.items():
            row = witnessed[f"{link}/{name}"]
            slot, geom = geometry[link, name]
            shape = inventory.get((link, slot), {})
            if (not bounded_witness(row, digest, tol.hull_distance_m, tol.hull_volume_rtol)
                    or triangle_hash(*canonical_hull(asset.ir, geom)) != digest
                    or shape.get("shape") != row.get("shape")
                    or shape.get("type") not in {"mesh", "repx_unserialized"}):
                return False
        return True
    except (AttributeError, KeyError, OSError, TypeError, ValueError, RuntimeError):
        return False


def evaluate(payload, spec, asset, physics_class, *, digest, selected=BACKENDS, locked=None, resolve_part=None):
    """Normalize measured and explicitly bound administrative rows."""
    require_defaults(payload)  # Also applies when publish reopens bound raw evidence.
    variants, errors = _variant_findings(spec.variants, asset, locked or {})
    compliance = None
    if 'compliance' in (getattr(spec, 'physics', None) or {}):
        try:
            compliance = _compliance_evidence(spec, asset)
        except (ValueError, RuntimeError) as exc:
            errors.append(f'Contact compliance readback failed: {exc}')
    package = {"id": spec.id, "version": str(spec.version), "digest": digest}
    reports = {}
    for report in payload.get("reports", []):
        name = report["backend"]
        if name not in selected or name in reports:
            errors.append(f"Unexpected or repeated backend row {name}")
            # Reject the duplicate, but don't let the administrative row hide the measurement.
            if name in reports and reports[name].get("status") == "gave_up" and report.get("status") != "gave_up":
                reports[name] = report
            continue
        reports[name] = report
    missing = set(selected) - reports.keys()
    required = set(RELEASE_BACKENDS) - set(selected)
    if required:
        errors.append(f"Missing release G7 backend rows: {', '.join(sorted(required))}")
    if missing:
        errors.append(f"Missing loaded parity rows for {', '.join(sorted(missing))}")
    triage = spec.parity.get("triage", {})
    item_triage = {backend: _item_triage(authored) for backend, authored in triage.items()}
    rows, exercised = {}, set()
    expected_parts = dict(_recipe_links(asset, {link.name: link.name for link in asset.ir.links})) if resolve_part else {}
    strict_diffs = {key: list(result.problems) for key, result in asset.consistency.items()
                    if isinstance(spec.sources.get(key), dict) and spec.sources[key].get("strict") is False and result.problems} if asset else {}
    for backend, report in reports.items():
        evidence = dict(report["evidence"]) if isinstance(report.get("evidence"), dict) else {}
        if compliance and backend in RELEASE_BACKENDS:
            evidence['contact_compliance'] = compliance
        selections = evidence.get("asset_selection") or {}
        physics = selections.get(f"{backend}:physics") or selections.get("physics")
        if not physics:
            physics = next((row for consumer, row in selections.items() if consumer.endswith(":physics")), {})
        measured = evidence.get("selected_representation") or {}
        key = report.get("variant") or physics.get("source_key") or measured.get("source_key")
        raw = status = report.get("status", "missing_status")
        loaded = raw in PASS or raw == DOCUMENTED_GAPS
        if key is None and loaded and set(spec.sources) == {"*"}:
            key = "*"
        raw_items = report.get("items", [])
        items = [item for item in raw_items if item.get("status") in _BLOCKING_ITEM_STATUSES]
        causes = {item.get("cause") for item in items}
        cause = report.get("cause") or (next(iter(causes)) if len(causes) == 1 else None)
        authored = triage.get(backend, {})
        give_up = None
        reason = report.get("reason") or report.get("detail") or evidence.get("reason")
        if reason:
            evidence["reason"] = reason
        if strict_diffs:
            evidence["strict_false_differences"] = strict_diffs
        if raw_items:
            evidence["items"] = raw_items
        if report.get("evidence") and not isinstance(report["evidence"], dict):
            evidence["reported"] = report["evidence"]
        realization = reported_realization = report.get("realization") or evidence.get("realization")
        if spec.composition is not None:
            realization = realization or {"status": "not_run", "reason": "runner recorded no native check_realization"}
            evidence["realization"] = realization
        invalid_evidence = not _kit_sdf_evidence(backend, asset, evidence, report.get("checks", {}))
        if invalid_evidence:
            errors.append(f"{backend}: pinned canonical Kit SDF lacks complete in-tolerance native evidence")
        if measured.get("source_key") not in (None, key):
            errors.append(f"{backend}: selection and measured variant sources disagree")
            invalid_evidence = True
        if key not in (None, "*") and key not in spec.sources and spec.composition is None:
            errors.append(f"{backend}: reported unknown variant {key!r}")
            invalid_evidence = True
        if measured.get("different") and key not in variants and spec.composition is None:
            errors.append(f"{backend}: tested a different physics representation without variant provenance")
            invalid_evidence = True
        if spec.variants and loaded and key is None:
            errors.append(f"{backend}: loaded report did not identify its physics source")
            invalid_evidence = True

        selected_check = measured.get("selected", {})
        canonical_check = measured.get("canonical", {})
        witnessed = (selected_check.get("status") == "passed" and bool(selected_check.get("measurements"))
                     and canonical_check.get("status") in {"passed", "failed"} and bool(canonical_check.get("measurements")))
        used, part_changed, links = [], False, set()
        part_selections = evidence.get("part_selections")
        # A genuine pre-build refusal has no selected handles; only the
        # existing refusal rules can admit it, never the variant waiver.
        built = report.get("checks", {}).get("native_build", {}).get("passed")
        if resolve_part is not None and (loaded or built or physics or measured or "part_selections" in evidence):
            part_errors = _part_selection_errors(part_selections, expected_parts)
            if not part_errors:
                used, part_changed, links, part_errors = _part_variants(part_selections, resolve_part)
            if part_errors:
                errors.extend(f"{backend}: {error}" for error in part_errors)
                invalid_evidence = True
            if used:
                evidence["part_variants"] = used
        variant = variants.get(key, {})
        realization_route = "realization" in variant
        if realization_route:
            checked = (realization.get("status") == "passed" and realization.get("differences") == []
                       and realization.get("native_differences") == []
                       and realization.get("supplied") == {"source_key": key, "files": variant["files"]}
                       and physics.get("native") is True and physics.get("source_key") == key)
            if checked and not measured.get("different") and not part_changed:
                evidence["realization_provenance"] = variant["realization"]
            else:
                errors.append(f"{backend}: strict supplied USD realization lacks matching native proof for {key!r}")
                invalid_evidence = True
        elif key in variants:
            evidence["variant_differences"] = variant["differences"]
            if witnessed and canonical_check["status"] == "failed" and variant["geometry_only"] and (
                    (status in {"failed", "passed_with_approximation"} and _geometry_only_items(items)) or status == "passed"):
                status = "passed_with_approximation"
            elif status in PASS:
                if (measured.get("different") or variant["changed"]) and not witnessed:
                    invalid_evidence = True
                elif witnessed and canonical_check["status"] == "failed":
                    invalid_evidence = True  # Not a geometry-only approximation.
                elif variant["dynamics_changed"] and status == "passed":
                    status = "passed_with_approximation"
                # Identical representations do not need a second collision audit.
                elif witnessed and status == "passed_with_approximation" and not items:
                    status = "passed"

        elif resolve_part is not None:
            if witnessed and canonical_check["status"] == "failed":
                explained = (_part_geometry_items(canonical_check["items"], links, asset)
                             and (not items and status in PASS or _part_geometry_items(items, links, asset)))
                if explained and status in PASS | {"failed"}:
                    status = "passed_with_approximation"
                elif status in PASS:
                    invalid_evidence = True
            elif status in PASS:
                if part_changed and not witnessed:
                    errors.append(f"{backend}: selected part variants lack native comparison evidence")
                    invalid_evidence = True
                elif measured.get("different") and not used and key not in spec.sources:
                    errors.append(f"{backend}: different graft representation has no recorded part variant")
                    invalid_evidence = True

        inspection = False
        infrastructure = causes & INFRA or ({cause} if cause in INFRA else set()) or ({raw} if raw in INFRA else set())
        if infrastructure:
            status, cause, admissible = "incomplete", (cause if cause in infrastructure else sorted(infrastructure)[0]), False
        elif realization is not None and realization.get("status") == "failed":
            status, cause, admissible = "failed", "asset_defect", False
        elif invalid_evidence:
            status, admissible = "incomplete", False
        elif (raw == "incomplete" and asset is not None and resolve_part is not None
              and not variant and not used and not part_changed and not measured.get("different")
              and _referenced_equality_gap(backend, items, report.get("checks", {}), raw_items, evidence, asset, physics)):
            status, cause, admissible, inspection = "incomplete", "coverage", True, True
        elif raw == DOCUMENTED_GAPS:
            native_checks = report.get("checks", {})
            evidence["documented_coverage"] = {"raw_status": raw, "checks": native_checks}
            admissible = (asset is not None and cause == "upstream_observation_unavailable"
                          and not variant.get("changed") and not part_changed and not measured.get("different")
                          and _documented_impedance_gap(backend, items, native_checks, raw_items, len(asset.ir.actuators)))
            status, cause, inspection = "incomplete", "coverage" if admissible else cause, admissible
        elif (asset is not None and asset.ir.loop_closures
              and not (key in variants and (measured.get("different") or variants[key]["changed"]))
              and not part_changed and not measured.get("different")
              and _certified_closed_chain(backend, raw, items, report.get("checks", {}), evidence, asset.ir)):
            from unienv_sim.assets._closed_chain_probe import TRANSIENT_CAUSE

            status, cause, admissible = "incomplete", TRANSIENT_CAUSE, True
        elif (cause in (None, "coverage") and _observation_gap(backend, raw, items, report.get("checks", {}))
              and _kit_sdf_pair_table_gap(backend, report, items, evidence, asset)
              and not variant.get("changed") and not part_changed and not measured.get("different")):
            status, cause, admissible, inspection = "incomplete", "coverage", True, True
        elif status in PASS:
            admissible = ((status != "passed_with_approximation" or bool(evidence))
                          and (not items or status == "passed_with_approximation" and witnessed and _geometry_only_items(items)
                               and cause != "asset_defect" and "asset_defect" not in causes))
        elif raw == "gave_up":
            admissible = False
            if report.get("give_up"):
                try:
                    give_up = validate_disposition(report, package)
                except ValueError as exc:
                    errors.append(f"{backend}: {exc}")
                else:
                    admissible = True
            # Older raw rows may inherit attempts from the digested triage
            # table, which already binds them to the backend by its key.
            elif report.get("package") != package:
                errors.append(f"{backend}: gave_up row must match the staged package id, version and digest")
            elif backend in RELEASE_BACKENDS:
                errors.append(f"{backend}: release backend gave_up requires an explicit disposition row")
            elif (raw_items or report.get("checks") or key is not None or measured or selections
                  or part_selections is not None or reported_realization):
                errors.append(f"{backend}: administrative gave_up row must not contain loaded measurements")
            else:
                give_up = authored.get("give_up")
                admissible = _give_up(give_up)
            if admissible:
                evidence["package"] = package
        else:
            admissible, cause = _nonpass(status, cause, items, evidence, report, authored, item_triage.get(backend, {}))
        if admissible and key in variants and (status in PASS or realization_route and status == "incomplete"):
            # A readback limit does not prevent proving that a checked,
            # equivalent supplied realization was exercised.
            exercised.add(key)
        notes = _inspection_notes(backend, report, items, raw_items) if inspection else []
        if notes:
            status, cause = "passed", None
        reason_recorded = _described(reason) or any(_described(item.get("detail")) for item in items)
        if physics_class == "nonrigid" and (raw in {"not_run", "unexplained"} or
                status in {"failed", "refused", "incomplete"} and (cause == "unexplained" or "unexplained" in causes
                                                                    or cause is None and status != "incomplete")) and not reason_recorded:
            errors.append(f"{backend}: non-rigid secondary row has no recorded reason")
        if raw not in PASS | INFRA | {DOCUMENTED_GAPS, "failed", "refused", "gave_up", "unexplained", "not_run", "incomplete"}:
            errors.append(f"{backend}: unknown or missing runner status {raw!r}")
        rows[backend] = _sanitize({"status": status, "rung": report.get("rung") or "loaded", "variant": key,
                                   "cause": cause or (None if status in PASS else "unexplained"), "evidence": evidence,
                                   "tracking": report.get("tracking") or authored.get("tracking"), "give_up": give_up,
                                   "admissible": admissible,
                                   **({"inspection_notes": notes} if notes else {})})
        if (physics_class == "rigid" or backend in RELEASE_BACKENDS) and not admissible:
            errors.append(f"{backend}: {status} ({rows[backend]['cause']}) is not admissible")
    if not has_release_pass(rows):
        errors.append("No backend passed loaded parity among MuJoCo and OvPhysX")
    if not missing:
        # Check all authored provenance statically; only selected simulator
        # routes can be required to show native evidence in this run.
        from unienv_sim.assets.source_selection import consumer_keys
        from unienv_sim.plugins import get_backend

        def keys(backends):
            return {key for backend in backends for key in consumer_keys(backend, 'physics', get_backend(backend).families)}

        expected_variants = set(spec.variants)
        if expected_variants:
            if set(selected) != set(BACKENDS):
                expected_variants.intersection_update(keys(selected))
            disposed = {b for b in RELEASE_BACKENDS
                        if (row := rows.get(b, {})).get("status") == "gave_up" and row["admissible"]}
            if disposed:
                # Waive only variants specific to a disposed route. A route
                # still scheduled on another backend still needs its proof.
                expected_variants.difference_update(keys(disposed) - keys(set(selected) - disposed))
        for key in expected_variants - exercised:
            errors.append(f"Variant {key!r} did not pass loaded parity")
    rows.update({backend: not_verified() for backend in BACKENDS if backend not in selected})
    return rows, errors
