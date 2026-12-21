# Reproducing a result or proposing a change

This is a review candidate. No ownership or contribution terms have been selected. Do not submit third-party material, personal prompts, model weights, binaries or private logs. An owner must choose a license and a destination before accepting external contributions.

1. Start from the exact archive. Save its digest, Python version and the output of `python3 -I -S -B verify.py` from a clean extraction. State separately whether you reanalyzed the recorded data or ran the model.
2. For a hardware run, record chip and GPU core count, memory, OS build, AC negotiation, battery change, power mode, input asset digests, engine revision, normalized settings and actual backend identity. Do not include a serial number, home path, account identifier, network inventory or request contents. A single comparison should change one setting.
3. Freeze task inputs, seeds, expected answers, repetitions, order, time budget, memory reserve and stop conditions before measuring. Keep warm-ups, unsuccessful lifetimes and warnings in the evidence. Do not edit the existing fixture or ledger to make an experiment pass. Submit a separate result set and flag any changed setting, prompt, build or measurement procedure.
4. Report time to the first generation event, first visible answer and completion. Include real token counters, generated reasoning versus visible counts, warmed medians and ranges, failures and both neighboring controls. Disclose reuse. A correct earlier finish can come from less work, even when generation is slower.
5. Explain how each answer was checked. Never execute untrusted model output on a host. Include a regression test that fails before a harness fix and passes after it. A syntax check or exact match on a previously graded answer is not a fresh general-purpose correctness test.
6. Before sharing, review every file and diff. No account credentials, private input text, hidden reasoning, unredacted command lines, contacts, telemetry identifiers or network information. A digest is not a safe substitute for a sensitive input. Preserve upstream notices. Verify rights to any new fixture.

A useful negative report gives the attempted change, stop reason, last trustworthy measurement and what remained untested. The purpose is to make a result easy to challenge, not to maintain a leaderboard.
