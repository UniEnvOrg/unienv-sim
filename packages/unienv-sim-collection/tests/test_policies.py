import ast
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from unienv_interface.backends import NumpyComputeBackend
from unienv_interface.space import BoxSpace, DictSpace
from unienv_sim.scene.spec import Pose
from unienv_sim.state.kinematics import compose_pose
from unienv_sim_collection import policies
from unienv_sim_collection.policies import (
    FAILURE,
    ActionMap,
    Check,
    Combined,
    EntryTCP,
    Fn,
    Graph,
    GraspTable,
    Hold,
    ObsMap,
    RefFuncPolicy,
    RefPolicy,
    Slot,
    compile_graph,
    goto,
    grasp,
    move_object,
    repeat,
    tabletop_cost,
    tabletop_filter,
)


@pytest.fixture(params=("numpy", "torch", "jax"))
def engine(request):
    if request.param == "torch":
        pytest.importorskip("torch")
        from unienv_interface.backends.pytorch import PyTorchComputeBackend
        return PyTorchComputeBackend, lambda f: f
    if request.param == "jax":
        jax = pytest.importorskip("jax")
        from unienv_interface.backends.jax import JaxComputeBackend
        return JaxComputeBackend, jax.jit
    return NumpyComputeBackend, lambda f: f


def box(xp, *shape, **meta):
    return BoxSpace(xp, -np.inf, np.inf, xp.float32, shape=(3, *shape), metadata=meta)


def eef(xp, mode="absolute", frame="world", rotation="quat_wxyz", *, links=("tcp",), grip=()):
    return box(xp, len(links) * (7 if rotation == "quat_wxyz" else 6) + len(grip), control="eef_pose", mode=mode,
               frame=frame, rotation=rotation, links=list(links), gripper_joints=list(grip),
               gripper_mode="absolute" if grip else None)


def pose(xp, xs, angle=0.):
    return xp.asarray([[x, 0., 0., np.cos(angle / 2), 0., 0., np.sin(angle / 2)] for x in xs], dtype=xp.float32)



@pytest.fixture
def jaw_program(engine):
    xp, jit = engine
    space = DictSpace(xp, {"tcp": box(xp, 7), "obj": box(xp, 7), "pad_force": box(xp, 2, 3)})
    action = DictSpace(xp, {"arm": eef(xp), "grip": box(xp, 1, control="gripper", mode="absolute", normalized=True)})

    def bind(graph):
        return RefFuncPolicy(graph, ObsMap(tcp={"arm": "tcp"}), ActionMap({"arm": ("arm",)}, {"grip": "arm"}),
                             observation_space=space, action_space=action, batch_size=3)

    obs = dict(tcp=pose(xp, (0, 0, 0)), obj=pose(xp, (0, 0, 0)), pad_force=xp.zeros((3, 2, 3), dtype=xp.float32))
    values = xp.asarray([[[0, 0, 0, 0, 0, -1, 0, 1, 0, .02, 1],
                          [.1, 0, 0, 0, 0, -1, 0, 1, 0, .02, 1]]], dtype=xp.float32)
    quats = xp.asarray([[[1, 0, 0, 0], [1, 0, 0, 0]]], dtype=xp.float32)
    table = GraspTable(values, xp.asarray([2], dtype=xp.default_index_dtype), quats)
    return xp, jit, bind, obs, table


