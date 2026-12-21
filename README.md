# Glimmer M1

**How long does it take to get a correct answer on an Apple M1 Max?**

Settings, test cases and measurements for **Muse-Glimmer-1.5-30B-INT4** with llama.cpp and DFlash-2. Compare a quick profile with the existing baseline, or replay the benchmark tables without a Mac, model weights or a network connection.

## Check the results

From the repository root with CPython 3.12 and its standard SQLite module:

```sh
cd benchmark
python3.12 -I -S -B verify.py
```

The verifier checks the evidence, regenerates the tables and runs the offline tests. Keep `benchmark/` clean: extra files, including editor caches, can make verification fail. This checks the recorded numbers; it does not run inference or reproduce the hardware measurement.

## Which settings should I try?

| Profile | Reasoning effort | Microbatch | Use case |
| --- | --- | ---: | --- |
| Baseline | Medium | 512 | Everyday reference |
| Quick | Low | 256 | Short tasks with answers you can check |

Both used seven-token DFlash-2, the official Q4_K files, vision enabled and an F16 cache on llama.cpp b13489. Match the reasoning setting on both the client and the server. See [launch recipes](benchmark/fieldbench/tables/recipes.json) and [supervised hardware prerequisites](benchmark/REPRODUCE.md#2-optional-hardware-prerequisites) before trying a hardware run. No weights or runtime included.

### A slower stream can finish first

On six familiar code-reading tasks, Quick returned the same correct answers sooner in all six pairs. The median wait fell from **16.30 to 11.89 seconds**, even though server generation fell from **45.62 to 38.76 tokens/s**. The model generated fewer tokens, including reasoning: a median of 348 rather than 618.

This was one 64 GiB, 32-GPU-core M1 Max, one request at a time, baseline first. Two settings changed. Startup missed the regression limit, some SQL answers remain unverified, and generation slowed over a sustained coding series. We kept the baseline. These results do not establish a universal speedup.

## Explore the evidence

- [Full study and results](benchmark/README.md) · [Limitations](benchmark/LIMITATIONS.md)
- [Test design](benchmark/qualification/DESIGN.md) · [How to reproduce](benchmark/REPRODUCE.md)
- [Paired results](benchmark/confirmation/paired.csv) · [Per-request measurements](benchmark/confirmation/requests.csv) · [Failures](benchmark/confirmation/failures.csv)
- [Contributing](benchmark/CONTRIBUTING.md) · [Sources, notices and rights](benchmark/PROVENANCE.md) · [Change log](benchmark/CHANGELOG.md)

The original measurement kit retains its working name, *M1 Max Fieldbench*, inside `benchmark/` so its checksums remain intact. This is a review candidate, not a public release. No license is granted here for original material; upstream notices apply to their respective components.
