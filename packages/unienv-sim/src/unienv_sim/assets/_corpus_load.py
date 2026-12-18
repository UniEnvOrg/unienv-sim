"""Native smoke-loads on the same exported files checked by the corpus."""

from time import monotonic

from ._usd_preimport import prepare_usd_import
from .convert import Diagnostic, native_exception


NATIVE_TARGETS = {"mjcf": "mujoco", "urdf+glb": "genesis", "usd": "usd"}


def run_load(path, state, *, backends=tuple(NATIVE_TARGETS.values())):
    _, exports = state
    diagnostics = []
    for (target, role), result in exports.items():
        backend = NATIVE_TARGETS.get(target)
        if backend not in backends:
            continue
        label = f"{target}/{role or 'both'}"
        started = monotonic()
        try:
            _LOADERS[backend](result.path)
        except Exception as exc:
            diagnostics.append(Diagnostic("error", "CORPUS_NATIVE_LOAD_FAILED", f"{label}: {backend}: {type(exc).__name__}: {exc}",
                                          str(path), element=label, target=target, role=role or "both", native=native_exception(backend, exc),
                                          hint="Load the generated file in the named native backend."))
        else:
            diagnostics.append(Diagnostic("info", "CORPUS_NATIVE_LOAD_PASSED", f"{label}: {backend} loaded in {monotonic()-started:.6f}s",
                                          str(path), element=label, hint="This checks native loading, not simulation behavior."))
    if not diagnostics:
        diagnostics.append(Diagnostic("warning", "CORPUS_NATIVE_LOAD_SKIPPED", "no exported targets matched the selected native loaders",
                                      str(path), hint="Generate MJCF, URDF+GLB, or USD for native loading."))
    return state, tuple(diagnostics)


def _mujoco(path):
    import mujoco

    mujoco.MjModel.from_xml_path(str(path))


def _genesis(path):
    import genesis as gs

    gs.init(backend=gs.cpu, logging_level="error")
    try:
        scene = gs.Scene(show_viewer=False)
        scene.add_entity(gs.morphs.URDF(file=str(path), fixed=True, merge_fixed_links=False))
        scene.build()
    finally:
        gs.destroy()


def _usd(path):
    prepare_usd_import()
    from pxr import Usd, UsdGeom, UsdPhysics

    stage = Usd.Stage.Open(str(path))
    if not stage or not stage.GetDefaultPrim():
        raise ValueError("USD stage or default prim is missing")
    if errors := stage.GetCompositionErrors():
        raise ValueError("; ".join(map(str, errors)))
    for prim in stage.Traverse(Usd.TraverseInstanceProxies()):
        if prim.HasAPI(UsdPhysics.RigidBodyAPI) and not prim.IsA(UsdGeom.Xformable):
            raise ValueError(f"{prim.GetPath()}: rigid body is not Xformable")
        if prim.IsA(UsdPhysics.Joint):
            joint = UsdPhysics.Joint(prim)
            for rel in (joint.GetBody0Rel(), joint.GetBody1Rel()):
                targets = rel.GetTargets()
                if len(targets) > 1 or any(not stage.GetPrimAtPath(p).IsA(UsdGeom.Xformable) for p in targets):
                    raise ValueError(f"{prim.GetPath()}: invalid body relationship {rel.GetName()}")
        if prim.HasAPI(UsdPhysics.CollisionAPI) and not prim.IsA(UsdGeom.Xformable):
            raise ValueError(f"{prim.GetPath()}: collider is not Xformable")


_LOADERS = {"mujoco": _mujoco, "genesis": _genesis, "usd": _usd}