def test_grasp_rank_masks_batched_scorer_inputs(jaw_program):
    xp, _, bind, obs, table = jaw_program
    aabb = xp.asarray([[[-.02, -.02, -.02], [.02, .02, .02]],
                       [[.08, -.02, -.02], [.12, .02, .02]],
                       [[-.02, -.02, -.02], [.02, .02, .02]]], dtype=xp.float32)
    gripper = SimpleNamespace(open=-1., close=1., width=.08, depth=.03, finger_width=.02, finger_thickness=.004)
    filt = tabletop_filter(gripper, table_z=xp.asarray([-.05, -.06, -.07], dtype=xp.float32))
    ref = bind(grasp("obj", table, gripper=gripper, pad_force="pad_force", cost=tabletop_cost(aabb), filter=filt))
    state = ref.initial(None, obs)
    full_rank = np.array([[0, 1, -1, -1], [1, 0, -1, -1], [0, 1, -1, -1]])
    np.testing.assert_array_equal(xp.to_numpy(state["rank"]), full_rank)
    stale = dict(state, rank=xp.zeros_like(state["rank"]))
    for observation in (obs, {k: v[1:2] for k, v in obs.items()}):
        result = ref.reset(stale, None, observation, mask=[False, True, False])
        np.testing.assert_array_equal(xp.to_numpy(result["rank"]), [np.zeros(4), full_rank[1], np.zeros(4)])


def test_grasp_rejects_nonfinite_pad_force(jaw_program):
    xp, jit, bind, obs, table = jaw_program
    ref = bind(grasp("obj", table, gripper=SimpleNamespace(open=-1., close=1.), pad_force="pad_force",
                     open_seconds=.01, close_seconds=.01, check_seconds=.1))
    state = ref.initial(None, obs)
    tick = jit(ref.observe_transition)
    for z in (0., .075, 0., 0.):
        tcp = obs["tcp"] + xp.asarray([0., 0., z, 0., 0., 0., 0.], dtype=xp.float32)
        state = tick(state, None, dict(obs, tcp=tcp), .02)
    np.testing.assert_array_equal(xp.to_numpy(state["phase"]), [4, 4, 4])
    force = xp.asarray([[[np.inf, 0, 0], [np.inf, 0, 0]],
                        [[.3, 0, 0], [0, .3, 0]],
                        [[.3, 0, 0], [0, np.nan, 0]]], dtype=xp.float32)
    state = tick(state, None, dict(obs, pad_force=force), .02)
    np.testing.assert_array_equal(xp.to_numpy(ref.status(state)["success"]), [False, True, False])


def test_grasp_rerank_falls_back_to_side_after_top_down_miss(jaw_program):
    xp, _, bind, obs, table = jaw_program
    # The only other candidate approaches horizontally. Its orientation is
    # irrelevant to the selection check; the preference uses the approach axis.
    values = xp.at(table.values)[0, 1, 3:6].set(xp.asarray([1., 0., 0.], dtype=xp.float32), copy=True)
    table = GraspTable(values, table.counts, table.quaternion)
    gripper = SimpleNamespace(open=-1., close=1.)
    ref = bind(grasp("obj", table, gripper=gripper, pad_force="pad_force",
                     open_seconds=.01, close_seconds=.01, check_seconds=.02, rerank_on_retry=True,
                     filter=tabletop_filter(gripper, prefer_top_down=True)))
    state = ref.initial(None, obs)
    np.testing.assert_array_equal(xp.to_numpy(state["rank"]), [[0, -1, -1, -1]] * 3)
    for z in (0., .075, 0., 0.):
        tcp = obs["tcp"] + xp.asarray([0., 0., z, 0., 0., 0., 0.], dtype=xp.float32)
        state = ref.observe_transition(state, None, dict(obs, tcp=tcp), .02)
    # Only row 1 grasps successfully. The two misses must see the sideways
    # fallback while row 1 keeps its original saved rank.
    force = xp.asarray([[[0., 0., 0.]] * 2, [[.3, 0., 0.]] * 2, [[0., 0., 0.]] * 2], dtype=xp.float32)
    state = ref.observe_transition(state, None, dict(obs, pad_force=force), .02)
    np.testing.assert_array_equal(xp.to_numpy(state["candidate"]), [1, 0, 1])
    np.testing.assert_array_equal(xp.to_numpy(state["retry"]), [1, 0, 1])
    np.testing.assert_array_equal(xp.to_numpy(ref.status(state)["failure"]), [False, False, False])


