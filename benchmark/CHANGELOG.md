# Release notes · Glimmer M1 v0.1

Distribution changes from the review copy: updated CHANGELOG, CONTRIBUTING, LIMITATIONS, PROVENANCE, README and REPRODUCE in this directory and refreshed SHA256SUMS. Added root licensing, attribution and release notes and revised the root README. No measurement, code, test, fixture, grading rule or frozen input changed in this revision. The [earlier privacy substitution](PROVENANCE.md#measurement-source-versus-distribution-copy) remains documented.

A one-user benchmark and offline evidence viewer for Muse-Glimmer-1.5-30B-INT4 on one M1 Max. It does not install or tune a running service. No weights, server binaries, Python environments or generated reasoning are included.

- **Discovery:** preserved the original event ledger, excluded attempts, setting comparisons, source and hardware pins, public fixtures and seven reproducible tables. The packaged source selection has its own manifest.
- **Confirmation:** separated the new locked roster, admission checks, request evidence, power observations, failure register and nine derived files from the historical scorecard. [The roster](confirmation/roster.csv) records what actually ran. A protocol or test file alone is not a result.
- **Review:** added a model-free replay command, exact-path and file integrity checks, a bounded arithmetic grader and a distinction between matching a known SQL fingerprint and executing a new query. There is no general-purpose code sandbox.
- **Packaging:** replaced one offline parser example with invented data after measurement and derived a separate integrity list and verifier pin. No change to the measurement, guards or grades. See [the exact boundary](PROVENANCE.md#measurement-source-versus-distribution-copy).

## Status of the follow-up

Of 31 planned processes, 27 started and closed. Four were never started after the first process missed the loaded-power check. Of 168 recorded responses, six were excluded along with that process, 11 SQL answers could not be verified and 151 met their particular checks. These include repetitions and syntax-only checks: **not an aggregate accuracy score**. The planned two-sequence timing result is unavailable. [See the register](confirmation/roster.csv), [exceptions](confirmation/failures.csv) and [summary](confirmation/report.json).

- All six code traces finished sooner with low / 256 despite a lower generation rate. Both settings solved six restricted arithmetic tasks. The file-edit comparison did not qualify.
- Reusing the PEP 8 prefix saved more time here than changing first-read settings. A later short code control was materially slower despite matching visible answers.
- The new 261,052-token retrieval finished correctly in 63:42. The separate 20-response coding series slowed by 14% between the first and last five server-rate medians.

See the [results and row links](README.md). This is same-machine self-review, not independent replication. No default change, production qualification, multi-user or full-context soak claim.

Read [limitations](LIMITATIONS.md) and [provenance](PROVENANCE.md). Original software and documentation use the [MIT license](../LICENSE). Upstream licenses and model terms are separate.
