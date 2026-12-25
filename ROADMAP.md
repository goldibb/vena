# Proposed delivery plan

## From five working probes to the first preview

The [concurrency probe](docs/CONCURRENCY_PROBE.md) completed the fifth experiment. Keep Blood 0.0.23, Tree-sitter, bsqlite and atomic publication per checkout. A refresh copies the database. On 2026-12-25 revision `6ffa6b9` was measured with Blood 0.0.19 on one Apple silicon Mac with 1000 synthetic TypeScript files of 20 functions each. The first index took 4.5 s, an unchanged refresh 0.8 s and a refresh after one edited file 7.1 s, with 112 MB of peak memory and a 401 MB database. The previous revision `7f61c16` needed 35.4 s, 29.6 s and 41.4 s, with 110 MB and 401 MB. Larger and real checkouts have not been measured. The five probes cover a narrower scope than the original feasibility gates, particularly language coverage and crash testing.

1. **Current foundation** — [local explanations and optional traces](docs/DIAGNOSTICS.md) for indexing and caller queries. Keep normal results stable. Verify stale snapshots, publication failures, retry accounting and checkout isolation with synthetic fixtures.
2. **[Discovery](docs/DISCOVERY.md) implemented** — build a manifest per worktree with ignore rules and exclusion counters. Explicit file mode remains available.
3. **[Graph foundations](docs/SYMBOL_GRAPH_PLAN.md) integrated** — scoped indexes persist symbol identities and evidence for Go and web declarations, definitions, references and calls. Distinguish unsupported constructs from ambiguous and missing targets.
   [Search and Symbol](docs/SEARCH_SYMBOL_PLAN.md) are integrated as scoped CLI commands. One independent Claude Opus 5.6 review accepted `129ab90` under the temporary single-reviewer rule in [AGENTS.md](AGENTS.md).
