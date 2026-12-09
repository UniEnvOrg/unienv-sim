# Reference policy throughput (P5)

[Benchmark data](../backends/data/refpolicy-bench.json). The checked-in report
is pending the first uncontended measurement. These are throughput measurements,
not acceptance thresholds or evidence of task success. Use the reference-policy
conformance tests for the latter.

## Run the matrix

Run on Linux from a clean checkout, with the seven current interpreters in
`~/.config/unienv-sim/nightly.toml` (`[python]`) and the original retained
`unienv-sim-legacy-baseline` environment. Reserve the physical GPU for this run;
do not share it with renders, tests, or training. By default all seven backends
run at **1, 64, 1024 environments**, **500 control ticks**, **five repeats** per
policy and timing mode. The same matrix is run on legacy Genesis where there is
a real legacy policy. MuJoCo physics runs on CPU, so it is paired with a separate
**CPU** legacy baseline, never with GPU legacy numbers. Asset acquisition,
backend startup, compilation warm-up and environment/policy resets are outside
of the timed interval.

```bash
python scripts/benchmark_refpolicy.py --gpu 0 \
  --legacy-python "$HOME/micromamba/envs/unienv-sim-legacy-baseline/bin/python" \
  --out build/p5/refpolicy-bench.json --logs build/p5/cells
```

Use new output paths. Each cell has a fresh local process, a log and (if
successful) a JSON receipt. A timeout, resource cap, or observed competing CUDA
client records an `unmeasured` cell, with no substitute number. An over-cap
1024-environment cell is not extrapolated from smaller runs. The driver
checks CUDA occupancy but cannot reserve the GPU or detect all graphics clients;
exclusive scheduling is still required. Test the plumbing without GPU:

```bash
python scripts/benchmark_refpolicy.py --cpu --backend mujoco --envs 1 2 \
  --steps 12 --runs 2 --warmup 3 --out build/p5-smoke/report.json --logs build/p5-smoke/cells
```

The CPU smoke report is labeled separately. Review the complete GPU-matrix
report (which also includes the MuJoCo/CPU rows) before copying it to the data
path above. The current stack runs from checkout sources, with optional
`--uni-env-source` for an editable UniEnv dependency. The legacy child uses its
own interpreter and ordinary user site; bytecode writes are disabled, and the
current checkout overlay and `PYTHONPATH` are never applied to it. Keep the
legacy environment until the measured baseline has been archived.

## What is compared

- Both stacks use a fixed FR3 × Robotiq 2F-85 bench, headless with a 20 ms control
  tick and 2 ms physics substep. The current robot is the digest-pinned public
  release; legacy loads its own vendor asset. They are matched workloads, **not**
  identical models, solvers, or policy implementations. The current stack uses
  portable IK; the legacy stack uses its native controller. Legacy Genesis
  uses its unbatched path at N=1 and the batched path at larger sizes.
- **GoTo** advances the TCP 35 mm in world +X at the reset orientation.
  **PickPlace** moves a 40 mm, 64 g cube between fixed placements on the same
  table using each implementation's real policy. **OpenJoint** drives the P4
  drawer handle in the current stack. The legacy drawer example only reaches
  pregrasp with the gripper open, so legacy open-joint rows are
  `not_comparable`, with no speedup.
- **Policy** counts action generation and the transition update, holding the
  environment at the reset state. **Env + policy** counts the same work plus
  `env.step`, including observations. The driver does not stop the clock at
  terminal success/failure or insert resets in the loop: both modes run the
  full fixed horizon. End-state counts make terminal runs visible. For GPU
  rows the driver issues one explicit CUDA synchronization at the end of each
  timed repeat. MJX instead fences both final states and the final action,
  observation, and other environment outputs. Internal synchronizations
  inherent to a runtime or legacy policy remain part of the cost.
- Time is **µs per batched control tick**, not per environment. The JSON keeps
  raw repeats and medians. `vs_legacy.speedup` is legacy median divided by
  current median on the same device class, batch size and policy in the same
  matrix run; greater than one means the current path ran ticks faster. It
  does not mean it completed the task faster; check `final_states` next to
  every timing comparison. `--asset` overrides do not produce ratios. For
  PickPlace, `task_work: unequal` records that the current environment also
  runs relocation-task contact and dwell logic, while the legacy one is a
  bare fixture.

## Memory

Memory is measured in a separate untimed pass so polling does not affect the
latency numbers. The six samples are current process RSS and (where available)
NVML process VRAM via `nvidia-smi`, just after the reset and then at equal
control-tick intervals. `peak_delta_bytes` is the largest **observed** delta
relative to sample zero, not total footprint or an allocator high-water mark;
short spikes between samples may be missed. Missing counters are `null`.

`growth_bytes_per_step` is signed drift across the final three intervals.
`suspected_growth` means every one of those intervals grew and the total rise
was at least 2 MiB (RSS) or 3 MiB (VRAM). This distinguishes continued growth
from an early allocation followed by a plateau. Treat a reproducible growth
row, listed in `memory_findings`, as a bug to investigate, not a speed pass/fail gate. Report the backend,
policy, batch size, mode and raw samples, and confirm with a longer memory
probe before attributing it to a leak.
