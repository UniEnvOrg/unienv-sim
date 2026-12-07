# Collision-aware motion planning

`unienv_sim.planning.CuRoboPlanner` is an optional CUDA service for global trajectories and receding-horizon control. It is independent of the physics backend and does not replace the default end-effector controller or its PyRoki IK fallback. Open one planner for a built world and reuse it. It does not step the simulator or send commands on its own.

## Install and run

Use a dedicated environment for NVIDIA cuRobo **0.9.0**. This Linux/CUDA 13 setup installs Python 3.12.16, PyTorch 2.14.1+cu130, and the dependencies for verifying with MuJoCo, MuJoCo Warp, Genesis, and MJX. It assumes `micromamba`, a CUDA 13-compatible NVIDIA driver, and sibling checkouts of `UniEnvPy` and `XBArray`. Use the stable `unienv-sim` checkout for the editable installs so the environment keeps working after temporary Git worktrees are removed.

```sh
cd "$HOME/Documents/Projects/UniEnvDev/unienv-sim"
unset PYTHONPATH
export PYTHONNOUSERSITE=1
micromamba create -y -n unienv-sim-curobo --override-channels -c conda-forge \
  python=3.12.16 pip cxx-compiler
planner_python="$(micromamba run -n unienv-sim-curobo python -c 'import sys; print(sys.executable)')"

"$planner_python" -m pip install --index-url https://download.pytorch.org/whl/cu130 \
  'torch==2.14.1+cu130'
"$planner_python" -m pip install 'numpy==2.3.5' 'warp-lang==1.19.0' \
  'cuda-bindings==13.5.0' 'cuda-core[cu13]==1.3.1' \
  'nvidia-curobo[cu13] @ git+https://github.com/NVlabs/curobo.git@v0.9.0'
"$planner_python" -m pip install -e ../XBArray -e '../UniEnvPy[network]' \
  -e 'packages/unienv-sim[conformance]' -e 'packages/unienv-sim-mujoco[sim]' \
  -e 'packages/unienv-sim-mjwarp[sim]' -e 'packages/unienv-sim-genesis[sim]' \
  -e 'packages/unienv-sim-mjx[sim]' 'mujoco==4.0.1' 'genesis-world==1.4.6' 'jax[cuda13]==0.12.0.1'
"$planner_python" -m pip check
```

Use `HostConfig(interpreter=...)` as `host=` with the absolute `planner_python` path to run the planner in a separate process. You can also run `"$planner_python" -m unienv_sim host curobo` and pass the printed endpoint to `host=`. Use the same UniEnv Sim release on both sides. As with [simulator hosting](remote-hosting.md), the server is for trusted clients. No filesystem paths to simulator assets are sent; the client sends a portable kinematics and collision bundle once, then a batch of goals, joint states and obstacle poses per request.

```python
from unienv_sim.planning import CuRoboPlanner

# Build/reset the environment first. targets is [N, 7], with xyz and wxyz.
with CuRoboPlanner(world, "arm", "tool", device="cuda:0") as planner:
    trajectory = planner.plan(targets, frame="world")
    # Choose how to handle failure before commanding any row.
    if trajectory.success.all():
        for i in range(trajectory.position.shape[1]):
            position = trajectory.position[range(world.batch_size),
                                           (trajectory.length - 1).clip(max=i)]
            env.step(position)  # if this env expects canonical absolute joint position targets
```

## Goals and action metadata

- `plan(goal, frame="world")`: global collision-aware planning for xyz in metres and a unit wxyz quaternion. `frame="base"` uses each robot's base; `frame="joint"` accepts canonical joint positions. A single goal broadcasts across rows.
- `mpc(goal, frame=...)`: local receding-horizon control. Execute the returned next command and replan against the measured state. Success means a feasible horizon, not that the goal was reached. This is not a replacement for a global detour around an obstacle; use `plan()` to get waypoints when needed. Call `reset_mpc()` when resetting an episode to clear warm-start history. Recreate the service after a **full world reload**.
- `JointTrajectory.position` is a NumPy `float32` array `[environment, time, joint]`. `length` gives the number of valid samples in each row; `success=False` has length zero. Padding is NaN and must not be applied to actuators. Samples use `world.scene.control_dt`. The metadata declares `control="joint"`, `target="position"`, `mode="absolute"`, `normalized=False`, `names`, `units` (`rad` or `m`), axes, sample period, planner method, and input goal frame. Use a position [`ActuatorTargetNode`](eef-control.md) with a one-to-one mapping in the canonical joint order, or map explicitly before commanding. Simulator joint naming is not used for the transport.

## Collision scope

The service generates a kinematics-only URDF and collision sphere YAML from the selected physics IR. Positions and quaternion conventions match the simulator. Link spheres conservatively cover each primitive or mesh bounding box, so a narrow path that is feasible with the original geometry may be rejected. The obstacle model uses analytic boxes, capsules (including spheres), cylinders, convex mesh hulls and bounded slabs for planes (1 km extent on infinite axes and 1 m thickness). It updates poses from sampled simulator state on every request. This is a snapshot, not a prediction of future obstacles or other robots; execution and real-time safety checks remain the caller's responsibility.

Supported robots have a fixed base and finite position and speed limits on scalar revolute or prismatic joints. `tool` can be a link or a named IR frame. cuRobo 0.9.0 requires at least one non-excluded pair of robot collision links. Floating bases, loop/coupled or multi-DOF joints, object slots, deformables, simulator-specific convex decompositions and per-row collision scaling are rejected. Backend-private colliders, collision masks or modifications that do not exist in the IR are not included. High-level plans are not guarantees of dynamic feasibility in hardware or another simulator.

## Verify the installation

From the same checkout and shell, run the conformance cases first in-process, then with a separate cuRobo host. Run each physics backend in a fresh test process. This isolates their CUDA runtimes and avoids cross-backend CUDA graph capture failures. `UNIENV_CUROBO_PYTHON` tells the conformance tests which interpreter to use for the host; it does not change the test runner's interpreter.

```sh
mkdir -p build
export CUDA_VISIBLE_DEVICES=0 MUJOCO_GL=egl
export XLA_PYTHON_CLIENT_PREALLOCATE=false TORCHINDUCTOR_COMPILE_THREADS=1
unset UNIENV_CUROBO_PYTHON
for backend in mujoco mjwarp genesis mjx; do
  "$planner_python" -m pytest --pyargs unienv_sim.conformance \
    --backend "$backend" --curobo -k curobo --report "build/persistent-curobo-$backend.json" || break
done
UNIENV_CUROBO_PYTHON="$planner_python" "$planner_python" -m pytest --pyargs unienv_sim.conformance \
  --backend mujoco --curobo -k curobo --report build/persistent-curobo-hosted.json
```

The cases execute the generated servo targets and check collisions, target errors, and joint limits in physics. `scripts/benchmark_planning.py` prints warm-request latency by batch size.

### Verified operating range

The global trajectory check moves a batched two-axis robot around a box in physics, then moves the box in only one environment and verifies that the same joint goal is blocked in one row and reachable in the other. The MPC check is separate: it tracks a small joint displacement using a low-speed position servo. It does not establish fast tracking with a position-only actuator; tune and verify the inner-loop controller (including velocity feed-forward when appropriate) before running MPC at the full control rate. Use the service result's failure flag and have a fallback for infeasible commands.
