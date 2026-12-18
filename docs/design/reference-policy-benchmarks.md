# Reference policy throughput (P5)

The [archived benchmark data](https://github.com/UniEnvOrg/unienv-sim/blob/8ca4f7c42ac37c904797b12c022144cb11a0fe56/docs/backends/data/refpolicy-bench.json) records **66 of 75
measurable cells** at 1, 64 and 1,024 environments, plus six legacy OpenJoint
rows marked not comparable. Each non-MJX backend completed all nine current
cells. These are throughput measurements, not acceptance thresholds or
evidence of task success. Use the reference-policy conformance tests for the
latter.

## Results at 1,024 environments

Values are median **policy / environment + policy milliseconds per batched
control tick**. The JSON contains all sizes, raw repeats, memory samples,
and speed ratios against legacy on the same device class.

| Backend | GoTo | PickPlace | OpenJoint |
| --- | ---: | ---: | ---: |
| Legacy Genesis (CPU) | 2.22 / 362.24 | 2.09 / 534.13 | — |
| MuJoCo (CPU) | 1.77 / 46.86 | 3.86 / 122.80 | 3.37 / 409.98 |
| Legacy Genesis (GPU) | 4.39 / 21.44 | 4.10 / 22.14 | — |
| MJWarp | 4.96 / 39.70 | 10.80 / 48.62 | 12.62 / 48.27 |
| Genesis | 5.49 / 55.40 | 10.44 / 61.46 | 9.33 / 56.69 |
| Isaac Lab (Kit) | 6.57 / 253.93 | 15.26 / 290.62 | 13.03 / 545.48 |
| Isaac Lab (Newton) | 4.79 / 90.57 | 10.88 / 113.60 | 8.81 / 257.28 |
| OvPhysX | 4.87 / 196.63 | 10.72 / 244.95 | 9.27 / 401.03 |
| MJX-Warp | Unmeasured | Unmeasured | Unmeasured |

At N=1,024, MuJoCo GoTo took **7.73× less env + policy time per tick** than
legacy Genesis on CPU. All measured current GPU backends took longer per
env + policy tick than legacy at that size. PickPlace is unequal task work:
legacy failed the fixture in all repeats, while the current policies
succeeded. Even on GoTo the controller and backend are different; these
numbers do not isolate simulator or policy speed.

Most of the MJX-Warp matrix did not return a full receipt: four attempts
hit the 30-minute deadline, one was stopped on GPU overlap, and four did
not start. A separate 20-tick PickPlace diagnostic at N=64 reached the
loop: the first env + policy tick took about 24 s including compilation,
and the next 19 averaged 1.10 s/tick. That is already too slow for the full
measurement budget if sustained. The GoTo N=1 diagnostic got into stepping
but segfaulted during a diagnostic stack dump; the fault is not attributed
to a specific component. Neither diagnostic substitutes for benchmark data.

The benchmark and recovery batches ran from clean commit `504c436c` with the
same fixture and per-cell timing settings. Recovery uses its own measured
legacy denominator; the JSON records the run for each ratio. The final report
keeps three superseded Kit receipts with observed graphics overlap and one
OvPhysX poll failure separate from their successful retries. Resumed runs
record whole-cell CPU load and sampled GPU client overlap in `cell_telemetry`.
None of the selected receipts had detected GPU0 overlap; polling cannot rule
out shorter overlaps.

## Run the matrix

Run on Linux from a clean checkout, with the seven current interpreters in
`~/.config/unienv-sim/nightly.toml` (`[python]`). Reserve the physical GPU for
this run; do not share it with renders, tests, or training. By default all
seven backends run at **1, 64, 1024 environments**, **500 control ticks** and
**five repeats** per policy and timing mode. MuJoCo physics runs on CPU.
Asset acquisition, backend startup, compilation warm-up and environment/policy
resets are outside of the timed interval. The historical legacy comparison
above is retained as evidence; the current runner no longer runs that stack.

```bash
python scripts/benchmark_refpolicy.py --gpu 0 \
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
  tick and a requested 2 ms physics substep. A null substep field means the
  wrapper did not report it. The current robot is the digest-pinned public
  release; legacy loads its own vendor asset. They are matched workloads, **not**
  identical models, solvers, or policy implementations. The current stack uses
  portable IK (PyRoki or NumPy DLS depending on the runtime; see
  `controller_solver`); the legacy stack uses its native controller. Legacy Genesis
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

The **MuJoCo CPU GoTo N=1,024** env + policy cell grew by 10,185 RSS bytes per
tick over its last 300 ticks. A separate 2,000-tick run showed 5,485 bytes per
tick over its final 1,200 ticks and 28.3 MiB total. A **20,000-tick follow-up**
(`859186ec7`, MuJoCo 4.1.0, JAX 0.12.1, glibc 2.39) found a plateau, not
evidence of a simulator leak. After 50 warm-up ticks and a reset, RSS rose
91.4 MiB by tick 15,600 and 91.5 MiB by tick 17,600. The OS then paged out
cold memory. RSS plus swap ended 92.1 MiB above reset, up just 0.8 MiB over
the final 4,000 ticks.

The growth came from **glibc arenas during batched PyRoki/JAX CPU IK**.
Of 91.7 MiB of additional arena space, 69.1 MiB was free at tick 20,000.
A single `malloc_trim(0)` then returned 157 MiB of RSS, including earlier
startup allocations. In a second run, live traced NumPy buffers were flat
from tick 400; Python allocations rose less than 8 KiB after tick 2,000.
At N=256 over 2,000 ticks, stepping alone, policy alone and observation
readback alone showed no RSS rise. Replaying just the compiled IK with
fixed inputs reproduced it (+18.6 MiB), as did a standalone JAX CPU solve.

Starting with `MALLOC_ARENA_MAX=2` reduced the first 2,400 ticks’ RSS rise
from 63.9 to 4.2 MiB at N=1,024, but raised the post-warm-up baseline from
2,545 to 2,864 MiB. Separate CPU timings (default → two arenas, ms per
batched tick) were 91.3 → 92.2 at N=256 and 270.8 → 270.3 at N=1,024. These
are medians of six 100-tick repeats per setting after warm-up, seed 0, not
new P5 matrix rows. Timing ranges overlapped at both sizes.

Kit OpenJoint also flagged RSS growth at N=1 (20,849 B/tick)
and N=1,024 (11,250 B/tick); those two findings still need longer confirmation.
No sampled VRAM series met the sustained-growth criterion.
