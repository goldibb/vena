# Competitors — offline code intelligence for agents

Design research for Vena. Public sources only: GitHub API metadata plus primary README/LICENSE/ARCHITECTURE
files fetched from `raw.githubusercontent.com` on **2026-12-23**. No builds, no installs, no benchmarks run;
all performance numbers below are self-reported by the projects and unverified. Star counts are point-in-time
API readings, not audited. No private repos used.

## Summary

| Project | Repo | License | Stars (API, 2026-12-23) | Approach | Vena relevance |
|---|---|---|---|---|---|
| GitNexus (upstream) | [abhigyanpatwari/GitNexus](https://github.com/abhigyanpatwari/GitNexus) | PolyForm Noncommercial 1.0.0 | 49,286 | Prebuilt knowledge graph (LadybugDB) + MCP/CLI/web UI | Closest feature-parity bar; license is a differentiation opening |
| gitnexus (fork) | [nxpatterns/gitnexus](https://github.com/nxpatterns/gitnexus) | PolyForm Noncommercial 1.0.0 | 198 | Fork of the above | Not an independent competitor; see relationship note |
| bctx | [saadel/bctx](https://github.com/saadel/bctx) | MIT | 0 (created 2026-12-23) | Single-binary Blood tool, SQLite+FTS5, 4 MCP tools | Closest sibling: same Blood ecosystem, same target niche |
| Serena | [oraios/serena](https://github.com/oraios/serena) | GPL-3.0-or-later (app, since v2); SolidLSP MIT | 32,468 | Live LSP-backed symbolic tools over MCP, no prebuilt index | Alternative architecture; GPL licensing contrast |
| CodeGraph | [colbymchenry/codegraph](https://github.com/colbymchenry/codegraph) | MIT | 80,944 | Rust-kernel prebuilt graph, SQLite+FTS5, auto-sync daemon | Strongest direct competitor; MIT, aggressive adoption motion |

## GitNexus — abhigyanpatwari/GitNexus

Links: [repo](https://github.com/abhigyanpatwari/GitNexus) · [README](https://github.com/abhigyanpatwari/GitNexus/blob/main/README.md) · [LICENSE](https://github.com/abhigyanpatwari/GitNexus/blob/main/LICENSE) · [ARCHITECTURE.md](https://github.com/abhigyanpatwari/GitNexus/blob/main/ARCHITECTURE.md)

- **Relationship:** Original upstream project (not a fork), created 2025-08-02, actively pushed (2026-12-23). TypeScript monorepo.
- **Capabilities:** Indexes a codebase into a knowledge graph of symbols, calls, dependencies and execution flows. Interfaces: MCP server (stdio + HTTP), CLI (`analyze`, `query`, `context`, `impact`, `trace`, `detect_changes`, `rename`, `serve`), and a web graph explorer. MCP tools include hybrid BM25+vector `query`, ad-hoc `cypher`, `impact` blast-radius, semantic `rename`. Auto-connects Claude Code, Cursor, Codex and others; writes `AGENTS.md`/`CLAUDE.md`, hooks and agent skills. 18+ languages with registered tree-sitter providers (R experimental).
- **Architecture:** npm package `gitnexus/` (CLI, MCP, HTTP API, 19-phase ingestion DAG) + thin React web UI `gitnexus-web/`. Graph persisted in embedded LadybugDB under `.gitnexus/`; registry in `~/.gitnexus/registry.json`. Staleness tracked by comparing indexed commit to `HEAD`. Indexing is local without an LLM; embeddings, wiki generation and AI chat are optional remote providers. Commercial enterprise offering (SaaS/self-hosted) via akonlabs.com.
- **Limitations:** PolyForm Noncommercial 1.0.0 — commercial use of the source-available version requires a paid license (README states this explicitly). Rich feature surface implies heavy implementation cost; per-language coverage varies with documented gaps.
- **Differentiation risk for Vena:** sets the expected feature bar (MCP tool taxonomy, impact analysis, semantic rename, editor integrations). The noncommercial license is an opening: Vena can compete on permissive licensing if it chooses MIT/Apache.

## nxpatterns/gitnexus — fork, not a separate competitor

Links: [repo](https://github.com/nxpatterns/gitnexus) · [README](https://github.com/nxpatterns/gitnexus/blob/main/README.md)

- **Relationship:** GitHub API reports `fork: true` of `abhigyanpatwari/GitNexus`. Created 2026-02-24 under a user account (not an org). Root file tree is identical to upstream; README diff vs upstream is minimal (an extensionless-shebang paragraph and a Dubbo mention removed). Same [PolyForm Noncommercial license](https://github.com/nxpatterns/gitnexus/blob/main/LICENSE).
- **Uncertainty:** why this fork carries its own stars (198) and push activity is unexplained by public data; provenance and maintainer intent unknown. Treat as a mirror/fork of GitNexus, not an independent code-intelligence project, and do not budget design work against it separately.

## bctx — saadel/bctx

Links: [repo](https://github.com/saadel/bctx) · [README](https://github.com/saadel/bctx/blob/main/README.md) · [LICENSE](https://github.com/saadel/bctx/blob/main/LICENSE)

- **Relationship:** Independent project by saadel, created 2026-12-23 (same day as this research), MIT licensed. Written in the Blood language on the anomalyco/blood toolchain v0.0.19 — same ecosystem as Vena's Blood focus (see [BLOOD.md](BLOOD.md)).
- **Capabilities:** Single 5.5 MB native binary; embedded SQLite + FTS5 index at `.bctx/index.db`. Four token-budgeted tools over CLI and JSON-RPC 2.0 stdio MCP: `repo_map`, `context_slice`, `impact_radius`, `fast_search`. Extra local web dashboard (`bctx ui`). Incremental indexing (mtime+size fast path, FNV-1a hash fallback, nested `.gitignore`, stale pruning). Languages: TypeScript/JS, Python, Blood.
- **Architecture:** Pure Blood, zero `unsafe`, no C/tree-sitter FFI; hand-written structural scanners per language; typed-effects design (`needs { std.sys.Fs }`) enabling in-memory `MemFs` tests. README self-reports 95–99% token reductions and sub-millisecond warm MCP latencies — **unverified, self-reported**.
- **Limitations:** Supports TS/JS, Python and Blood. Its documented incremental fast path uses timestamp and size with a content hash fallback. Test same-size edits with preserved timestamps before drawing conclusions. It requires the Blood toolchain to build; Blood's `bsqlite` lacks trigram tokenizer and `bm25()`, so ranking is layered in pure Blood.
- **Differentiation risk for Vena:** highest-priority risk. bctx already claims the niche ("local codebase context engine for AI coding agents") in the same language with the same MCP shape. Vena must differentiate on depth (graph richness, Blood-language coverage, verification tooling from `pkg/verify`) or scope, not on "local + MCP" alone.

## Serena — oraios/serena (alternative 1)

Links: [repo](https://github.com/oraios/serena) · [README](https://github.com/oraios/serena/blob/main/README.md) · [LICENSE](https://github.com/oraios/serena/blob/main/LICENSE)

- **Relationship:** Independent, created 2025-03-23, actively maintained. Python, installed via `uv tool install serena-agent`.
- **Capabilities:** "IDE for your coding agent" — symbol-level retrieval and editing over MCP: find symbol, file outline, referencing symbols, rename, replace symbol body, safe delete, diagnostics, plus a memory system and a v2 REPL-based agent interface. Two backends: open-source LSP language servers (40+ languages, default) or a paid JetBrains plugin.
- **Architecture:** No prebuilt graph index — symbolic understanding is computed live through the language-server abstraction layer (SolidLSP). Agent-first tool design avoids line numbers and raw regex in favor of semantic operations.
- **Limitations:** LSP coverage varies per language (some retrieval features need the JetBrains backend); requires external language server binaries per language.
- **Licensing:** per-component — SolidLSP stays MIT; the Serena application moved to **GPL-3.0-or-later with v2** (last MIT release v1.7.0; contributions require a CLA). Combined distributions are GPL as a whole.
- **Differentiation risk for Vena:** architectural alternative (live LSP vs prebuilt graph) and a licensing contrast (GPL vs Vena's presumably permissive stance). Serena proves demand for symbolic agent tools but its edit-in-place focus differs from Vena's read-only intelligence angle — opportunity to differentiate on safety and offline graph depth.

## CodeGraph — colbymchenry/codegraph (alternative 2)

Links: [repo](https://github.com/colbymchenry/codegraph) · [README](https://github.com/colbymchenry/codegraph/blob/main/README.md) · [LICENSE](https://github.com/colbymchenry/codegraph/blob/main/LICENSE)

- **Relationship:** Independent, created 2026-01-18, very active (pushed 2026-12-13). TypeScript CLI with a native Rust parsing kernel; MIT licensed. Hosted platform waitlist at getcodegraph.com.
- **Capabilities:** Prebuilt local knowledge graph that auto-syncs on file changes via native OS events (FSEvents/inotify/ReadDirectoryChangesW, 2 s debounce) through a shared background daemon. MCP exposes a single listed tool, `codegraph_explore` (verbatim source + call paths + blast radius in one call); narrower tools stay unlisted by default. Rich CLI: `init`, `index`, `sync`, `query`, `context`, `callers`, `impact`, `affected` (test selection from git diffs), `cycles`. 20+ languages via tree-sitter grammars compiled into the Rust kernel, with per-file fallback to a portable engine.
- **Architecture:** local SQLite `.codegraph/codegraph.db` with FTS5; extraction → storage → resolution → auto-sync pipeline; one MCP writer per project (writer lock). Embeddable as a library. Anonymous usage telemetry with documented opt-out (`codegraph telemetry off`, `DO_NOT_TRACK=1`).
- **Limitations (from its own README):** WSL2 `/mnt/c` socket and cross-OS SQLite locking issues; very large repos grow a large WAL; self-reported benchmarks (88% fewer tool calls etc.) are unverified — and the README itself notes CodeGraph leaves ~80% more residual context in-window than file-reading agents.
- **Differentiation risk for Vena:** strongest direct competitor — MIT license, polished install/auto-configure motion across ~20 agents, honest benchmarking culture. Vena cannot win on "local graph + MCP" generic claims; differentiation must come from Blood-native implementation, licensing, or a meaningfully better context/token profile.

## Graphify

Local inspection found graphifyy 0.9.102 installed via uv. METADATA and NOTICE identify Apache-2.0 with retained MIT portions. See [upstream](https://github.com/Graphify-Labs/graphify) and [package](https://pypi.org/project/graphifyy/0.9.102/). The installed skill offers graph exploration, communities, update and export. The package describes offline Tree-sitter code extraction, MCP and depth/budget controls. Local cache.py, affected.py and watch.py corroborate per-file caching, NetworkX traversal and watch support. No extraction was run. Broader document enrichment can involve models. Graph connectivity alone cannot certify that an inferred call still targets a given declaration after a branch change. Test both tools on stale and ambiguous cases later.

## Cross-cutting differentiation risks for Vena

1. **Crowded niche:** GitNexus, CodeGraph, bctx and Graphify all target local code intelligence for agents. Generic positioning will not differentiate.
2. **Licensing is a real axis:** GitNexus is PolyForm Noncommercial (commercial use needs a paid license), Serena is GPL-3.0-or-later since v2, while bctx and CodeGraph are MIT. A permissive Vena license is a defensible differentiator — but only if stated early.
3. **bctx proximity:** same Blood ecosystem and same MCP tool shape, created the same day. Assume it will iterate fast; monitor [saadel/bctx](https://github.com/saadel/bctx) releases.
4. **Feature-parity expectations:** agents and users now expect impact/blast-radius analysis, semantic rename, auto-sync freshness and one-call context tools (GitNexus, CodeGraph, Serena baselines).
5. **Evidence standard:** several competitors lead with self-reported benchmarks; Vena should publish methodology alongside any numbers to stay credible (CodeGraph's residual-context caveat is a good model).

## Uncertainties

- Star/fork counts are point-in-time GitHub API readings and may be inaccurate or inflated; not independently verified.
- All capability and performance claims come from each project's own README/LICENSE/ARCHITECTURE files; no code was built or tested.
- The nxpatterns/gitnexus fork's purpose and relationship beyond GitHub's `fork: true` flag are unknown.
- bctx is too new (hours old) for any maturity judgment beyond its README.
