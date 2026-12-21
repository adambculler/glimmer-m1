# Attribution and scope

Glimmer M1 packages an experiment, not a model or a new inference engine. The [MIT license](LICENSE) covers original project software and documentation, including original test code. Third-party components retain their own terms. This license does not grant rights in models, third-party fixtures or model outputs. Measurement records are supplied as evidence, not as a separately licensed dataset.

| Source | Use and notice |
|:---|:---|
| Sybil Solutions contributors | The inference optimisation method informed the experimental controls and qualification procedure. [MIT notice](benchmark/fieldbench/SYBIL-LICENSE.txt). |
| The ggml authors | llama.cpp and Metal implementation references. [MIT notice](benchmark/fieldbench/GGML-LICENSE.txt). No runtime binaries included. |
| Meta | Muse-Glimmer-1.5-30B-INT4 and associated draft and vision files were evaluated, not redistributed. [File fingerprints](benchmark/fieldbench/weights.sha256). Consult the applicable terms separately. |
| Apache License 2.0 | [Document fixture](benchmark/fieldbench/data/apache-2.0.txt), not the project license. |
| Guido van Rossum, Barry Warsaw and Alyssa Coghlan | [PEP 8 fixture](benchmark/fieldbench/data/pep-0008.rst). The source declares public domain. Author email addresses were removed. |

See [provenance, pinned sources and model terms](benchmark/PROVENANCE.md) for specific revisions and [the distribution-copy disclosure](benchmark/PROVENANCE.md#measurement-source-versus-distribution-copy) for the privacy substitution in an offline test. The original study is preserved under its working name, M1 Max Fieldbench. No endorsement is implied.
