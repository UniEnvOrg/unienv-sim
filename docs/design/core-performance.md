# Core and asset performance pass

Compared `eb2e9e6` with `wp/core-perf` on the Linux Xeon Gold 6154 verification host,
Python 3.12, MuJoCo 4.0.1, with CPUs 18–25, one benchmark process at a time and
`CUDA_VISIBLE_DEVICES=''`. OpenBLAS/OMP/MKL used one thread; OpenUSD used two.
Timings below are wall-clock medians of five warm blocks except cold imports
(three fresh processes) and cold-cache USD exports (three two-export blocks).
The 1,500-tick reset comparison uses three repetitions of the reviewer workload.
Peak RSS is from `/usr/bin/time -v` for the same workload, rounded to MiB;
it is not a long-run retained-memory measurement. No GPU workload was used.

| Workload | Before → after | Peak RSS before → after |
|---|---:|---:|
| Cold `import unienv_sim` | 2,631 → 3.4 ms | 809 → 17 MiB |
| Cold scene/asset types and backend discovery | 2,536 → 245 ms | 809 → 44 MiB |
| Warm `backends()` | 14.22 → 1.03 ms | See combined workload below |
| Warm MuJoCo compose + freeze, 64 rows | 18.28 → 2.05 ms | 1,415 → 1,133 MiB (combined metadata, assets, reload and state cases) |
| Warm `Asset.load`, bundled arm / Menagerie FR3 | 32.88 → 2.51 / 35.92 → 8.49 ms | Same combined workload |
| MuJoCo warm reload, 1 / 1024 rows | 71.14 → 7.82 / 129.84 → 61.43 ms | Same combined workload |
| MuJoCo step + recording schema, 1 / 1024 rows | 0.165 → 0.035 / 2.40 → 0.69 ms | Same combined workload |
| MuJoCo cached `state()` mapping, 1 / 1024 rows | 0.19 → 0.49 / 0.19 → 0.51 µs | Same combined workload |
| Sparse camera cache, one RGB row of 64×640×480 | 22.86 → 0.16 ms | 867 → 817 MiB |
| Same camera case, previous image retained | 22.28 → 22.49 ms | 867 → 868 MiB |
| MuJoCo recorded step, 64 rows, 62 ticks | 80.84 → 4.59 ms | 1,375 → 1,097 MiB |
| Reference recorded step, 8 rows, 1,500 ticks | 16.66 → 0.92 ms | 938 → 944 MiB |
| Reference reset ending those 8 episodes | 310 → 194 ms (range 305–445 → 190–245 ms) | Same 8-row recording workload |
| Reference total incl. ending those 8 episodes | 28.83 → 7.53 s | Same 8-row recording workload |
| Reference viewer server update, 32 shown of 64 rows (opt-in instancing) | 5.16 → 0.84 ms | 951 → 949 MiB |
| CPU debug overlay, 32 lines at 112×80 / 320×240 | 473 → 11.0 / 313 → 29.8 ms | 809 → 944 / 811 → 945 MiB |
| NumPy FR3 pose IK, 1 / 64 / 512 rows | 14.5 → 17.6 / 29.5 → 22.2 / 112.0 → 44.0 ms | 884 → 884 MiB (combined) |
| FR3 cold derivative cache, USD artifact | 2,311 → 1,578 ms; 38.47 → 11.41 MB | 1,118 → 1,113 MiB |
| Loaded parity, serial MuJoCo arm/box/FR3 | 2 pass, 1 incomplete in both | 1,369 → 1,200 MiB |
| Split reference renderer, hosted RGB + depth, 1 row | 5.91 → 6.03 ms; 2 → 1 RPC | 817 → 817 MiB |

## Ownership and throughput tradeoffs

- Public state mappings no longer alias backend caches: deletion and injection
  are both isolated. Cached array leaves are not deep-copied. The recording
  schema now projects the backend's declared spaces without fetching native state.
- Sparse NumPy camera writes reuse storage only when no published view owns a
  weakly tracked lease. Held arrays and views take the conservative copy path.
  Dense results and row masks are unchanged. A raw integer pointer does not own
  storage and is not part of the snapshot contract.
- Recording stages up to 32 frames per row and budgets 64 MiB of frame payload
  across selected rows per recorder, capped at 8 MiB per row. Blocks are written
  and flushed during the episode in a hidden directory next to the output, not
  copied at completion. The tail and episode metadata are finalized before an
  atomic rename publishes the same HDF5/ReplayBuffer format. The next run reaps
  orphaned staging directories but leaves active recorders' data alone.
- CPU Warp tiling costs about 135 MiB of additional process RSS including the
  optional runtime, and first-use compilation can dominate a short session.
  Small draws, missing Warp and oversized tile lists use NumPy. Set
  `UNIENV_SIM_DISABLE_CPU_WARP_OVERLAY=1` to opt out. Viewer timings measure
  publication on the server, not network/display latency; individual handles
  remain the default. To reproduce the comparison, run `viewer` and `viewer reference`. The analytic
  IK Jacobian is most useful in batches; no N=1 speedup was established.
- Hosted split rendering can sync and draw in one ordered request. This saves
  one round trip but did not measurably improve the local Unix socket test;
  render time dominated. Existing native debug ordering remains separate.
- Decoded meshes have a byte-accounted per-export LRU, with oversize entries
  bypassing it. Direct USD export stays text. Generated cache stages use binary
  USD and still run the same reopen/validation step. Disk import cache dependency
  checks remain intact. Loaded parity now uses a fresh worker and, when hosted,
  a fresh simulator process for every asset/backend pair, even after failure.
  Isolation adds startup cost; it is intentional. FR3's one incomplete result is
  its already-reported dry-friction drive response below probe resolution.

## Reproduce

```bash
export CUDA_VISIBLE_DEVICES='' OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
export PXR_WORK_THREAD_LIMIT=2 MUJOCO_GL=osmesa PYOPENGL_PLATFORM=osmesa
systemd-run --user --scope -p MemoryMax=24G -p MemorySwapMax=0 \
  /usr/bin/time -v taskset -c 18-25 python scripts/benchmark_core.py metadata
```

Run the cases separately (`--help` lists them); use the same script with the
baseline package sources first on `PYTHONPATH` for comparisons. The overlay case
requires optional Warp for the new tiled path; the viewer needs Viser; the
recorder needs HDF5. For the hosted parity isolation smoke, run
`python -m unienv_sim assets parity --backends mujoco --host-env mujoco=ENV --device cpu
--samples 1 --source ABSOLUTE_ARM_PATH --source ABSOLUTE_BOX_PATH --out build/parity.json
--require-coverage` with the same checkout on the host's import path.
