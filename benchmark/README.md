# M1 Max Fieldbench

**What makes a correct answer arrive sooner?** A one-user benchmark for Muse-Glimmer-1.5-30B-INT4 on a 32-GPU-core Apple M1 Max with 64 GiB of unified memory. It compares settings in llama.cpp b13489. There is no new engine, model or system configuration here.

On six code traces the low-effort profile finished earlier even though it generated **fewer tokens per second**. Its answers used fewer generated tokens, including reasoning. The useful number depends on whether you are waiting for the first visible text, the complete answer or a stream of generated tokens.

**What to try:** keep medium / 512 for routine use. Compare low / 256 on your own checkable tasks, and keep a long document unchanged at the start of a trusted conversation when asking follow-ups. Test fresh reads separately. [Quality](#what-held-up-on-the-quality-checks) · [Document reuse](#same-guide-different-question) · [Sustained performance](#a-fast-first-response-did-not-predict-sustained-speed) · [Limits](LIMITATIONS.md).

## Check the numbers without a Mac or model

Check the ZIP against its separate SHA-256 file. In a clean extraction, enter `m1-max-fieldbench` and use CPython 3.12 with its standard SQLite module:

```sh
python3 -I -S -B verify.py
```

No installs, network requests or model launches. This checks the manifest, regenerates the tables, runs the offline tests and checks for added files. **A passing replay verifies the arithmetic and files, not the hardware result.** Start with the [reproduction guide](REPRODUCE.md) for prerequisites, exact commands, clock definitions and troubleshooting. The [release notes](CHANGELOG.md) distinguish the two datasets. This is a review candidate. See [rights and upstream credits](PROVENANCE.md) before reuse.

## Original measurements, not new confirmations

Warm, one request at a time. Values are median **seconds to a finished, graded answer**; fractions count accepted answers over attempts. Startup and the discarded warm-up are separate. Both profiles used seven-token DFlash-2, vision, F16 cache, temperature 1.0 and the same tasks and seeds. The two changes are reasoning effort and physical microbatch size, not number of users.

| Task | Medium / 512 · current | Low / 256 · quick | Grading rule |
|---|---:|---:|---|
| Write one Python clamp function | 7.75 s · 12/12 | 4.74 s · 6/6 | Match an allowed syntax tree, no execution |
| Read the full Apache License 2.0 and return three headings | 25.10 s · 12/12 | 20.74 s · 6/6 | Exact headings in order |
| Trace six short programs | 16.44 s · 12/12 | 12.05 s · 6/6 | Exact expected outputs |
| Write six synthetic accounting queries | 15/18 | 6/6 | Original fixture tests; no speed comparison |

On the trace tasks, median server generation fell from **44.9 to 40.2 tokens/s**. Median generated counts fell from **627.5 to 348**. These are separate medians; do not divide one median by another to reconstruct elapsed time. The current setting missed the maximum-drawdown case on all three repeats. Six successful quick queries do not establish general accuracy. The short prompts and seeds recur across processes; these are not dozens of independent problems.

**Does the trace result hold case by case?** Yes, in this original set. For each of the six tasks, the low / 256 response finished sooner, generated fewer tokens and had a lower server rate than the median of the two medium / 512 responses. All three visible answer digests matched for each case. `verify.py` prints those six comparisons from `reviewset` arms 1, 3 and 5. This is a retrospective comparison of two settings, not the one-setting test against neighboring arms 2 and 4. The prompts and seeds match; the full request digests differ because effort changes.

Inspect the [original selections](fieldbench/tables/scorecard.json), [per-request ledger view](fieldbench/tables/samples.csv) and [clock ranges](confirmation/clocks.csv) (look for `discovery`). The original screen was exploratory. Comparing the two profiles describes what happened; it does not isolate the effect of either setting. [One-change comparisons](fieldbench/tables/brackets.csv) include failures on startup or memory. **Keep medium / 512 as the reference.**

### What did the drafter itself change?

The current setting **already uses DFlash-2**. Turning it off is a different comparison from switching to the quick setting. The first three `onoff` blocks in [discovery](fieldbench/tables/samples.csv) held medium effort and microbatch 512 fixed. For each seed, the request digest, visible answer digest and generated token count matched across all three blocks. All 18 checks passed. No claim about identical hidden text follows from equal counts.

| Warm median · three seeds per cell | 7 draft tokens | Drafting off | 7 again |
|---|---:|---:|---:|
| Clamp · server tokens/s | 35.72 | 12.04 | 35.74 |
| Clamp · finished in seconds | 7.79 | 19.39 | 7.79 |
| Headings · server tokens/s | 34.79 | 11.87 | 34.80 |
| Headings · finished in seconds | 25.12 | 34.75 | 25.11 |

The generated lengths matched here, unlike the code traces above. The rates include reasoning. They are not visible-text rates, and the [single-token bandwidth estimate](fieldbench/THEORY.md) does not limit a speculative step that can emit several tokens. Startup also varied (7.14 / 3.05 / 3.45 s in order), so these are not cold-start results. `verify.py` checks the six matched triples and prints these medians.

**Why not use probabilistic drafting too?** It won one short comparison (`onoff-4-installed-p7`) but missed startup on the repeat (`lengths-2-installed-p7`). On an uncapped coding task it averaged 30.81 server tokens/s, yet its first 30 seconds came in at **21.27**, below the pre-set 21.5 threshold. The controls measured 31.20 and 27.60 in that interval. That is one miss, not a universal verdict. See the [comparison rows](fieldbench/tables/brackets.csv), `gates-1` through `gates-3` in the [samples](fieldbench/tables/samples.csv), and the [speed check](fieldbench/acceptance.py). The quick profile does not use that option.

### When the document is already in memory

With medium / 512, three questions about the full PEP 8 guide took a median **104.71 s** on fresh reads and **6.51 s** when the unchanged prefix was available. Each follow-up asked a different question from the preceding request. All six answers matched. Each fresh read reused zero tokens; the follow-ups reused 11,809 to 11,811. This is prompt reuse, not a faster first read or a faster decoder. Do not add it to a batch-size improvement. See `guidefacts-1-installed-base` in [the original samples](fieldbench/tables/samples.csv).

### Where the evidence stops

In the original study, three ordered labels were recovered at **131,002** and **222,731** actual input tokens using a separately rebuilt stock Metal component. The near-capacity run stopped before an answer. Allocation is not retrieval. Only the Metal component was rebuilt; this is not a complete source rebuild. No concurrent-use or full-window stability claim follows.

## Follow-up: one complete short sequence, not two

One of the two planned sequences ended after its opening control. The controller recorded six answers, but the median loaded input reading was 13.048 W, below the predeclared threshold of more than 20 W. All six were excluded. The other four processes in that sequence were never started. No replacement runs. That is why the planned pooled short-task medians in [the report](confirmation/report.json) are **null**.

The table below describes just the second sequence, `nsecond`, with all five processes and 30 eligible responses. Each task used three seeds per process; the outer and inner controls each ran twice, the central profile once. Times are warm medians in seconds to the completed answer. The verifier prints this separate breakdown, including ranges, from the [request rows](confirmation/requests.csv). It does not change the pass rules.

| Task | Medium / 512 | Low / 512 | Low / 256 |
|---|---:|---:|---:|
| Python clamp | 7.74 · 6/6 | 4.73 · 6/6 | 4.72 · 3/3 |
| License headings | 25.08 · 6/6 | 22.01 · 6/6 | 20.73 · 3/3 |

Compare low / 256 against the neighboring low / 512 controls: the smaller microbatch improved fresh input rate on the headings by 6.70% against the better control. It did not improve both clocks for code generation. Startup took 3.72 s, 5.40% longer than the better neighbor. That breaches the 3% limit, so the change **does not pass the combined checks**. Both nonadjacent effort-only comparisons also missed the startup limit. See [the comparison rows](confirmation/brackets.csv). The separately run medium / 256 controls are not part of this table.

The short numbers were not stable across the night. In the two medium-effort panels with a 512 → 256 → 512 order, the same clamp requests took a median **7.74 s early and 9.11 s late** (nine per panel). All the visible answers still matched. See [the control drift](LIMITATIONS.md#same-request-different-answer-across-dates) before using either number as an expectation.

## One long read: 261,052 input tokens

The second near-capacity attempt recovered **all three exhibit labels in order**. It also took **63 minutes 42 seconds**. This is a retrieval result, not an interactive reading speed. All three lengths below used the same recipe with only the stock Metal component rebuilt (`clean:low7ub256`), no reused prompt tokens, a 768-token output allowance and normal stops. There was one successful request per row. The first attempt at the largest size remains excluded.

| Phase · label prefix | Actual prompt tokens | Labels at % of journal body | Finish (min:s) |
|---|---:|---|---:|
| Discovery · `widehalf` | 131,002 | 9.62 / 49.56 / 89.89 | 23:41 |
| Discovery · `widegate` | 222,731 | 9.61 / 49.84 / 89.95 | 49:30 |
| Confirmation · `nfull` | 261,052 | 9.65 / 49.81 / 89.93 | 63:42 |

For `nfull` the journal itself contained 260,900 tokens. The server reported 261,052 including the chat template, leaving 1,092 positions in the 262,144-position slot. It generated 85 tokens. First visible text appeared at 3,820.49 seconds. The Mac reported a 140 W adapter, a median **75.76 W** of observed input under load, and 80% battery throughout. The input reading is not AC wall power. No thermal warning or swap growth was recorded. See [power](confirmation/power.csv), the [request](confirmation/requests.csv), the [journal builder](fieldbench/longform.py), [recorded positions](records/confirmation.jsonl) and [earlier links](confirmation/report.json). Offline replay checks input and expected answer digests; it does not tokenize the journal again.

## A fast first response did not predict sustained speed

Both quick profiles passed the [feature checks](fieldbench/acceptance.py): chat, a separate reasoning channel, a simulated tool request and reply, and a synthetic image. No live tool ran. The two uncapped coding responses took 67.45 s (installed) and 67.42 s (rebuilt Metal) at 40.94 and 40.96 server tokens/s. Each was one response, not a sustained test. The code passed a syntax check; its behavior was not tested.

The installed quick profile then repeated one uncapped request with seed 6241, a fresh 243-token prompt and no reused tokens. It reached the limit of **20 responses in 25:05**, before the 30-minute ceiling. All 20 stopped normally, met the 21.5 tokens/s first-30-second threshold and passed the syntax check. Their visible answer digests matched. Every response generated 2,678 tokens including reasoning, with 2,218 of 3,213 draft tokens accepted.

| Median per request | First five | All twenty | Last five | Change, first to last five |
|---|---:|---:|---:|---:|
| Server generation, tokens/s | 40.77 | 35.75 | 35.07 | −13.99% |
| Client generation, tokens/s | 40.86 | 35.83 | 35.14 | −14.00% |
| First 30 seconds, tokens/s | 37.83 | 32.20 | 31.30 | −17.27% |
| Seconds to first visible text | 11.14 | 12.70 | 12.97 | +16.44% |
| Seconds to completion | 67.73 | 77.28 | 78.78 | +16.31% |

Across the entire measured interval, 53,560 generated tokens / 1,504.554 s = **35.60 tokens/s**. That includes reading time and the gaps between requests, but not server startup or the discarded warm-up. It is a different clock from the median server rate. This tests repeated short inputs, not a full-context soak or 20 independent programs.

The workload counts stayed fixed as generation slowed. Among readings with GPU load ≥60% during the first and last five requests, median GPU load was 99% in both groups and median system input fell from 93.721 W to 74.594 W (204 and 233 readings). Battery stayed at 80%. No thermal warning or swap growth was recorded. This is an observation, **not a diagnosis of throttling**. See `ngates` and `nseries` in [requests](confirmation/requests.csv), [power](confirmation/power.csv), `series` in [report](confirmation/report.json), and `series_view` in [the verifier](verify.py).

## What held up on the quality checks?

**Code reading.** The pattern in the original study repeated on all six known cases. On each one, low / 256 generated more slowly and sent its first generation event later, yet produced the correct visible answer and finished earlier. The answer digests matched in all six pairs. This follow-up used one medium / 512 process and then one low / 256 process, not surrounding controls. These are the **same six tasks**, not six new ones.

| Warm median · `ntrace`, six per setting | Medium / 512 | Low / 256 |
|---|---:|---:|
| First generation event | 2.88 s | 3.16 s |
| First visible answer text | 16.30 s | 11.81 s |
| Finished, correct | 16.30 s | 11.89 s |
| Server generation | 45.62 tokens/s | 38.76 tokens/s |
| Generated including reasoning | 618 | 348 |
| Reasoning / visible tokens counted separately | 602 / 5 | 332 / 5 |

Read [the six pairs](confirmation/requests.csv) by seed 8301–8306 or run `verify.py`. Channel counts are measured separately and need not sum to the server count. The lower-effort setting did less generation for these particular answers. Both settings used the same drafter.

**Accounting queries.** The follow-up did not execute any generated SQL. It checked for exact repeats of previously graded answers to the same task, including matches from other settings. **Three of six** medium and **four of six** quick outputs matched prior passes. The remaining five were unfamiliar: cancelled items, drawdown and ties on medium; drawdown and unposted items on quick. They are **unverified**, not five proven errors. Both maximum-drawdown answers remain unresolved. No timing win or accuracy comparison qualifies. See `nledger` in [requests](confirmation/requests.csv) and [failures](confirmation/failures.csv).

### Six new arithmetic tasks

Each setting solved **6/6 on its first attempts**, matching **54/54 examples** hidden from the prompt. Examples included negative half ties, pricing boundaries and intervals touching only at an endpoint. These are six tasks, not 54 independent programs. One medium / 512 run per case came first, then one low / 256 run. The low / 256 response finished earlier on each pair. Five pairs had different visible answer digests. Equivalent results on these examples are not proof of equivalent programs.

| Task | Examples matched by each | Medium / 512 · s | Low / 256 · s |
|---|---:|---:|---:|
| Minimum cartons | 8/8 | 28.46 | 11.00 |
| Round halves away from zero | 10/10 | 33.21 | 20.56 |
| Shortest signed dial move | 9/9 | 42.68 | 14.36 |
| Signed value of larger magnitude | 8/8 | 11.78 | 7.81 |
| Tiered pricing | 9/9 | 43.95 | 10.26 |
| Overlap of integer intervals | 10/10 | 23.37 | 10.76 |
| **Median time to completed answer** | | **30.83** | **10.88** |

Median generated counts were 800.5 and 237.5, including reasoning. The server rates were 28.36 and 29.72 tokens/s. This is not a threefold engine gain. Two settings changed and the answers differed. No unrestricted code ran: [the checker](qualification/problems.py) reduces a single return expression to a bounded arithmetic tree, checks all branches and compares finite results. [The offline tests](test_verify.py) also check the example keys using separate calculations. See `nsolve` in [requests](confirmation/requests.csv), [case outcomes](confirmation/programs.csv) and [the locked protocol](qualification/DESIGN.md).

### Whole-file edits: no qualified gain

Three public test files each required one class rename and an otherwise identical copy. We ran standard DFlash-2, then the same setup plus `ngram-mod` (`edit7`), then the standard setup again. **All nine returned files matched byte for byte**, before trimming. No joint or single-channel repetition warning appeared in this repeat. The [original warnings](LIMITATIONS.md#why-a-correct-edit-can-still-fail) remain failures. The visible outputs matched even where the amount of reasoning changed.

| Seconds per full-file copy | Standard | With `edit7` | Standard again |
|---|---:|---:|---:|
| Identity | 20.46 | 20.13 | 22.27 |
| Assets | 21.99 | 20.73 | 23.85 |
| Reference | 24.53 | 24.77 | 27.08 |

Each column also included three interleaved ranking queries. Only one per column matched an earlier pass. The other six were unverified, not necessarily wrong. The overall comparison is ineligible. Startup, prompt rate and time to the first event also missed the 3% protection on this screen. These timings describe copying, not writing new code. See `nedit` in [requests](confirmation/requests.csv), [exceptions](confirmation/failures.csv) and [comparisons](confirmation/brackets.csv).

## Same guide, different question

We repeated three questions about the full PEP 8 guide with medium / 512. All six answers passed. Every follow-up changed the immediately preceding question. The table matches each question to **its own** fresh read, not to the question immediately before it. Each pair produced the same visible answer and the same generated length.

| Question | Prompt tokens | Reused on follow-up | Fresh · s | Follow-up · s |
|---|---:|---:|---:|---:|
| Indentation and line limits | 11,850 | 11,809 | 106.13 | 7.91 |
| Comment headings | 11,841 | 11,809 | 105.98 | 7.55 |
| Copyright | 11,830 | 11,811 | 103.79 | 5.53 |

The median wait fell from **105.98 s to 7.55 s**. The first generation event moved from 99.08 s to 0.67 s. Median server generation rounded to 24.95 tokens/s in both groups. The saving came before generation. Fresh reads had zero cache hits. This was one warm process, not a guarantee of reuse between requests on another server. Do not add this saving to any first-read gain.

The original follow-up median was 6.51 s. On the repeat two questions generated different lengths despite identical visible answers: 195 → 229 and 239 → 162 tokens. A different question now supplied the middle time. See `nreuse` in [requests](confirmation/requests.csv), [the paired check](confirmation/report.json) and [the input audit](request_audit.py).

### Does a smaller microbatch help a first read?

We ran the same three guide questions from scratch in each process. All returned the expected literal answers, with zero cache hits. All nine clamp responses in the three medium-effort processes passed too. These are **medians of three** per cell, not three document lengths.

| Process, in order | Fresh input tokens/s | Guide finish · s | Generated tokens | Startup · s |
|---|---:|---:|---:|---:|
| Medium / 512 | 119.89 | 105.83 | 162 | 3.27 |
| Medium / 256 | 123.94 | 102.69 | 162 | 3.48 |
| Medium / 512 again | 115.26 | 109.96 | 162 | 3.28 |
| Low / 256 · separate run | 126.71 | 96.37 | 85 | 3.33 |

At medium effort the smaller microbatch processed the guide 3.38% faster and finished 2.97% sooner against the better 512 control. Startup was 6.50% slower. That misses the 3% protection, as the earlier guide test did. Each startup is one measurement per process. See `nread` in [comparisons](confirmation/brackets.csv) and [roster](confirmation/roster.csv).

The final low / 256 process (`nquickread`) ran the guide alone. It changed effort and had no preceding clamp tasks or closing control. Completion times ranged from 94.78 to 97.49 seconds. It generated fewer tokens on these questions. Treat this as a separate observation, not a controlled win or a forecast for retained text. See the [request data](confirmation/requests.csv) and [clock distributions](confirmation/clocks.csv).

## Follow the evidence

- **Discovery:** [112 recorded lifetimes including exclusions](fieldbench/tables/blocks.csv), [raw numeric events and digests](fieldbench/runs/ledger.jsonl), [theoretical estimates](fieldbench/THEORY.md) and [negative Metal results](fieldbench/METAL.md). Generated reasoning is not distributed.
- **Separate confirmation:** [locked protocol](qualification/DESIGN.md), [planned versus actual attempts](confirmation/roster.csv), [exceptions](confirmation/failures.csv), [observed power](confirmation/power.csv), [summary](confirmation/report.json) and [admission observations](records/admission.json). An unstarted test is neither a pass nor a failed answer. Never pool the two phases.
- **Inspection:** [limitations](LIMITATIONS.md), [source and model terms](PROVENANCE.md) and [how to report a replication](CONTRIBUTING.md). Give the task, quality checks, settings, cache counters and clock alongside any number you quote.

Credit: Meta for the model and DFlash-2 artifacts, llama.cpp and GGML contributors for the runtime and Metal backend, Sybil Solutions for the optimization methodology, and the Apache and Python communities for the documents. Exact source identifiers and notices are in the [provenance file](PROVENANCE.md).