def test_grasp_retry_home_is_per_row_and_waits_for_measured_joints(jaw_program):
    xp, jit, _, obs, table = jaw_program
    graph = grasp("obj", table, gripper=SimpleNamespace(open=-1., close=1.), pad_force="pad_force",
                  open_seconds=.01, close_seconds=.01, check_seconds=.02, retry_home=True, joint_pos="q")
    layout = {"other": (0, 1, 0, 1), "wrist": (1, 1, 1, 1)}
    space = DictSpace(xp, {"tcp": box(xp, 7), "obj": box(xp, 7), "pad_force": box(xp, 2, 3),
                           "q": box(xp, 2, joint_slices=layout)})
    action = DictSpace(xp, {"arm": box(xp, 8, control="eef_pose", mode="absolute", frame="world",
                                       rotation="quat_wxyz", links=("tcp",), home_joints={"wrist": .5}),
                            "grip": box(xp, 1, control="gripper", mode="absolute", normalized=True)})
    def bind(action_space):
        return RefFuncPolicy(graph, ObsMap(tcp={"arm": "tcp"}), ActionMap({"arm": ("arm",)}, {"grip": "arm"}),
                             observation_space=space, action_space=action_space, batch_size=3)

    with pytest.raises(ValueError, match="home_joint_speed"):
        bind(DictSpace(xp, {"arm": eef(xp), "grip": action["grip"]}))
    ref = bind(action)
    obs = dict(obs, q=xp.zeros((3, 2), dtype=xp.float32))
    state = jit(ref.initial)(None, obs)
    tick, emit = jit(ref.observe_transition), jit(ref.get_action)
    for z in (0., .075, 0., 0.):
        tcp = obs["tcp"] + xp.asarray([0., 0., z, 0., 0., 0., 0.], dtype=xp.float32)
        state = tick(state, None, dict(obs, tcp=tcp), .02)
    force = xp.asarray([[[0., 0., 0.]] * 2, [[.3, 0., 0.]] * 2, [[0., 0., 0.]] * 2], dtype=xp.float32)
    state = tick(state, None, dict(obs, pad_force=force), .02)
    state = tick(state, None, obs, .02)  # reopen
    state = tick(state, None, dict(obs, tcp=obs["tcp"] + xp.asarray([0., 0., .075, 0., 0., 0., 0.], dtype=xp.float32)), .02)
    _, command = emit(state)
    np.testing.assert_array_equal(xp.to_numpy(command["arm"])[:, -1], [1, 0, 1])
    np.testing.assert_array_equal(xp.to_numpy(command["grip"])[:, 0], [-1, 1, -1])
    # Only the named wrist coordinate can complete recovery. The other
    # observation column having that value must not release the home lane.
    joints = xp.asarray([[99., .5], [0., 0.], [.5, 0.]], dtype=xp.float32)
    state = tick(state, command, dict(obs, q=joints), .02)
    _, command = emit(state)
    np.testing.assert_array_equal(xp.to_numpy(command["arm"])[:, -1], [0, 0, 1])
    np.testing.assert_array_equal(xp.to_numpy(state["retry"]), [1, 0, 1])
    np.testing.assert_array_equal(xp.to_numpy(state["candidate"]), [1, 0, 1])


def test_repeat_holds_last_unobserved_gripper_command(jaw_program):
    xp, jit, bind, obs, _ = jaw_program
    graph = repeat({"arm": obs["tcp"], "grip": [1.]}, duration=.01).then(Graph((Hold("hold", .2),)))
    ref = bind(graph)
    state = ref.initial(None, obs)
    _, action = ref.get_action(state)
    np.testing.assert_array_equal(xp.to_numpy(action["grip"]), np.ones((3, 1)))
    state = jit(ref.observe_transition)(state, action, obs, .02)
    _, action = ref.get_action(state)
    np.testing.assert_array_equal(xp.to_numpy(action["grip"]), np.ones((3, 1)))

