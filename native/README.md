# Native parser probes

Build inputs only, no vendored dependencies. Preserve MIT copyright and permission texts from all three Tree-sitter LICENSE files when distributing the binary. Review linked Blood runtime notices before redistribution.

- [Tree-sitter 0.25.10](https://github.com/tree-sitter/tree-sitter/tree/da6fe9beb4f7f67beb75914ca8e0d48ae48d6406), MIT, Max Brunsfeld.
- [Go grammar 0.25.0](https://github.com/tree-sitter/tree-sitter-go/tree/1547678a9da59885853f5f5cc8a99cc203fa2e2c), MIT, Max Brunsfeld. Generated parser ABI 15.
- [Unicode Character Database 15.0.0](https://www.unicode.org/Public/15.0.0/ucd/), Unicode License V3, Unicode, Inc. The uppercase table is compiled into the binary, so ship the [notice](../docs/UNICODE-LICENSE.txt) with it. See [graph extensions](../docs/GRAPH_EXTENSIONS.md) for the generator.
- [Blood 0.0.23](https://github.com/anomalyco/blood/tree/v0.0.23), MIT with component notices. The license is still MIT, and the notices added to THIRD-PARTY-NOTICES.md since 0.0.19 concern Blood's pkg/ui and the Unicode data of std/url. Vena uses neither. See [research](../docs/RESEARCH.md).
- [TypeScript and TSX 0.23.2](https://github.com/tree-sitter/tree-sitter-typescript/tree/f975a621f4e7f532fe322e13c4f79495e0a7b2e7), MIT, Max Brunsfeld (2017). Both generated parsers use ABI 14. Include the repository LICENSE for the parsers, scanners and shared header.

The third probe uses [bsqlite at Blood v0.0.23](https://github.com/anomalyco/blood/tree/f3fc22cb0beab5bef698feaf274a7d472deb61af/pkg/bsqlite) directly. MIT, Copyright (c) 2026 Anomaly. Preserve the license and applicable Blood notices. The package manifest has no runtime dependencies. The optional C ABI and SQLite oracle are excluded. This is a local feasibility test, with no redistribution clearance implied.

The MCP probe uses [jsonrpc at Blood v0.0.23](https://github.com/anomalyco/blood/tree/f3fc22cb0beab5bef698feaf274a7d472deb61af/pkg/jsonrpc) for JSON-RPC envelopes. MIT, Copyright (c) 2026 Anomaly. Preserve license and applicable notices. The package has no dependencies or capability grants.
