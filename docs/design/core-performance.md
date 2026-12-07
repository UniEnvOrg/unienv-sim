# Core and asset performance pass

Compared `eb2e9e6` with `wp/core-perf` on the Linux Xeon Gold 6154 verification host,
Python 3.12, MuJoCo 4.0.1, with CPUs 18–25, one benchmark process at a time and
`CUDA_VISIBLE_DEVICES=''`. OpenBLAS/OMP/MKL used one thread; OpenUSD used two.
Timings below are wall-clock medians of five warm blocks except cold imports
(three fresh processes) and cold-cache USD exports (three two-export blocks).
Peak RSS is from `/usr/bin/time -v` for the same workload, rounded to MiB;
it is not a long-run retained-memory measurement. No GPU workload was used.

| Workload | Before → after | Peak RSS before → after |
|---|---:|---:|
| Cold `import unienv_sim` | 2,631 → 3.4 ms | 809 → 17 MiB |
| Cold scene/asset types and backend discovery | 2,536 → 245 ms | 809 → 44 MiB |
| Warm `backends()` | 14.22 → 0.64 ms | See combined workload below |
| Warm MuJoCo compose + freeze, 64 rows | 18.28 → 1.42 ms | 1,415 → 1,203 MiB (combined metadata, assets, reload and state cases) |
| Warm `Asset.load`, bundled arm / Menagerie FR3 | 32.88 → 2.31 / 35.92 → 8.47 ms | Same combined workload |
| MuJoCo warm reload, 1 / 1024 rows | 71.14 → 7.36 / 129.84 → 80.05 ms | Same combined workload |
| MuJoCo step + recording schema, 1 / 1024 rows | 0.165 → 0.033 / 2.40 → 0.99 ms | Same combined workload |
| MuJoCo cached `state()` mapping, 1 / 1024 rows | 0.19 → 0.49 / 0.19 → 0.51 µs | Same combined workload |
| Sparse camera cache, one RGB row of 64×640×480 | 22.86 → 0.15 ms | 867 → 816 MiB |
| Same camera case, previous image retained | 22.28 → 22.48 ms | 867 → 867 MiB |
| MuJoCo recorded step, 1 / 8 / 64 rows | 1.63 → 0.54 / 9.69 → 1.31 / 80.84 → 4.44 ms | 917 → 919 / 970 → 919 / 1,375 → 930 MiB |
| Reference recorded step, 64 rows | 71.77 → 2.74 ms | 1,356 → 918 MiB |
| Reference viewer server update, 32 shown of 64 rows | 5.16 → 0.84 ms | 951 → 949 MiB |
| CPU debug overlay, 32 lines at 112×80 / 320×240 | 473 → 11.0 / 313 → 29.8 ms | 809 → 944 / 811 → 945 MiB |
| NumPy FR3 pose IK, 1 / 64 / 512 rows | 14.5 → 17.6 / 29.5 → 22.2 / 112.0 → 44.0 ms | 884 → 884 MiB (combined) |
| FR3 cold derivative cache, USD artifact | 2,311 → 1,578 ms; 38.47 → 11.41 MB | 1,118 → 1,113 MiB |
| Loaded parity, serial MuJoCo arm/box/FR3 | 2 pass, 1 incomplete in both | 1,369 → 1,200 MiB |
| Split reference renderer, hosted RGB + depth, 1 row | 5.91 → 6.03 ms; 2 → 1 RPC | 817 → 817 MiB |

## Ownership and throughput tradeoffs

- Public state mappings no longer alias backend caches: deletion and injection
  are both isolated. Cached array leaves are not deep-copied. The recording
  schema now projects the backend's declared spaces without fetching native state.
- Sparse NumPy camera writes reuse an owning array on CPython only when no
  previous strong consumer references its storage. Held arrays and views take
  the conservative copy path. Dense results and row masks are unchanged.
- Recording stages up to 32 frames per row and budgets 64 MiB of frame payload
  across selected rows per recorder, capped at 8 MiB per row. Over-budget blocks
  are spooled locally; Python object overhead and transient buffers are separate.
  Completed episodes keep the same HDF5/ReplayBuffer format. The I/O moves to
  block spills and publication: in the 62-tick 64-row MuJoCo probe `close()` rose
  from 1.54 to 2.21 s, but the step-plus-finalization total fell from approximately
  6.56 to 2.48 s. This is not asynchronous episode publication.
- CPU Warp tiling costs about 135 MiB of additional process RSS including the
  optional runtime, and first-use compilation can dominate a short session.
  Small draws, missing Warp and oversized tile lists use NumPy. Viewer timings
  measure publication on the server, not network/display latency. The analytic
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

The maintenance review replaced CPython refcount checks with a weak ownership
lease over NumPy's array-interface view. Direct arrays, reshapes, transposes,
`memoryview` and DLPack keep old images alive. A raw integer pointer does not
own storage and is not part of the snapshot contract.