def test_row_divergence_recovery_settle_and_mask(engine):
    xp, jit = engine
    move = goto(Slot("goal"), pos_tol=.001, settle=.19, timeout=.39)
    verify = Graph((Check("verify", lambda xp, obs, st: obs["goal"][:, 0] > 0, timeout=.19),),
                   on_failure={"verify": FAILURE})
    fallback = goto(EntryTCP(), name="recover", offset=Pose((0.02, 0., 0.)))
    graph = move.then(verify)
    graph = Graph((*graph.phases, *fallback.phases), graph.on_success, {"goto": fallback.initial})
    obs_space = DictSpace(xp, {k: box(xp, 7) for k in ("tcp", "goal")})
    ref = RefFuncPolicy(compile_graph(graph, xp=xp), ObsMap(tcp={"arm": "tcp"}, slots={"goal": "goal"}),
                        observation_space=obs_space, action_space=eef(xp), batch_size=3)
    initial, reset, tick, status = map(jit, (ref.initial, ref.reset, ref.observe_transition, ref.status))
    o = dict(tcp=pose(xp, (0., 0., 0.)), goal=pose(xp, (1., -1., 7.)))
    s = initial(None, o)
    observed = dict(o, tcp=pose(xp, (1., -1., 0.)))
    for _ in range(4):
        s = tick(s, None, observed, .1)
    result = status(s)
    np.testing.assert_array_equal(xp.to_numpy(result["success"]), [True, False, False])
    np.testing.assert_array_equal(xp.to_numpy(result["failure"]), [False, True, False])
    np.testing.assert_array_equal(xp.to_numpy(result["timeout"]), [False, True, False])
    _, action = jit(ref.get_action)(s)
    # Recovery starts at the measured TCP instead of holding the failed phase's stale lead.
    np.testing.assert_allclose(xp.to_numpy(action)[:, 0], [1, -1, 0])
    changed = dict(tcp=pose(xp, (9., 8., 6.)), goal=pose(xp, (6., 5., 4.)))
    r = reset(s, None, changed, mask=xp.asarray([False, True, False]))
    fresh = initial(None, changed)
    for key in s:
        np.testing.assert_array_equal(xp.to_numpy(s[key])[[0, 2]], xp.to_numpy(r[key])[[0, 2]])
        np.testing.assert_array_equal(xp.to_numpy(fresh[key])[1], xp.to_numpy(r[key])[1])
    r = tick(r, None, observed, .1)
    _, action = jit(ref.get_action)(r)
    np.testing.assert_allclose(xp.to_numpy(action)[2, 0], .02, atol=1e-6)


@pytest.mark.parametrize("mode,frame,rotation", [("absolute", "base", "quat_wxyz"),
                                                ("delta", "base", "axis_angle"),
                                                ("absolute", "world", "axis_angle"),
                                                ("delta", "world", "quat_wxyz")])
def test_controller_conventions_and_motion_limits(engine, mode, frame, rotation):
    xp, jit = engine
    # Base translated by one metre and rotated around world z. The world x command becomes -y in base.
    base = pose(xp, (1., 1., 1.), np.pi / 2)
    local = pose(xp, (0., 0., 0.))
    assert np.allclose(xp.to_numpy(compose_pose(base, local, xp)), xp.to_numpy(base))
    obs = dict(base=base, tcp=dict(position=local[:, None, :3], orientation=local[:, None, 3:]),
               grip=xp.zeros((3, 2), dtype=xp.float32))
    space = DictSpace(xp, dict(base=box(xp, 7), grip=box(xp, 2), tcp=DictSpace(xp, {
        "position": box(xp, 1, 3, frame="base"), "orientation": box(xp, 1, 4, frame="base")})))
    # Linear command ramps to .05 m, then is leashed to .03; angular command is leashed to .05 rad.
    goal = (2., 0., 0., 0., 0., 0., 1.)
    ref = RefFuncPolicy(goto(goal, max_lin=1., max_ang=2., ramp=.2, leash_lin=.03, leash_ang=.05,
                             gripper=(.1, .2)), ObsMap(tcp={"arm": "tcp"}, base={"arm": "base"},
                                                        gripper={"arm": "grip"}),
                        observation_space=space, action_space=eef(xp, mode, frame, rotation, grip=("l", "r")),
                        batch_size=3)
    s = jit(ref.initial)(None, obs)
    s = jit(ref.observe_transition)(s, None, obs, .1)
    _, action = jit(ref.get_action)(s)
    a = xp.to_numpy(action)[0]
    xyz = (0, -.03, 0) if frame == "base" else ((.03, 0, 0) if mode == "delta" else (1.03, 0, 0))
    theta = np.pi / 2 + .05 if mode == "absolute" and frame == "world" else .05
    rot = (0., 0., theta) if rotation == "axis_angle" else (np.cos(theta / 2), 0., 0., np.sin(theta / 2))
    np.testing.assert_allclose(a, (*xyz, *rot, .1, .2), atol=5e-7)


