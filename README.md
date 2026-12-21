# Glimmer M1

**Muse-Glimmer-1.5-30B-INT4 on Apple M1 Max** · 64 GiB · 32 GPU cores · llama.cpp b13489 · DFlash-2 · single user

## Results at a glance

Quick finished **all six code-reading tasks sooner**, with the same correct answers. Median wait fell from **16.30 to 11.89 seconds** even though the model generated fewer tokens per second.

| Time to a finished answer | Baseline | Quick | Less waiting |
| --- | ---: | ---: | ---: |
| Write a Python clamp function | 7.74 s | 4.72 s | **39.0%** |
| Extract three license headings | 25.08 s | 20.73 s | **17.4%** |
| Trace six short programs | 16.30 s | 11.89 s | **27.1%** |
| Solve six restricted arithmetic problems | 30.83 s | 10.88 s | **64.7%** |

Warm medians, excluding startup. The first two rows use the one complete comparison sequence (6 baseline and 3 Quick answers per row). The others use 6 per profile, baseline first. Percentages use unrounded times. The Python check tested structure; arithmetic used 54 withheld examples per profile, not arbitrary program execution. [Measurements](benchmark/confirmation/requests.csv) · [Grading and limits](benchmark/README.md#what-held-up-on-the-quality-checks)

- **Sustained coding:** 35.75 tokens/s median over 20 repeats in 25:05. The first five had a median of 40.77; the last five, 35.07. Same prompt and seed, syntax checked only.
- **Long context:** all three labels recovered in order from 261,052 fresh input tokens in 63:42. One successful retrieval on the rebuilt Metal component, not a stability test.

[Replay offline](#check-the-results) · [Compare settings](#which-settings-should-i-try) · [Full results](benchmark/README.md)

<details>
<summary><strong>How do these speeds compare with M1 Max reports on X?</strong></summary>

These figures use different workloads and measurement methods. Our rates count generated tokens including reasoning. The anonymous X figures come from a secondary summary, not independently verified runs. **This is context, not a ranking.**

| Source | Setup and workload | Reported tokens/s |
| --- | --- | ---: |
| This study | llama.cpp + DFlash-2 · baseline, short Python | 35.91 |
| This study | llama.cpp + DFlash-2 · Quick, short Python | 42.90 |
| This study | llama.cpp + DFlash-2 · Quick, sustained coding | 35.75 |
| X reports [1] | llama.cpp without drafting | 7.4–13.3 |
| X reports [1] | oMLX | 15.9–16 |
| X reports [1] | muse-inference + DFlash-2 | 18–21.2 |
| X report [1] | Seven-token DFlash-2 | ~21.5 |
| X report [1] | llama.cpp b13547 + DFlash-2, unconfirmed outlier | 37.61 |

[1] *M1 Max speed recommendations*, Dec 20, 2026. Private summary of selected X reports on 32 GB and 64 GB machines. Original post links, matching prompts and consistent timing definitions were unavailable. Ranges show selected observations, not expected performance.

For a controlled comparison, see [drafting on versus off on the same Mac](benchmark/README.md#what-did-the-drafter-itself-change).

</details>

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

On the code-reading tasks, server generation fell from **45.62 to 38.76 tokens/s**. Quick still finished earlier because it generated fewer tokens, including reasoning: a median of 348 rather than 618.

This was one 64 GiB, 32-GPU-core M1 Max, one request at a time, baseline first. Two settings changed. Startup missed the regression limit, some SQL answers remain unverified, and generation slowed over a sustained coding series. We kept the baseline. These results do not establish a universal speedup.

## Explore the evidence

- [Full study and results](benchmark/README.md) · [Limitations](benchmark/LIMITATIONS.md)
- [Test design](benchmark/qualification/DESIGN.md) · [How to reproduce](benchmark/REPRODUCE.md)
- [Paired results](benchmark/confirmation/paired.csv) · [Per-request measurements](benchmark/confirmation/requests.csv) · [Failures](benchmark/confirmation/failures.csv)
- [Contributing](benchmark/CONTRIBUTING.md) · [Sources, notices and rights](benchmark/PROVENANCE.md) · [Change log](benchmark/CHANGELOG.md)

The original measurement kit retains its working name, *M1 Max Fieldbench*, inside `benchmark/` so its checksums remain intact. This is a review candidate, not a public release. No license is granted here for original material; upstream notices apply to their respective components.
