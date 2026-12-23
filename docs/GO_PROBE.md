# Go callers · first feasibility result

2026-12-23, macOS arm64, Apple Clang 21, Blood 0.0.19. The release archive matched the [published digest](PROOF_OF_CONCEPT.md). The release contains a pure Blood parser and BSTB v2 loader. No Go table or production table generator was found in the release tree. This run used the native grammar instead. Pure Blood parsing remains unverified.

The [adapter](../native/go.c) walks a Tree-sitter cursor and returns five integers per relevant node. Blood keeps package and definition counts, parameter names and a reverse map from spelling to candidate locations. The parser tree is freed after each file. Inputs are explicit trusted UTF-8 files from one package. Supply each file once. No repository discovery or target code execution.

[Acceptance script](../tests/callers.sh) checks two-file lookup in both orders, misleading strings and comments, selectors, nested function literals, direct parameter shadowing, UTF-8 offsets, missing and duplicate definitions, invalid files and a callee rename. The rename starts a fresh process. This does not test incremental invalidation.

A separate local check on Go 1.26.2 src/path/path.go (Go Authors, BSD-3-Clause, input only, SHA-256 0a5024c364387eeea9ab5fe0b285f0d62355e8cd181cdbddfdfa227f6916d94c) found Clean in Join at line 172 and Dir at 225. Both were confirmed against the source.

## Boundaries

- Only bare identifier calls inside top-level functions. Methods, closures, explicit generic instantiations and selectors are omitted. Inputs must share one directory and package name. There is no type resolution, build tag evaluation or complete lexical scoping. Local variables shadowing the target may give false positives. Results are syntax candidates, never confirmed semantic edges.
- Each file has room for 13,107 records. Larger results fail the invocation. This limit does not bound input file size or native parser memory. Do not use on untrusted inputs.
- The observed Mach-O executable links only the system library dynamically. Other hosts, sanitizers, review, resource gates and full P0–P3 are pending.
