# Contributing to Nerva X

Use Python 3.12 or 3.13 and Node 24. Install dependencies as described in the README. Run `python -m pytest -q`, `npm run typecheck`, `npm run build` and `npm run test:e2e` before proposing changes. The Python commands refer to your configured virtual environment.

Preserve existing behavior and add focused tests for correctness/security changes. Never execute uploaded or downloaded repository code on the host. Tests that exercise source execution must use trusted built-in fixtures or a separately validated sandbox.

Separate observed facts, predictions and hypotheses. Model and benchmark contributions must include data provenance, revision hashes, split membership, runtime requirements and measured results. Synthetic test fixtures must never be presented as real-world evaluation. Keep source references with explanations and preserve a clearly identified baseline when models are absent.

Use one repository, clear PR descriptions and the existing product name. Do not commit private source snapshots, credentials, local databases, model weights or test recordings containing private data. Report security issues privately to the repository maintainer using GitHub private vulnerability reporting when a canonical repository has been configured.
