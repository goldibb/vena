# PARSERS — offline code intelligence design research

Research date: 2026-12-23. Scope: design only. Public upstream sources inspected via
GitHub API, raw file fetches (README/LICENSE/package.json/tree-sitter.json/src listings).
No code copied, built, installed, or benchmarked; no private repos accessed.

## Evidence table

| Component | Primary source | License | External scanner | Availability / install | Key pitfalls |
|---|---|---|---|---|---|
| tree-sitter core | [tree-sitter/tree-sitter](https://github.com/tree-sitter/tree-sitter) | MIT | n/a (pure-C runtime) | CLI: `cargo binstall tree-sitter-cli`, `cargo install --locked`, prebuilt releases, npm `tree-sitter-cli` | `generate` needs `node` on PATH; test/parse need a C/C++ compiler |
| Go grammar | [tree-sitter/tree-sitter-go](https://github.com/tree-sitter/tree-sitter-go) | MIT | No — `src/` has only `grammar.json`, `node-types.json`, `parser.c` | npm `tree-sitter-go` 0.25.0; peer `tree-sitter` ^0.25.0; `node-gyp-build` with prebuilds | Source fallback build needs toolchain + Python |
| JavaScript grammar | [tree-sitter/tree-sitter-javascript](https://github.com/tree-sitter/tree-sitter-javascript) | MIT | Yes — `src/scanner.c` | npm `tree-sitter-javascript` 0.25.0; peer `tree-sitter` ^0.25.0 | Scanner requires C compiler when building from source |
| TypeScript + TSX grammars | [tree-sitter/tree-sitter-typescript](https://github.com/tree-sitter/tree-sitter-typescript) | MIT | Yes — `typescript/src/scanner.c`, `tsx/src/scanner.c`, shared `common/scanner.h` declared as `external-files` in `tree-sitter.json` | npm `tree-sitter-typescript` 0.23.2; peer `tree-sitter` ^0.21.0; dev CLI ^0.24.4; depends on `tree-sitter-javascript` ^0.23.1 for queries | Repo restructured: grammars live in `typescript/` and `tsx/` subdirs (plus `flow`); version skew between CLI 0.24 and peer binding ^0.21 |
| C# grammar | [tree-sitter/tree-sitter-c-sharp](https://github.com/tree-sitter/tree-sitter-c-sharp) | MIT | Yes — `src/scanner.c` | npm `tree-sitter-c-sharp` 0.25.0; peer `tree-sitter` ^0.25.0; dev CLI ^0.27.3 | CLI 0.27 vs peer binding ^0.25 skew |
| Blood grammar (canonical) | [anomalyco/tree-sitter-blood](https://github.com/anomalyco/tree-sitter-blood) (mirror of `anomalyco/blood` `editors/tree-sitter`) | MIT | Yes — `src/scanner.c` declared as `external-files` | npm `tree-sitter-blood` 0.1.0; scope `source.blood`, file-type `blood` | No Node/Rust/Go bindings enabled in `tree-sitter.json` (`bindings` all false); upstream compiler repo is [anomalyco/blood](https://github.com/anomalyco/blood) |
| Blood grammar (legacy) | [LegacyCodeHQ/tree-sitter-blood](https://github.com/LegacyCodeHQ/tree-sitter-blood) (grammar in `tree-sitter-blood/` subdir of a tooling monorepo) | Apache-2.0 | No — `src/` has `parser.c` + `grammar.json`, no `scanner.c`/`scanner.cc` | npm `@legacycodehq/tree-sitter-blood` 0.0.2; peer `tree-sitter` ^0.25.0; dev CLI 0.27.1 | README explicitly marks it legacy and directs new integrations to Anomaly's grammar |
| SCIP protocol | [scip-code/scip](https://github.com/scip-code/scip) (moved from `sourcegraph/scip`, HTTP 301) | Apache-2.0 | n/a | `scip.proto` + Go/Rust bindings, generated TS/Haskell bindings; `scip` CLI v0.10.0 (`lint`, `print`, `stats`, `test`, `expt-convert`) | Old `sourcegraph/scip` URLs redirect; pin new org |
| scip-go | [scip-code/scip-go](https://github.com/scip-code/scip-go) (moved from `sourcegraph/scip-go`, HTTP 301) | Apache-2.0 | n/a | `go install github.com/scip-code/scip-go/cmd/scip-go@latest` | Stdlib navigation needs `--go-version` plus manual indexing of `golang/go`; non-`go.mod` builds via `GOPACKAGESDRIVER` lose cross-repo navigation |
| scip-typescript | [sourcegraph/scip-typescript](https://github.com/sourcegraph/scip-typescript) | Apache-2.0 | n/a | `npm install -g @sourcegraph/scip-typescript` 0.6.2 | Requires Node >= 22.23.4 (README: v22/v24 supported); project deps must be installed first; JS projects need `--infer-tsconfig` + `@types/*`; workspaces need `--yarn-workspaces`/`--pnpm-workspaces`/`--npm-workspaces`; Svelte needs `svelte-kit sync` |
| scip-dotnet | [sourcegraph/scip-dotnet](https://github.com/sourcegraph/scip-dotnet) | Apache-2.0 | n/a | `dotnet tool install --global scip-dotnet` (needs .NET 8 SDK) or Docker image `sourcegraph/scip-dotnet`; covers C# and VB | README is lowercase `readme.md`; update via `dotnet tool update --global scip-dotnet` |

## Cross-cutting installation pitfalls

- **Version skew**: grammar dev CLIs range 0.24–0.27 while Node peer bindings ask for
  `tree-sitter` ^0.21–^0.25. Pin a matching CLI/runtime set; generated `parser.c` ABI must
  match the embedding runtime.
- **External scanners** (JavaScript, TS, TSX, C#, anomalyco Blood) need a C/C++ compiler
  when building from source; Go and legacy Blood grammars are pure generated parsers.
- **Repo moves**: `sourcegraph/scip` and `sourcegraph/scip-go` now 301 to `scip-code/*`;
  old import/install paths should be updated.
- **npm installs** run `node-gyp-build`: prebuilt binaries are shipped (`prebuilds/**`),
  with source compilation as fallback.
- **Research environment**: unauthenticated GitHub API allows 60 req/hr per IP and was
  exhausted mid-research; raw file fetches were used instead.

## Unknowns / not verified

- Whether prebuilt Wasm artifacts (`*.wasm` in package `files`) embed external scanners.
- `anomalyco/blood` release cadence. See [release checks](RESEARCH.md) for licensing.
- scip-dotnet VB support maturity; exact .NET version requirements beyond the .NET 8 statement.
- Full tree-sitter CLI-vs-runtime ABI compatibility matrix.
- npm registry installability of every package (manifests inspected, no installs performed per scope).
- Whether the legacy LegacyCodeHQ Blood grammar still receives fixes.

## Primary links

- https://github.com/tree-sitter/tree-sitter (MIT)
- https://github.com/tree-sitter/tree-sitter-go (MIT)
- https://github.com/tree-sitter/tree-sitter-javascript (MIT)
- https://github.com/tree-sitter/tree-sitter-typescript (MIT)
- https://github.com/tree-sitter/tree-sitter-c-sharp (MIT)
- https://github.com/anomalyco/tree-sitter-blood (MIT, canonical Blood grammar)
- https://github.com/anomalyco/blood (Blood compiler + first-party tooling)
- https://github.com/LegacyCodeHQ/tree-sitter-blood (Apache-2.0, legacy Blood grammar)
- https://github.com/scip-code/scip (Apache-2.0, SCIP protocol + CLI)
- https://github.com/scip-code/scip-go (Apache-2.0)
- https://github.com/sourcegraph/scip-typescript (Apache-2.0)
- https://github.com/sourcegraph/scip-dotnet (Apache-2.0)
