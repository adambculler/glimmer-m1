# How to check the evidence

## 1. Replay the tables on a clean copy

The distributed integrity list differs from the original experiment list in one **offline test example**. No measurement input or safety check was changed. Read the [source comparison](PROVENANCE.md#measurement-source-versus-distribution-copy) before interpreting the integrity result.

Use a trusted archive. Check its SHA-256 against the separately supplied checksum before extracting. Do not rely on a checksum shipped inside an untrusted archive for authentication. Use a new directory, not a repository checkout containing `.git`, a virtual environment or output from other experiments.

On macOS, put the review ZIP and its sidecar together. From that directory check both the SHA-256 and the archive's internal file checks before extracting:

```sh
shasum -a 256 -c m1-max-fieldbench-rc.zip.sha256
unzip -tq m1-max-fieldbench-rc.zip
```

Stop on any error. Extract only the verified ZIP into an empty directory. Leave the external `.sha256` beside the ZIP, not inside the extracted project. If reviewing source from version control, use a clean export of the exact release tree, not the working checkout. Neither check authenticates the sender.

Inside the extracted `m1-max-fieldbench` directory, with CPython 3.12 and its standard SQLite module:

```sh
python3 -I -S -B verify.py
```

This runs the offline workflow, not an inference server. It checks file membership and digests, replays the historical tables from the historical ledger, validates the locked inputs, replays the separate confirmation evidence, runs the offline tests and checks the tree again. `-I -S -B` isolates imports from the user site, skips startup customizations and suppresses bytecode. Temporary files are written only to the system's configured temporary directory. During unit tests only, a command-construction fixture uses a placeholder port and a disposable output directory. It neither binds a socket nor tests port availability. Actual hardware runs still choose and check a free loopback port. There are no package installations or network requirements. A passing replay means the numbers follow from these files. It does not authenticate the measurements or repeat hardware performance.

**Reading guide:** Use the historical [blocks](fieldbench/tables/blocks.csv), [samples](fieldbench/tables/samples.csv), [medians](fieldbench/tables/medians.csv), [comparisons](fieldbench/tables/brackets.csv), [individual matches](fieldbench/tables/matched.csv), [launch recipes](fieldbench/tables/recipes.json) and [headline selections](fieldbench/tables/scorecard.json). The confirmation [register](confirmation/roster.csv), [requests](confirmation/requests.csv), [clock ranges](confirmation/clocks.csv), [comparisons](confirmation/brackets.csv), [pairs](confirmation/paired.csv), [power](confirmation/power.csv), [problems](confirmation/programs.csv), [missing or failed work](confirmation/failures.csv) and [report](confirmation/report.json) are separate. Empty cells are unavailable values, not zero. A blank confirmation ledger means no new hardware result. Some output tables then contain just a header.

**What the digest check proves:** [Request audit](request_audit.py) rebuilds the journal at its recorded number of rows, including all the ordinary lines. It checks uniqueness, order, expected answer and the full serialized input against the recorded hashes. It also checks the uncapped coding prompt, sampling, effort and absence of a generation limit. It skips excluded lifetimes. There is no tokenizer in the offline replay: positions and lengths come from the live procedure. The replay checks their bounds, not a second measurement.

For the paired base and first-read comparisons on PEP 8, the same audit rebuilds the complete document, question order, seed, effort and request cache flag. It checks observed hits against the fresh and retained rules. It separately counts exact raw answer digests against the public answers, without changing the original grade for whitespace. The matched arms are `guidefacts-1`, `readcheck-1` through `readcheck-3`, `nreuse`, `nread` and `nquickread`. Other variants and interrupted lifetimes are outside this diagnostic.

## 2. Optional hardware prerequisites

Do this only on an available, supervised, compatible Mac. Tested hardware is one Apple M1 Max with 64 GiB and a 32-core GPU, macOS 27.2.1 (26B131). The confirmation path requires a laptop with matching 140 W adapter and battery sensors, local Apple tools, Python 3.12 and an operator who knows all protected local listeners. Do not weaken checks to run on a different device. Never aim the harness at a production service or use credentials. No model or executable comes with the archive.

- Obtain the exact files from trusted upstream sources only after checking the [terms and pins](PROVENANCE.md). Verify release signatures or independent checksums where available. Check [the official b13489 macOS arm64 archive identity](fieldbench/evidence/baseline-release.json) separately from the [installed runtime manifest](fieldbench/evidence/runtime.sha256). The tested executable reports build 13489, revision `b4db4ebf8`. A version string alone is not enough.
- Place the matching official GGUF target, DFlash-2 draft and vision projector in one directory. These are ordinary files, not links. Use a private scratch directory outside the extracted tree. Set `M1_ENGINE` to the absolute path to `llama-server`, `M1_MODELS` to that GGUF directory, `M1_BUILDS` to the parent of the separate `metal-clean` directory (needed only for C), and `M1_OUT` to a new absolute output directory outside this tree. Use the same output directory across the one supervised roster. Never overwrite the supplied ledgers.
- Set `M1_GUARD_PORTS` to a comma-separated list of every protected local inference port, including front ends and actual backends. The observer requires each declared service to have one IPv4 loopback listener. Do not omit a busy port. Do not add an invented one. A protected connection blocks the trial even when GPU utilization is low. A refusal is not an instruction to force a disconnect.
- Arrange enough uninterrupted time. Set `M1_STOP_AT` to an absolute Unix time **before** the next reservation. Recheck it before each invocation. Check charge, pressure, swap, thermal state and service availability before starting; a passive sample is not an admission guarantee. No scheduling or automatic retries.

From the same root, in a trusted clean shell with those variables set and Python 3.12 selected:

```sh
umask 077
export HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 DO_NOT_TRACK=1 OTEL_SDK_DISABLED=true
export TOKENIZERS_PARALLELISM=false
python3 -B fieldbench/verify_assets.py --runtime "$(dirname "$M1_ENGINE")" --weights "$M1_MODELS"
python3 -B qualification/receipt.py
python3 -B qualification/run.py --help
```

Expected asset counts: 11 runtime files and three GGUFs. The one-shot sensor report never launches inference. Do not proceed unless the machine is reserved and quiet and the report permits a start. The wrapper rechecks conditions and loaded paths. Use the new guarded entry point only. `fieldbench/` preserves historical source, including earlier SQL graders and experiments, for audit. Do not run its old model-facing entry points as a substitute.

## 3. Optional supervised measurement

Use `python3 -B qualification/run.py --supervised nfirst` for the first panel. It can start up to five separate server lifetimes in sequence. No daemon needs to be configured. A new high loopback port is selected for each process. A model server startup is not the same as an inference request. Only one request is active at a time. Inspect `M1_OUT/ledger.jsonl` and `M1_OUT/configs` after **each** panel. Do not retry a failed start or run an incomplete panel again. If a preflight prevented any reservation, wait for a safe window. Do not automate this procedure.

For later panels substitute the next exact panel name in the [locked order](qualification/DESIGN.md). `nfull` and `ngates` require the stock Metal rebuild; do not substitute the distributed library or another build. The preceding 50% and 85% discovery checks refer to this specific machine and component. On another machine, establish those lower gates safely as a separate study before any near-capacity test; do not treat this ledger as permission to stress a new machine. This package does not offer a general-purpose stress runner.

The build recipe under [Metal notes](fieldbench/METAL.md) expects a clean local source checkout at revision `b4db4ebf88c515e9d525c4065748741e0912e829`, Apple clang 21.0.0 and the 27.2 SDK. The stock component command, from the project root with `M1_SOURCE` set to that checkout, is:

```sh
python3 -B fieldbench/build_metal.py stock --source "$M1_SOURCE" --runtime "$(dirname "$M1_ENGINE")" --dest "$M1_BUILDS/metal-clean"
```

It needs a new destination. It replaces only the Metal component in a separate copy of the installed release. The build manifest, full library digest, mapped paths and the other runtime files must agree. The kit deliberately refuses alternate binaries. A different compiler, SDK or build path may produce a different digest; identify that experiment separately. Do not edit the expected hashes to make it pass.

## 4. Review your own run without touching the distributed results

Only after your last supervised process has closed, set `PRIVATE_TABLES` to a **new** absolute directory path under an existing private parent. The output, `M1_OUT` and the clean release must be separate. Use ordinary files and physical paths without links. From the clean release root:

```sh
umask 077
python3 -I -S -B summarize.py "$M1_OUT" "$PRIVATE_TABLES"
```

This optional local reader checks the release manifest, matches the reservation files in `configs` to the locked profiles, and verifies the run's `ledger.jsonl` before producing the nine table files. It never launches a server. Use only your own trusted logs, not a stranger's JSON. If an interrupted process left an unclosed ledger, preserve it as a failure. Do not supply a made-up end record. Missing panels stay missing. The `original` section and the two shorter journal links in `report.json` always refer to **this package's historical data**, not new measurements on your machine. Read your own `roster.csv`, `requests.csv`, `power.csv` and `failures.csv` first. The output is private and has not been screened for sharing. This is not a publishing tool.

## Settings and units

The executable settings are in [trial.Config.command](fieldbench/trial.py), [study.variant](fieldbench/study.py) and [the confirmation runner](qualification/run.py). Canonical arguments normalize the executable and weights paths and use a placeholder loopback port, not a permanent listener. One 262,144-position slot, no context shifting, Metal offload (`-ngl 999`, `-ngld 999`), Flash Attention, Jinja, F16 K and V, logical batch 2,048, physical microbatch 512 or 256, image cap 4,096, vision on, standard DFlash-2 up to seven draft tokens. No extra probabilistic draft switch. Temperature 1.0, top-p 0.95, top-k 64, request and server effort matched. No web UI or agent mode. Only `edit7` adds `ngram-mod` (24/64). The initial seeds, warm-up, caps and task-specific rules are in the locked plan.

- `elapsed`: seconds from the client starting the request until stream completion. `ttft` is the first nonempty generation event. `visible` is the first visible answer text. Neither is startup. `startup` ends at health readiness; identity checks and warm-up are separate.
- `server_tps` is the runtime's generation rate, including generated reasoning. Client `tps` is `(generated−1)/(elapsed−ttft)`; `end_to_end` is `generated/elapsed`. They use different intervals. `tps30` is the change in the server's cumulative count over the first 30 seconds from the first positive count, not a count of stream chunks. Read [meter.py](fieldbench/meter.py) for the boundary checks.
- `prompt_tps` comes from the runtime. On fresh reads `prefill` is the client-side prompt count divided by time to the first generation event, including overhead. `cached` is the observed prompt count reused. Do not call a cache hit faster input processing. `retoken_reason` and `retoken_answer` count the two channels separately using the same server tokenizer. They need not sum to `generated` because formatting tokens and channel boundaries differ. `accepted` and `drafted` are counters, not a speedup.
- The driver allocation and `max(driver,wired) + anonymous + physical compressor` estimate are sampled, machine-wide and overlapping. Do not sum them or describe either as process RSS. `input_mw` is internal system input in milliwatts, not wall power. Signed current is in mA. Negative current indicates discharge. The power guard considers trend, not just a charger label.

## Common problems

- **Checksum, extra file or import failure:** use a fresh extraction and the documented interpreter. Do not regenerate a manifest around a mismatch. A checkout with `.git`, a local editor file or a bytecode cache intentionally fails the archive seal.
- **Busy, insufficient power, stale sensor, changed listener, memory or thermal stop:** leave the other workload alone. Preserve the failure. Do not remove guards. Missing telemetry is not consent to continue.
- **Wrong score or missing clock:** check the exact task, seed, finish, cache count, lifetime exclusion and answer grade before comparing a row. The six expression exercises use finite data, not host execution. Unknown SQL text is unverified. A copy warning cannot be overturned by visual inspection.
- **Not enough context or time:** a started allocation or progress count is not an answered prompt. Do not shorten the input and relabel it as the original test. Record what was not measured.