def test_carry_captures_grasp_and_receives_live_goal(engine):
    xp, jit = engine
    graph = Graph((Hold("settle", .1),)).then(move_object(Fn(lambda xp, obs, st: obs["goal"]), "obj"))
    ref = RefFuncPolicy(graph, ObsMap(tcp={"arm": "tcp"}),
                        observation_space=DictSpace(xp, {k: box(xp, 7) for k in ("tcp", "obj", "goal")}),
                        action_space=eef(xp), batch_size=3)
    o = dict(tcp=pose(xp, (0., 1., 2.)), obj=pose(xp, (0., 0., 0.)), goal=pose(xp, (3., 3., 3.)))
    s = jit(ref.initial)(None, o)
    tick = jit(ref.observe_transition)
    s = tick(s, None, dict(o, obj=pose(xp, (0., .5, 1.))), .1)
    s = tick(s, None, dict(o, obj=pose(xp, (2., 2., 2.)), goal=pose(xp, (4., 4., 4.), np.pi / 2)), .1)
    _, a = jit(ref.get_action)(s)
    np.testing.assert_allclose(xp.to_numpy(a)[:, :3], [[4, 0, 0], [4, .5, 0], [4, 1, 0]], atol=1e-6)


def test_repeat_combined_and_namespaced_graphs(engine):
    xp, jit = engine
    space = DictSpace(xp, {})

    def program(graph):
        return RefFuncPolicy(graph, ObsMap(), observation_space=space, action_space=box(xp, 1), batch_size=3)

    fast = program(repeat([1.], name="one", duration=.1).then(repeat([2.], duration=.2).embed("next"), via="one"))
    slow = program(repeat([[3.], [4.], [5.]], duration=.4))
    pair = Combined({"l": fast, "r": slow})
    s = jit(pair.initial)(None, {})
    act, tick, status = map(jit, (pair.get_action, pair.observe_transition, pair.status))
    for i in range(7):
        _, a = act(s)
        np.testing.assert_allclose(xp.to_numpy(a["l"])[:, 0], 1. if not i else 2.)
        np.testing.assert_allclose(xp.to_numpy(a["r"])[:, 0], [3, 4, 5])
        assert bool(xp.to_numpy(status(s)["success"]).all()) == (i >= 4)
        s = tick(s, a, {}, .1)


def test_nested_multilink_controller_holds_unselected_arm(engine):
    xp, jit = engine
    graph = goto((1., 0., 0., 1., 0., 0., 0.), arm="right")
    ref = RefFuncPolicy(graph, ObsMap(tcp={"left": "left", "right": "right"}),
                        ActionMap({("commands", "eef"): ("left", "right")}),
                        observation_space=DictSpace(xp, {k: box(xp, 7) for k in ("left", "right")}),
                        action_space=DictSpace(xp, {"commands": DictSpace(xp, {"eef": eef(xp, links=("L", "R"))})}),
                        batch_size=3)
    obs = dict(left=pose(xp, (4., 5., 6.)), right=pose(xp, (0., 0., 0.)))
    s = jit(ref.observe_transition)(jit(ref.initial)(None, obs), None, obs, .1)
    _, a = jit(ref.get_action)(s)
    np.testing.assert_allclose(xp.to_numpy(a["commands"]["eef"])[:, [0, 7]], [[4, 1], [5, 1], [6, 1]])


