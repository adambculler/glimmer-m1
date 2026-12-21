# Glimmer M1 v0.1

This first release brings together settings, test inputs, grading rules and recorded results for Muse-Glimmer-1.5-30B-INT4 on a single Apple M1 Max. The [quick start](README.md#check-the-results) rechecks the evidence without loading a model.

- Compare time to a finished answer with generation speed. On six Python traces Quick cut the median wait by 27.1% despite generating fewer tokens per second. Baseline ran first. Both reasoning effort and microbatch changed.
- See what happened with drafting on, off and on again under otherwise matched task settings. This is a separate comparison, not a ranking against other machines.
- Inspect [excluded attempts](benchmark/confirmation/failures.csv), [sustained slowdown, retrieval and correctness results](benchmark/README.md). Quick missed the startup limit. An isolated long read does not establish reliability. The baseline remains the reference.

The original discovery and follow-up datasets retain their separate denominators and checksums. This version covers only those datasets. It neither ships a model nor changes your server. [Original change log](benchmark/CHANGELOG.md) · [Rights and credits](NOTICE.md)
