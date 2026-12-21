# Why the Metal experiment did not become the recommendation

This is a negative result, not a custom speed record. No operating system, production binary, model weight or library search path was modified. The backend experiments used separate copies, no environment-based library injection and no new development tools.

## Follow the actual code path

An initial read of [b13489’s fallback](https://github.com/ggml-org/llama.cpp/blob/b4db4ebf88c515e9d525c4065748741e0912e829/ggml/src/ggml-metal/ggml-metal-ops.cpp#L2856-L2929) suggested extending a four-column tile to eight for Q4_K verification. Compiled the `wide` prototype but **ruled it out by code inspection**, not by a speed test. The [earlier MMA selection](https://github.com/ggml-org/llama.cpp/blob/b4db4ebf88c515e9d525c4065748741e0912e829/ggml/src/ggml-metal/ggml-metal-common.cpp#L51-L170) already covers contiguous aligned Q4_K × F32 at 3–16 input rows on supported devices. Its [generic Metal program](https://github.com/ggml-org/llama.cpp/blob/b4db4ebf88c515e9d525c4065748741e0912e829/ggml/src/ggml-metal/kernels/mul_mv_mma.metal#L651-L753) reuses decoded values across the rows. The earlier hypothesis concerned a fallback, not the hot path. Do not deploy it.

Tested a different hypothesis on the actual [tiling selection](https://github.com/ggml-org/llama.cpp/blob/b4db4ebf88c515e9d525c4065748741e0912e829/ggml/src/ggml-metal/ggml-metal-device.cpp#L866-L923). Cap NT (output row tiles per group) for Q4_K at RT=1 while keeping NSG (reduction splits) unchanged. Rebuilt only the Metal backend from the pinned checkout, with the same compiled non-Metal components. The probe checks the loaded library via `dladdr`, uses synthetic Q4_K blocks and compares every output to a CPU reference. The matrix test includes widths 4096, 6656 and 19968; an odd 131-row boundary; batch sizes 4–9; and the shape of the output head. It is not a model-quality test. It repeats 37 distinct synthetic weight rows over the full allocation. Timing includes host submission and synchronization, so small matrix times are noisy. Do not add these times to estimate end-to-end speed.

## Numerical audit

The first **unmodified** library check failed against a reference which dequantized entirely in FP32 (`evidence/operator-01/0.json`). The [Q4_K Metal expression](https://github.com/ggml-org/llama.cpp/blob/b4db4ebf88c515e9d525c4065748741e0912e829/ggml/src/ggml-metal/kernels/dequantize.h#L507-L522) divides the high-nibble scale by **16.h** before promotion to float. Our deliberately small input scales expose rounding in FP16. The revised `matrix.cpp` models that operation in the CPU reference and reports the original FP32 discrepancy separately (`fp32_*`). The thresholds did not change. The stock output hashes remained the same. This is not evidence of a model-level quality problem.

## Observations

- `operator-02`: release → rebuilt stock → tile2 → stock → tile1 → stock. Each call discards two warmups then times 11 products per shape. Neither global cap consistently improved the large products. A tempting improvement on one attention shape prompted the scoped test below.
- `operator-03`: stock → shape2 → stock → shape2 → stock. For 6656 × 4096 × 8, median ms in that order: **0.4345 → 0.6057 → 0.5844 → 0.6102 → 0.5781**. Neither narrow candidate beat both neighbors. All 12 output fingerprints per library matched the original corresponding fingerprints across both completed waves; worst absolute difference against the shader-aware CPU reference was under 0.00000114.
- **Conclusion:** retain the distributed Metal backend. No trial backend gets credit for whole-model gains. An improvement at a different shape, model or GPU remains possible.

## Second path: grouped-query attention

The [selection code](https://github.com/ggml-org/llama.cpp/blob/b4db4ebf88c515e9d525c4065748741e0912e829/ggml/src/ggml-metal/ggml-metal-ops.cpp#L3321-L3329) can use a vector kernel below 20 query rows, and the [Apple7 table](https://github.com/ggml-org/llama.cpp/blob/b4db4ebf88c515e9d525c4065748741e0912e829/ggml/src/ggml-metal/ggml-metal-tuning.cpp#L79-L88) already has family defaults. The [upstream offline tuner's grid](https://github.com/ggml-org/llama.cpp/blob/b4db4ebf88c515e9d525c4065748741e0912e829/tools/tuning/fa-vec.cpp) uses 4 KV heads and 8 queries per head. Our `attention.cpp` instead tests the main model's 2 KV heads × 16 queries per head, width 128, with contiguous half-precision K/V, a causal mask and a single synthetic graph at a time. It uses the [tuning hooks](https://github.com/ggml-org/llama.cpp/blob/b4db4ebf88c515e9d525c4065748741e0912e829/tools/tuning/README.md) inside the probe process only. It does **not** modify the system, a server or a tuning table.

`evidence/attention-01/` covers four KV depths × four batch widths × (stock + nine grouping choices). Each of the 160 cases drops two warmups and measures 13 repetitions in shuffled order. All values were finite. Against 1,024 independently computed double-precision output elements per case, maximum absolute error was below 0.000003; 64 of 160 full output fingerprints matched the corresponding default, including each control itself. `q=0,ne=0` in the file means unmodified dispatch. `best_same_bits` can be an explicit choice identical to that dispatch, so a small timing difference is not evidence of an optimization.

For eight query rows, forcing `Q=2, NE=4` at KV depth 32,768 gave 3.051 ms versus 3.702 ms stock (17.6% lower **operation time**, not model time). It **changed output bytes**, and at depth 3,072 it was slower. This was not promoted. At 8,192 the same explicit selection matched the bytes but is already selected by the Apple7 table. The measured 1.4% gap there is a useful reminder of timing noise. None of these probes replaces an end-to-end context test.

## Optional reproduction (Apple silicon, local files only)

`M1_SOURCE` must be a clean checkout of `b4db4ebf88c515e9d525c4065748741e0912e829` containing `ggml/include` and `ggml/src`, and `M1_ENGINE` must refer to the matching b13489 server next to its release libraries. Set `M1_GUARD_PORTS` to your protected local backend ports before measurement. Build on AC on an idle machine. `M1_BUILDS` is a writable private directory outside both trees.

```sh
python3 attention.py --source "$M1_SOURCE" --runtime "$(dirname "$M1_ENGINE")" --out my-attention-check
for kind in stock tile2 tile1 shape2; do
  python3 build_metal.py "$kind" --source "$M1_SOURCE" --runtime "$(dirname "$M1_ENGINE")" --dest "$M1_BUILDS/metal-$kind" || exit 1
done
S="$M1_BUILDS/metal-stock"
T="$M1_BUILDS/metal-shape2"
python3 matrix.py --source "$M1_SOURCE" --out my-first-check "$(dirname "$M1_ENGINE")" "$S" "$M1_BUILDS/metal-tile2" "$S" "$M1_BUILDS/metal-tile1" "$S"
python3 matrix.py --source "$M1_SOURCE" --out my-scoped-check "$S" "$T" "$S" "$T" "$S"
```

For the **verification** runs only, `clean:` means another unmodified `stock` Metal backend placed in its own `metal-clean` directory, not an experimental kernel. The rest of the pinned runtime is unchanged. Reproduce this specific backend in a new directory:

```sh
python3 build_metal.py stock --source "$M1_SOURCE" --runtime "$(dirname "$M1_ENGINE")" --dest "$M1_BUILDS/metal-clean"
```

The two unmodified backend builds produced the same file SHA-256 (`ca98aa791176d6ff43e15aa8255bf67e49ec4007255d86518207759777874205`, `evidence/backend-manifests.json`, keys `stock` and `clean`). The server check requires the intended library to be the only mapped Metal backend. Check the ledger's `mapped` event as well as load time; equal warm rates do not imply equal start times.

The build reads the pinned [source lists and embedding rules](https://github.com/ggml-org/llama.cpp/blob/b4db4ebf88c515e9d525c4065748741e0912e829/ggml/src/ggml-metal/CMakeLists.txt). Upstream license: `GGML-LICENSE.txt`. Only build files you trust; this is not an installer or a redistributable binary.