def test_remote_policy_masked_reset():
    from unienv_interface.remote import RemoteClient, RemotePolicy, RemoteServer

    xp = NumpyComputeBackend
    prog = RefFuncPolicy(goto((1., 0., 0., 1., 0., 0., 0.)), ObsMap(tcp={"arm": "tcp"}),
                         observation_space=DictSpace(xp, {"tcp": box(xp, 7)}), action_space=eef(xp), batch_size=3)
    with RemoteServer() as server:
        server.register("goto", RefPolicy(prog))
        with RemoteClient.connect(server.listen()) as client:
            remote = client.policy("goto")
            assert isinstance(remote, RemotePolicy) and remote.batch_size == 3
            obs = {"tcp": pose(xp, (0., .2, .3))}
            remote.reset(None, obs)
            np.testing.assert_array_equal(remote.get_action(), obs["tcp"])
            remote.observe_transition(remote.get_action(), obs, .1)
            remote.reset(None, {"tcp": pose(xp, (5., 6., 7.))}, mask=np.array([False, True, False]))
            np.testing.assert_array_equal(remote.get_action()[:, 0], [1, 6, 1])

            # The diagnostic uses calibration passed by the caller, not a world or render handle.
            rgb = np.zeros((3, 96, 96, 3), np.uint8)
            kwargs = dict(camera_pose=pose(xp, (0., 0., 0.)) - [0, 0, 2, 0, 0, 0, 0],
                          intrinsics=(70., 70., 48., 48.), scale=.4, depth=np.full((3, 96, 96), np.inf, np.float32))
            overlay = remote.visualize_action(rgb, obs, remote.get_action(), **kwargs)
            assert not rgb.any() and overlay[[0, 2]].any()


def test_no_policy_implementation_imports_simulator_or_backend_packages():
    # The policy layer may use portable pose/diagnostic helpers and UniEnv interfaces.
    permitted = {"unienv_interface.policy", "unienv_interface.space", "unienv_sim.scene.spec",
                 "unienv_sim.state.kinematics", "unienv_sim.viz.api", "unienv_sim.viz.overlay",
                 "unienv_sim.controllers.ik_model", "unienv_sim.assets.ir", "unienv_sim", "xbarray.numpy"}
    stdlib = {"__future__", "collections", "collections.abc", "dataclasses", "hashlib", "json", "math", "types", "typing"}
    host_only = {"geometry.py": {"numpy", "trimesh", "unienv_sim.assets._kinematics",
                                 "unienv_sim.assets.exporters._mesh"},
                 "_identity.py": {"os.path", "pathlib", "unienv_sim.assets._resources", "unienv_sim.assets._stat_cache",
                                  "unienv_sim.assets.manifest", "unienv_sim.assets.asset"},
                 "cache.py": {"numpy", "pathlib", "weakref", "unienv_sim.assets.cache_store",
                              "unienv_sim.assets._resources", "unienv_sim.assets._stat_cache", "unienv_sim.assets.manifest",
                              "xbarray.transformations.rotation_conversions.base"}}
    for path in Path(policies.__file__).parent.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and not node.level:
                names = [node.module]
            else:
                if isinstance(node, ast.Attribute) and node.attr.startswith("backend"):
                    receiver = node.value
                    assert not ((isinstance(receiver, ast.Name) and receiver.id == "world") or
                                (isinstance(receiver, ast.Attribute) and receiver.attr == "world")), (path, node.lineno)
                continue
            if isinstance(node, ast.ImportFrom) and node.module == "xbarray":
                assert {alias.name for alias in node.names} <= {"ComputeBackend", "get_backend_from_tensor"}
                continue
            allowed = host_only.get(path.name, set()) if path.parent.name == "grasp_providers" else set()
            assert all(name in permitted | stdlib | allowed for name in names), (path, node.lineno, names)
