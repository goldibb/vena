# Blood (anomalyco/blood) — offline code-intelligence research

Evidence for Vena's offline Blood code intelligence design. Research only: no builds, installs,
benchmarks, or code copied from the repo.

- **Research snapshot:** `2415b3b9de9e97de371f15f96aba0fd42e25aa22` ("refactor(ui): migrate remaining
  unlocked ui.App callers to *_with helpers (#2250)")
- **Method:** raw.githubusercontent.com fetches plus a temporary shallow checkout of the public
  repo at that commit; all claims below cite primary sources at that commit.
- **Link base:** `https://github.com/anomalyco/blood/blob/2415b3b9de9e97de371f15f96aba0fd42e25aa22/`

## Repo-level facts

| Fact | Evidence |
|---|---|
| License | MIT, "Copyright (c) 2026 Anomaly" — [LICENSE](https://github.com/anomalyco/blood/blob/2415b3b9de9e97de371f15f96aba0fd42e25aa22/LICENSE) |
| Maturity | "Blood is early pre-alpha and will change a lot, with no backward compatibility before 1.0"; crypto/TLS unaudited — [README.md](https://github.com/anomalyco/blood/blob/2415b3b9de9e97de371f15f96aba0fd42e25aa22/README.md) |
| Skill file | `skills/blood/SKILL.md` describes a store-backed `.blood` language (`.blood/store`, `--db`/`$BLOOD_DB`), an edit → `blood test` inner loop, a `blood check` + `blood lint` finish gate, and a v0.0.19 syntax snapshot — [SKILL.md](https://github.com/anomalyco/blood/blob/2415b3b9de9e97de371f15f96aba0fd42e25aa22/skills/blood/SKILL.md) |
| Third-party notices | [THIRD-PARTY-NOTICES.md](https://github.com/anomalyco/blood/blob/2415b3b9de9e97de371f15f96aba0fd42e25aa22/THIRD-PARTY-NOTICES.md); relevant entry: `pkg/tree_sitter/scanner.blood` JS external scanner ported from tree-sitter-javascript (MIT, © 2014 Max Brunsfeld) |
| Package maturity tags | `pkg/README.md` marks `graph`, `git`, `jsonrpc` as "early"; `tree_sitter` self-describes as `alpha`; `bsqlite`, `proto`, `verify` carry no early tag — [pkg/README.md](https://github.com/anomalyco/blood/blob/2415b3b9de9e97de371f15f96aba0fd42e25aa22/pkg/README.md) |

## Package evidence table

Test counts are `*_tests.blood` files found recursively under each `pkg/<name>/` at the pinned
commit (existence only — suites were not executed; no builds allowed).

| Package | Exists | API surface (from own README/package.blood) | Maturity | Tests (code / test files) | FFI | Key limitations | Primary links |
|---|---|---|---|---|---|---|---|
| `tree_sitter` | yes | Incremental GLR parser runtime for Tree-sitter ABI 14/15 `.bstb` v2 tables; full CSTs, COW edits, `TSQuery` engine, external-scanner interface | `alpha` (own README); not tagged early in pkg/README | 9 / 2 | None: "zero FFI, zero `unsafe`", `deps: []`; only pure-Blood JS scanner bundled | No min-cost error recovery (panic-mode instead), no non-contiguous ranges, UTF-8 only, no runtime grammar compilation (tables pre-extracted), scanners beyond JS missing | [README](https://github.com/anomalyco/blood/blob/2415b3b9de9e97de371f15f96aba0fd42e25aa22/pkg/tree_sitter/README.md), [package.blood](https://github.com/anomalyco/blood/blob/2415b3b9de9e97de371f15f96aba0fd42e25aa22/pkg/tree_sitter/package.blood) |
| `graph` | yes | `DiGraph`/`UnGraph` + CSR variants; BFS/DFS, components, cycle detection, Dijkstra/bidirectional/A*/Bellman-Ford, toposort, iterative Tarjan SCC | "early" (pkg/README) | 6 / 3 | None: "no FFI, zero `unsafe`", `caps: []` | u32 node/edge IDs; swap-remove invalidates saved IDs, no generational graph; no all-pairs, MST, or max-flow | [README](https://github.com/anomalyco/blood/blob/2415b3b9de9e97de371f15f96aba0fd42e25aa22/pkg/graph/README.md), [package.blood](https://github.com/anomalyco/blood/blob/2415b3b9de9e97de371f15f96aba0fd42e25aa22/pkg/graph/package.blood) |
| `bsqlite` | yes | Pure-Blood SQLite 3 reader/writer: `Database.open`/`open_rw`, typed `query_params`, transactions/savepoints, WAL, FTS5, JSON1; C ABI via `bsqlite.cabi` | Not tagged early; largest package here | 148 / 107 | Core: no `unsafe`. Optional C/Wasm ABI isolated in `pkg/bsqlite/cabi` (`@export` cdylib, `blood_sqlite.h`); `pkg/bsqlite/ffi/` implements those entry points; `compat/` holds a C11 libsqlite3 shim for oracle testing only | Unsupported SQL includes `WITH RECURSIVE`, RIGHT/FULL/NATURAL joins, REGEXP, non-FTS5 virtual tables, UTF-16, ATTACH, ANALYZE, EXPLAIN; writes need UTF-8/schema format 4/no auto-vacuum; `open*_trusted` skips admission for caller-vouched files | [README](https://github.com/anomalyco/blood/blob/2415b3b9de9e97de371f15f96aba0fd42e25aa22/pkg/bsqlite/README.md), [package.blood](https://github.com/anomalyco/blood/blob/2415b3b9de9e97de371f15f96aba0fd42e25aa22/pkg/bsqlite/package.blood), [cabi README](https://github.com/anomalyco/blood/blob/2415b3b9de9e97de371f15f96aba0fd42e25aa22/pkg/bsqlite/cabi/README.md) |
| `sqlite` | **NO** | — | — | — | — | No `pkg/sqlite/` directory exists at this commit. SQLite support lives in `bsqlite`, `bsqlite.cabi`, and the typed layer `pkg/sql/sqlite` (depends on `bsqlite`) | [pkg listing](https://github.com/anomalyco/blood/blob/2415b3b9de9e97de371f15f96aba0fd42e25aa22/pkg), [sql.sqlite package.blood](https://github.com/anomalyco/blood/blob/2415b3b9de9e97de371f15f96aba0fd42e25aa22/pkg/sql/sqlite/package.blood) |
| `git` | yes | Read-only local Git: repo discovery, index v2–v4, loose/packed objects, refs, rev parsing/DAG, diffs via `pkg/diff`, status with `.gitignore` via `pkg/walk` | "early" (pkg/README) | 12 / 5 | No own FFI, zero `unsafe`, zero shell-outs; deps `diff` and `walk` carry `allow_ffi: true` (they declare FFI); `caps: [.Env, .Fs]` | Read-only local only (no transport); split-index (`link`) and sparse-directory (`sdir`) extensions refused; `.idx` v1 and multi-pack-index unimplemented; `reftable` unimplemented | [README](https://github.com/anomalyco/blood/blob/2415b3b9de9e97de371f15f96aba0fd42e25aa22/pkg/git/README.md), [package.blood](https://github.com/anomalyco/blood/blob/2415b3b9de9e97de371f15f96aba0fd42e25aa22/pkg/git/package.blood) |
| `jsonrpc` | yes | Transport-independent JSON-RPC 2.0 codec, typed IDs, error objects, batch processor, sans-I/O client/server | "early" (pkg/README) | 6 / 2 | None: zero FFI, `caps: []`, `deps: []` | IDs distinguish i64, strings, null and omitted IDs; client/server synchronous sans-I/O — async, cancellation, timeouts, and framing belong to the transport layer (e.g. `compiler/lsp`) | [README](https://github.com/anomalyco/blood/blob/2415b3b9de9e97de371f15f96aba0fd42e25aa22/pkg/jsonrpc/README.md), [package.blood](https://github.com/anomalyco/blood/blob/2415b3b9de9e97de371f15f96aba0fd42e25aa22/pkg/jsonrpc/package.blood) |
| `proto` | yes | Bounded Protobuf wire codecs: `Writer`/`Reader`, typed field helpers, packed fields, unknown-field retention; codegen in `proto.gen` (invoked by `apps/bproto`) | Not tagged early | 24 / 14 (incl. `gen/`) | None: "no capabilities, no FFI and no I/O", `caps: []` | Wire codecs only — no schema parser/generator inside `proto` itself; bounded reader limits (`max_message_bytes`) | [README](https://github.com/anomalyco/blood/blob/2415b3b9de9e97de371f15f96aba0fd42e25aa22/pkg/proto/README.md), [package.blood](https://github.com/anomalyco/blood/blob/2415b3b9de9e97de371f15f96aba0fd42e25aa22/pkg/proto/package.blood) |
| `verify` | yes | Property testing, model checking, linearizability, conformance/refinement, simulation; `Spec<M,S,A>` bound once, driven by engines (`space`, `liveness`, `conform`, `linear`, `conc`, `pbt`, `compare`, `run`) | Not tagged early | 20 / 20 | None for library: `caps: []`; `test_caps: [.Clock, .Env, .Stdio]` | Exploration bounded (`MaxStates`/`MaxDepth` → `Bounded`/`Unknown`); shrinking heuristic, witnesses not guaranteed minimal; folded spaces cannot prove liveness | [README](https://github.com/anomalyco/blood/blob/2415b3b9de9e97de371f15f96aba0fd42e25aa22/pkg/verify/README.md), [package.blood](https://github.com/anomalyco/blood/blob/2415b3b9de9e97de371f15f96aba0fd42e25aa22/pkg/verify/package.blood) |

## Relevance to offline Blood code intelligence (design notes)

- **Parsing:** `pkg/tree_sitter` (alpha) is the only Tree-sitter runtime; it consumes pre-extracted
  `.bstb` v2 tables, so offline indexation needs a table-extraction step that is not in these packages.
- **Repo mining:** `pkg/git` (early, read-only) covers index/objects/refs/rev/diff/status — enough for
  offline history analysis, not for remotes.
- **Symbol/graph structure:** `pkg/graph` (early) can hold call/definition graphs in memory.
- **Local data:** `pkg/bsqlite` can serve as an embedded offline store; `pkg/jsonrpc` matches the
  LSP framing use in `compiler/lsp` (transport layer is separate).
- **Verification of generated indexers:** `pkg/verify` provides property/model checking.

## Licensing summary

- The seven present packages fall under the repo-wide MIT license [LICENSE](https://github.com/anomalyco/blood/blob/2415b3b9de9e97de371f15f96aba0fd42e25aa22/LICENSE).
- `pkg/tree_sitter/scanner.blood` incorporates a MIT-licensed port of tree-sitter-javascript's
  `src/scanner.c` — notice in [THIRD-PARTY-NOTICES.md](https://github.com/anomalyco/blood/blob/2415b3b9de9e97de371f15f96aba0fd42e25aa22/THIRD-PARTY-NOTICES.md).
- `pkg/bsqlite/compat/` contains a C11 shim against the system `libsqlite3` for oracle testing; it is
  not part of the pure-Blood library path.

## Explicit unknowns

1. **`pkg/sqlite` does not exist** at the research snapshot; any design assuming that package name must
   use bsqlite, sql.sqlite or a separate native adapter.
2. **Test suites were not executed** (no builds/installs allowed); test-file counts show presence,
   not pass status, at this commit.
3. **bsqlite provenance:** THIRD-PARTY-NOTICES.md has no entry for SQLite itself; whether
   `pkg/bsqlite` derives from SQLite C code is not documented there.
4. **Version alignment:** This snapshot differs from the compiler pin. See [release checks](RESEARCH.md).
5. **`proto` codegen** lives in `pkg/proto/gen` + `apps/bproto`; its maturity was not assessed here.
