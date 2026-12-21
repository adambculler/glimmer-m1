# Glimmer M1

A benchmark and settings guide for **Muse-Glimmer-1.5-30B-INT4 on Apple M1 Max**. One 64 GiB MacBook Pro, 32 GPU cores, llama.cpp b13489, one request at a time. December 2026 measurements. No model or server included.

## Results at a glance

**Quick finished all six Python traces sooner, with the same correct answers.** The median wait fell from **16.30 to 11.89 seconds**. Generation actually slowed from 45.62 to 38.76 tokens/s, but the median response shrank from 618 to 348 generated tokens, including reasoning.

| Task | Baseline | Quick | Answers (baseline / Quick) | Time saved |
|:---|---:|---:|---:|---:|
| Trace six short Python programs | 16.30 s | 11.89 s | 6 / 6 | **27.1%** |
| Write a Python clamp function | 7.74 s | 4.72 s | 6 / 3 | 39.0% |
| Extract three license headings | 25.08 s | 20.73 s | 6 / 3 | 17.4% |
| Solve restricted arithmetic problems | 30.83 s | 10.88 s | 6 / 6 | 64.7% |

Warm medians include reading the prompt and generating the response, not server startup. Percentages compare unrounded medians. Traces (`ntrace`) and arithmetic (`nsolve`) ran baseline first. The clamp and headings use the one complete `nsecond` sequence, not both planned sequences. The clamp check covered structure; arithmetic used a bounded evaluator with 54 withheld examples per setting. These are small, specific tasks, not a general coding score. [Request rows](benchmark/confirmation/requests.csv) · [Grading](benchmark/README.md#what-held-up-on-the-quality-checks) · [Failures](benchmark/confirmation/failures.csv)

## Which settings should I try?

**Keep the baseline for everyday work.** Try Quick on a short task whose answer you can check. For longer coding sessions, measure a full session rather than extrapolating from a short answer. Check edits against a diff and verify calculations independently.

| Profile | Reasoning effort | Microbatch | Recorded configuration |
|:---|:---|---:|:---|
| Baseline | Medium | 512 | `installed:base` |
| Quick | Low | 256 | `installed:low7ub256` |

Both used seven-token DFlash-2, the official Q4_K files, the vision projector and an F16 cache. Match reasoning effort on the client and server. Two settings changed together; these comparisons do not isolate either one. See the [recorded recipes](benchmark/fieldbench/tables/recipes.json), [profile definitions](benchmark/qualification/run.py) and [hardware prerequisites](benchmark/REPRODUCE.md#2-optional-hardware-prerequisites). Recipe paths and ports are normalized examples, not commands to paste into a live server.

## Glimmer M1 vs. drafting disabled

Does speculative decoding help on this Mac? In a separate test we kept reasoning at medium and the microbatch at 512, disabled DFlash-2, then turned it back on. **This is not the Quick comparison above.**

| Source | Task | Metric | On | Off | On again |
|:---|:---|:---|---:|---:|---:|
| **Glimmer M1** | Python clamp | Seconds to finish | 7.79 | 19.39 | 7.79 |
| **Glimmer M1** | Python clamp | Generated tokens/s | 35.72 | 12.04 | 35.74 |
| **Glimmer M1** | License headings | Seconds to finish | 25.12 | 34.75 | 25.11 |
| **Glimmer M1** | License headings | Generated tokens/s | 34.79 | 11.87 | 34.80 |

Warm medians from the first three `onoff` runs, three seeds per task per column. All 18 responses passed. Within each task and seed the request fingerprint, prompt length, visible answer fingerprint and generated length matched. Server rates count reasoning. Faster generation saved proportionally less time on the longer input. [Inspect the samples](benchmark/fieldbench/tables/samples.csv) · [Method](benchmark/README.md#what-did-the-drafter-itself-change)

## Where the results stop

- **Startup:** Quick missed the startup threshold against the neighboring low-effort controls. The first planned short sequence was excluded. [Controls](benchmark/confirmation/brackets.csv) · [Attempt register](benchmark/confirmation/roster.csv)
- **Sustained coding:** 20 Quick repeats in 25:05, same prompt and seed, syntax only. Median 35.75 generated tokens/s; first five 40.77, last five 35.07. No sustained speed guarantee.
- **Long context:** all three labels recovered in order once from 261,052 fresh input tokens in 63:42. Only the Metal component was rebuilt. This was not a stability or concurrency test.
- **Correctness:** original edit warnings remain failures. Later exact file copies did not qualify the comparison: interleaved ranking answers remained unverified. Some accounting SQL answers were also unverified. No general accuracy or editing advantage is claimed.

[Detailed results](benchmark/README.md) · [Limits and negative results](benchmark/LIMITATIONS.md) · [Study design](benchmark/qualification/DESIGN.md)

## Check the results

You need CPython 3.12 with standard SQLite, not a GPU, model or extra packages. For the release ZIP, verify the separate checksum before extracting into an empty folder. On macOS, with the ZIP and sidecar together:

```sh
shasum -a 256 -c glimmer-m1-v0.1.zip.sha256
unzip -tq glimmer-m1-v0.1.zip
```

Stop if either check fails. From the extracted `glimmer-m1-v0.1` directory or a clean repository root:

```sh
cd benchmark
python3.12 -I -S -B verify.py
```

A pass verifies files, regenerates the recorded tables and runs offline tests. It does not measure your hardware. Keep `benchmark/` clean, including hidden files. In the preserved study documentation, `m1-max-fieldbench` means this `benchmark/` directory. For this package, use the archive names and entry point above instead of the original standalone ZIP instructions.

[Release notes](RELEASE.md) · [Attribution and rights](NOTICE.md) · [Reproduction guide](benchmark/REPRODUCE.md) · [Contributing](benchmark/CONTRIBUTING.md)

**License:** [MIT](LICENSE) for original software and documentation. See [credits and exclusions](NOTICE.md).