4. **Context prototype and graph extensions** — [graph extensions](docs/GRAPH_EXTENSIONS.md) are integrated: verified signature spans, visibility and bounded ordered reads. The Context prototype, which validates selection on synthetic records, is paused. Impact implementation is deferred.
   One independent Claude Opus 5.6 reviewed the extensions under the temporary single-reviewer rule. Its last check, at `03f7ea5`, gave correctness PASS and maintainability FAIL for one inexact test comment. On 2026-12-24 the owner ended the review rounds at that point. The comment and one word in the documentation were then corrected and all gates rerun, without another review. This is an exception to the acceptance gate for this change only.
   Refresh speed stage 1 is integrated: an unchanged refresh publishes nothing and rows are written in batches. Claude Opus 5.6 and Gemini Neon reviewed it independently. At `4ac4eb4` both gave correctness PASS and maintainability FAIL because two new tests compared row numbers without an `ORDER BY`. `d8d753b` fixes those tests without changing the program. On 2026-12-25 the owner accepted it without another review, after a rerun of all gates. This is an exception to the acceptance gate for this change only.
   The move to Blood 0.0.23 was reviewed at `52395ab`. Claude Opus 5.6 gave FAIL for correctness and maintainability, Gemini Neon gave PASS and FAIL. Neither found a defect in the program or the pins. Every finding concerned documentation or comments and is fixed in `95305e9`, which builds the same binary. On 2026-12-25 the owner accepted it without another review, after a rerun of all gates.
   Refresh speed stage 2, compact storage, is implemented and waits for its review. The [index format](docs/INDEX_FORMAT.md) stores numbers instead of repeated texts. Public output and IDs stay the same. An index with 1000 synthetic TypeScript files of 20 functions shrinks from 171 to 25 MB, and from 260 to 30 MB when most calls bind. With bound calls the first index takes 1.9 s instead of 5.0 s, an unchanged refresh 0.4 s instead of 0.8 s and a refresh after one edited file 1.7 s instead of 8.1 s, with 97 MB of peak memory instead of 126 MB. Without bound calls an unchanged refresh takes 0.35 s as before. All values come from one Apple M4 Mac with Blood 0.0.23. [Searches](docs/SEARCH_SYMBOL_PLAN.md) no longer read the facts of files they do not return, which the owner approved on 2026-12-25. A refresh still computes the whole graph again. Stage 4 will limit that to the changed part and needs no other format. Left for later: `--full` could replace a file in which an index key occurs twice. The engine refuses to write to it, now as before, and Vena says to delete it. The next change after stage 2 is about `callers`. It does not notice a lost or altered row of a call or definition, a lost entry of its name indexes, or an altered package name of a file, now as before. Its answer is then wrong or shorter without an error. It also says "snapshot outside checkout", and MCP says `STALE_INDEX`, if `graph_meta` lost its row, has two or names another root. A refresh checks that symbol and site numbers span the expected range. It can still keep damaged coverage and stream rows. Stage 4 must validate any data it reuses and account for gaps if it starts allocating nonconsecutive numbers. Owner decision of 2026-12-25: two cases in which this format notices less than the older one are also left for later. `callers` shows uses under the wrong file if two files exchanged their numbers in a damaged index. A stream row is missing from its own stream without an error if its tag, endpoint, key or index entry was altered. The condition is that stream rows are protected against this before any command reads them. The [index format](docs/INDEX_FORMAT.md#checks) lists what is checked.
5. **Preview and hardening** — align CLI and MCP contracts, verify installation and review a frozen revision. Defer dashboards, agent log ingestion and replay. Comparative benchmarks require a useful MVP and separate approval.

The [Blood parser experiment](docs/BLOOD_LANGUAGE_SUPPORT.md) runs separately from graph implementation. [Blood extraction](docs/BLOOD_EXTRACTION_PLAN.md) remains a proposal.

## Current work and integration order

Astra and Neon approved the written [Context](docs/CONTEXT_ENGINE_PLAN.md) and [Impact](docs/IMPACT_ANALYSIS_PLAN.md) plans and [graph read contract](docs/GRAPH_READ_CONTRACT.md) at `ecb25dc`. The [original review](docs/CONTEXT_IMPACT_REVIEW.md) records earlier objections. The current scope in [AGENTS.md](AGENTS.md) supersedes the initial research status for the following tracks.

| Track | Deliverable | Integration check |
|---|---|---|
| Search and Symbol | Scoped CLI queries | Integrated at `129ab90`. Graph changes must keep its regressions passing |
| Context prototype | In-memory Blood selector, stages 1–2 | Preserve both reasons for repeated calls, deterministic output and exact byte limits |
| Graph extensions | Publisher evidence and ordered cursors | Integrated. Later changes must keep rebuild parity, paging and existing readers passing |
| CLI and MCP design | Agent-facing requests, compact responses, errors and disclosure controls | Design review only. Preserve the current single-tool server |
| Real repository trial | Current `main` run on public Go and React checkouts, with answers checked by hand | Reproduce each defect as a synthetic failing case. No comparison with other tools |

Apply the [acceptance gate](AGENTS.md#acceptance-gate) to each final revision. Connecting the prototype to live files, exposing excerpts and implementing Impact require separate approval.

Vena indexes Go, TypeScript and TSX. It cannot index its own Blood source, so using Vena to develop Vena depends on [Blood extraction](docs/BLOOD_EXTRACTION_PLAN.md), which is still a proposal.

## Original planning estimates

No phase has shipped. Estimates are planning ranges in calendar weeks after approval with two active implementers, one integration owner drawn from that pair and timely independent review. They assume macOS arm64 first, prepositioned dependencies and no upstream compiler repair.

| Sequential milestone | Range | Exit |
|---|---|---|
| Feasibility | 48 hours | [P0–P3 decision](docs/PROOF_OF_CONCEPT.md) |
| Durable local index | 1–2 weeks | Repeatable discovery, Go facts, transactional refresh, M2/M3/M5 |
| First useful preview | 1–2 weeks | Go search, symbol, callers and context from CLI and MCP, M1/M4 on Go |
| Language expansion | 2–3 weeks | JS, TS, TSX imports and direct calls within documented subsets. Blood declaration and local call support. Fixture matrix per language |
| MVP hardening | 1–2 weeks | Bounded impact, packaging, diagnostics, installation on a second clean host, all M gates |
| Integration contingency | 1–2 weeks | Review fixes and clean rerun |

These slices total 6–11 weeks before toolchain setbacks and extra acceptance work. Reserve another 4–6 weeks for native integration, correctness gaps, resource limits and review. Plan 10–17 weeks after feasibility, roughly 12–18 weeks overall with setup and handoffs. Target a Go preview in 3–5 weeks. Re-estimate after P0–P3 and the first end-to-end Go edit. A compiler blocker breaks this estimate. C# is a parser probe only. No production reliability, Windows, cross-layer detection or performance guarantee in this range.

## Ownership after stable interfaces

Start with two owners as in the experiment. The seven lanes are responsibilities, not concurrent staffing commitments. Expand only when serialized facts and fixtures are stable. Suggested lanes below are independent file sets. Each owns matching tests under its own subtree.

| Owner | Proposed scope | Acceptance |
|---|---|---|
| Integration | root manifests, workspace, pipeline | P0, M5 and reproducible release |
| Grammar | native/parser, adapters/go, adapters/blood | P1 and span parity |
| Web | adapters/web | M1 JS/TS/TSX |
| Resolution | resolver, graph | M1 and invalidation closure |
| Data | native/db, storage | P2, M2/M3 |
| Agent interface | query, cli, mcp | P3, M4 |
| Independent QA | acceptance fixtures, replay | Rebuild oracle and failure minimization |

## Beyond MVP

Run separately approved task comparisons against GitNexus where licensed, Graphify, bctx and an unaided agent. Include CodeGraph if feasible. Measure index time and size, RAM, latency, impact recall and precision, tokens, elapsed task time and verified outcomes on matching revisions. Keep commercial corpora local and read-only.

Prioritize the largest measured gap. Candidates include SCIP import, Git changes, Echo/OpenAPI to React/Vite, ASP.NET and Dart/Flutter clients, PostgreSQL/sqlc/Goose, Python and Rust. Later compare base and edited test results in isolated trusted environments, check generated artifacts and explicit project policies, then coordinate overlapping symbols and contracts across worktrees. Defer continuous watchers, daemon, dashboard, embeddings and broad dead-code claims until justified.
