# Contributing

During design, propose a small reproducible scenario, the evidence a user should see and one case where the answer must remain unknown. Link the relevant decision record. Discuss licensing with the maintainer before submitting code.

After approval, use a separate checkout and set it up as the [quick start](README.md#quick-start) shows. Agree on fixture ownership before implementation. Keep adapters independent of storage and transports. Include a regression test, expected output, dependency provenance, test commands, failures and limitations in a focused change. Flag format changes and provide a rebuild path. Never attach commercial repository samples or local indexes.

Check relative Markdown links and run `git diff --check` for documentation. For code, follow the [test gates](docs/TESTING.md). Both reviewers must try to falsify freshness and attribution. Follow the [acceptance gate](AGENTS.md#acceptance-gate) for designs and code before integration.
