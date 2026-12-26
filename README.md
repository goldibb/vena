<div align="center">

<h1><img src="assets/vena.svg" width="300" alt="Vena"></h1>

**Follow the flow of code.**

[Quick start](#quick-start) · [Worktrees](#one-index-per-worktree) · [MCP](#connect-an-agent) · [Architecture](docs/ARCHITECTURE.md) · [Roadmap](ROADMAP.md)

</div>

Vena is a local code intelligence tool for developers and AI agents, written in [Blood](https://blood-lang.org/). It parses Go, TypeScript and TSX with Tree-sitter and returns file paths, line numbers and enclosing functions. Once built, it runs offline without an LLM, API key or background service.

> [!NOTE]
> **Experimental · macOS on Apple Silicon.** Choose a checkout or supply individual files. Results are syntax-based candidates. An empty result doesn't prove a function is unused.

Scoped indexes support [function search and symbol lookup](#find-a-function). The [Blood parser experiment](experiments/blood-parser/README.md) runs separately.

## Quick start

From the checkout root, with [Blood 0.0.23](https://github.com/anomalyco/blood/releases/tag/v0.0.23), Git and Clang installed, fetch the [pinned dependencies](native/README.md) and build the CLI.

```sh
export BLOOD_DB="$HOME/.cache/vena-store/$(pwd -P | shasum | cut -c1-12)"
sh native/prepare.sh
blood pkg fetch
blood build -o vena
```

`BLOOD_DB` gives each checkout a build store of its own. Blood 0.0.23 refuses one inside the checkout. Set it from the checkout root in every shell that runs `blood`. Delete the store when you delete the checkout.

Try the included React example. Where is `createProject` called?

```sh
./vena callers createProject fixtures/web/*.ts fixtures/web/*.tsx
```

```text
fixtures/web/ProjectForm.tsx:4 ProjectForm
fixtures/web/api.ts:5 createDemo
```

The first match is easy to miss in a text search. [ProjectForm](fixtures/web/ProjectForm.tsx#L4) imports `createProject` as `save` and calls it inside a click handler. [createDemo](fixtures/web/api.ts#L5) calls it by its original name.

<details>
<summary>Try Go and JSX component references</summary>

```sh
./vena callers CreateProject fixtures/go/*.go
# fixtures/go/handler.go:6 HandleCreate
# fixtures/go/handler.go:9 Retry

./vena callers ProjectForm fixtures/web/*.tsx
# fixtures/web/App.tsx:4 App
```

The Go query covers a single package in one directory. The TSX query finds a JSX component reference. See the [Go](docs/GO_PROBE.md) and [TypeScript/TSX](docs/WEB_PROBE.md) guides for supported syntax and known gaps.

</details>

## One index per worktree

For repeated queries, keep a local [bsqlite index](docs/INDEX_PROBE.md). Run these commands from the worktree root. Use the same private cache directory across worktrees. Vena selects a separate database for each root.

```sh
cache="$(mktemp -d)"
./vena index --cache "$cache" fixtures/go/*.go fixtures/web/*.ts fixtures/web/*.tsx
./vena callers CreateProject --cache "$cache"
```

To discover Go, TypeScript and TSX files from the current directory, run `./vena index --cache "$cache" --discover --explain`. Repeat it to refresh. Read the [discovery policy and limits](docs/DISCOVERY.md) before scanning a checkout.

In explicit mode, refresh with the **complete file list**. Vena reuses unchanged parser results and removes omitted files. Readers can use the previous index while a writer prepares the next one. Each refresh currently copies the database. An unchanged refresh publishes nothing. See [concurrent reads and recovery](docs/CONCURRENCY_PROBE.md).

## Find a function

From the same root, query a scoped explicit or discovery index.

```sh
./vena search create --cache "$cache" --limit 10 --json
./vena symbol createProject --cache "$cache"
```

Search returns exact names first, then literal case-sensitive prefixes. Symbol accepts an exact name or a complete `id:…` from a hit. It returns one declaration or exits 3 with a miss or ordered choices. Every span uses half-open UTF-8 byte offsets. A missing body is `null`. Only indexed functions are covered, including signatures and conditional Go declarations.

For a follow-up, copy the graph `snapshot` and the selected ID or `nextOffset` from JSON. A callers token cannot pin these commands.

```sh
./vena symbol "$id" --cache "$cache" --snapshot "$token" --json
./vena search create --cache "$cache" --snapshot "$token" --offset "$next" --json
```

Search defaults to 20 results (1–100). The 60,000-byte JSON limit can shorten a page. Stop when `nextOffset` is null. Memory grows with the offset. If a very deep page returns `RESULT_TOO_LARGE`, use a longer prefix. For an ambiguous name, continue via search at the number of choices received and stop at the first prefix match.

Every lookup checks the list of files and the sort keys of all functions. It verifies the facts of the files on its page, or of the one file named in an ID. It can miss damage to declarations outside the page that leaves the sort keys intact. The next `vena index` run verifies the facts of every file. Some [internal graph data](docs/INDEX_FORMAT.md#checks) can remain damaged until a full rebuild.

If an index is old or damaged, follow the recovery hint in the text output. Some errors have no hint. For example, a missing table can produce just `INDEX_UNAVAILABLE` in search and symbol or `Error.NotFound` in another command. If the hint is missing or the suggested repair fails, build a fresh index in another directory for `--cache` or another file for `--db`.

Both commands check indexed content twice by default (`--strict`). Discovery also checks membership. Strict reads require regular files with one hard link on the root device. They reject symlinks and paths below a nested `.git` marker, even when explicit indexing accepted those paths. Use `--snapshot-only` for an unchecked read of the current publication. Refresh after `STALE_INDEX`, and restart without the old token after `STALE_CONTEXT`. JSON errors go to stdout except for invalid usage (exit 2). Text errors go to stderr. See the [complete contract](docs/SEARCH_SYMBOL_PLAN.md) for identity, coverage, ordering and exit codes.

## Connect an agent

Start the local stdio server from the same directory, using the cache from above.

```sh
./vena mcp --cache "$cache"
```

An MCP client can now call the read-only tool **`vena_callers`** with `{"target":"CreateProject"}`. Each successful response includes a snapshot token. Pass it back as `snapshot` on a later call to detect changes.

| Response | What to do |
| --- | --- |
| `STALE_INDEX` | Check the worktree and repeat the indexing command. |
| `STALE_CONTEXT` | The index changed. Query again without the old token and review the new results. |
| `INDEX_BUSY` | Retry after the competing operation finishes. |
| `INDEX_UNAVAILABLE` | Check the cache and format. Run the CLI for recovery advice. |

MCP checks the contents of indexed files on every call. For a discovery snapshot it also checks for new eligible files. Cached CLI `callers` queries skip disk checks. Both verify the file list and each file's name filter. They verify all definitions and calls of every file that may mention the target before returning an answer. Damage in other files can go unnoticed until refresh. See [index checks](docs/INDEX_FORMAT.md#checks) and the [MCP protocol and limits](docs/MCP.md).

After upgrading from the previous format, repeat `vena index --cache DIR` with the original input list or `--discover`. For a manual database, run `vena index --db FILE --full` with the original file list. If the index is damaged, use `--full` in either mode and follow the [recovery advice](docs/INDEX_FORMAT.md#checks) if the rebuild fails.

## Development

Use [local diagnostics](docs/DIAGNOSTICS.md) to investigate results with a trailing `--explain`. Persistent traces are off by default.

<details>
<summary>Run the checks locally</summary>

The integration tests also require Python 3 and the SQLite CLI. Run them after building Vena.

```sh
export BLOOD_DB="$HOME/.cache/vena-store/$(pwd -P | shasum | cut -c1-12)"
blood test
blood test --engine native
blood check
blood lint
sh tests/callers.sh
sh tests/web.sh
sh tests/paths.sh
sh tests/prepare.sh
sh tests/index.sh
python3 tests/mcp.py ./vena
python3 tests/callers_integrity.py ./vena
python3 tests/trace.py
python3 tests/reasons.py ./vena
python3 tests/diagnostics.py ./vena
python3 tests/regressions.py ./vena
python3 tests/publish.py
python3 tests/worktree.py ./vena
python3 tests/concurrency.py ./vena
python3 tests/refresh.py ./vena
python3 tests/refresh_parity.py ./vena
python3 tests/discovery.py ./vena
python3 tests/graph.py ./vena
python3 tests/graph_extensions.py ./vena
python3 tests/search.py ./vena
```

</details>

- **Design** · [Vision](docs/VISION.md) · [Architecture](docs/ARCHITECTURE.md) · [Data model](docs/DATA_MODEL.md) · [Index format](docs/INDEX_FORMAT.md) · [Proposed CLI](docs/CLI.md)
- **Decisions** · [Parsers](docs/decisions/0001-core.md) · [Storage](docs/decisions/0002-storage.md) · [Evidence](docs/decisions/0003-evidence.md)
- **Research** · [Dependencies and licenses](docs/RESEARCH.md) · [Related tools](docs/COMPETITORS.md) · [Risks](docs/TECHNICAL_RISKS.md) · [Feasibility plan](docs/PROOF_OF_CONCEPT.md)
- **Contributing** · [Setup](CONTRIBUTING.md) · [Testing](docs/TESTING.md) · [Reviews](docs/REVIEW.md) · [Agent instructions](AGENTS.md)

Vena is an independent project. A license for its source code has not been selected yet.
