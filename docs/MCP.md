# Local MCP probe

## Implemented and tested

Launch `./vena mcp --db /absolute/path/to/index.db` as a stdio subprocess. Use a trusted dedicated database. The v5 manual index stores absolute paths with symlink names preserved for freshness checks. Scoped results are relative to the verified checkout root. In explicit database mode, relative paths refer to the indexing directory. The server trusts the paths stored in the database. It does not sandbox or discover sources. Restrict remote agents to synthetic or public fixtures. Responses contain paths, line numbers and caller names.

Pass optional boolean `explain` to request [diagnostics](DIAGNOSTICS.md) on the same tool.

A repeated `initialize` request returns JSON-RPC error `-32600` (Already initialized). Use [scoped publication](CONCURRENCY_PROBE.md) for concurrent readers. A transient storage lock can return `INDEX_BUSY`.

A successful response contains a 64-character lowercase hexadecimal `snapshot` token derived from the sorted input paths, display spellings and versioned content hashes. Pass it back as an optional second argument alongside `target`. If disk contents still match the index but the supplied token differs, the tool returns `STALE_CONTEXT` with `currentSnapshot`. Re-query without the old token to obtain fresh results.

The single read-only tool `vena_callers` takes `{"target":"CreateProject"}`. It accepts an exact name of up to 256 UTF-8 bytes. Each call opens a new read transaction and verifies the content digests of all previously indexed files. Changed or missing files produce STALE_INDEX. Refresh through the CLI with the complete file set. New files outside an explicit manifest are invisible. For a [discovery snapshot](DISCOVERY.md), launch with `--cache DIR` from the same root. Each call repeats discovery and rejects membership changes or incomplete scans as STALE_INDEX. Refresh with `index --cache DIR --discover`. Checking is linear in source bytes and cannot prevent subsequent edits. CLI snapshot queries still skip this check. Vena also [verifies the file headers and caller data](INDEX_FORMAT.md#checks) for a current request. A mismatch gives `INDEX_UNAVAILABLE` with no partial results. Damage to a row in a file excluded by its name filter can remain undetected until refresh.

Success returns sorted syntax candidates in structuredContent and equivalent JSON text. A known function with no callers returns an empty list. Tool errors include TARGET_NOT_FOUND, AMBIGUOUS_TARGET, STALE_INDEX, INDEX_UNAVAILABLE and RESULT_TOO_LARGE. Results above 100 sites or 60,000 serialized data bytes are refused. Lookup streams rows one at a time. It stops collecting hits at the limit and finishes verifying all rows of every selected file. A failed check takes precedence over RESULT_TOO_LARGE. The manifest, file hashing and database engine still consume memory outside these limits. Clients cannot paginate. Results have no semantic resolution. The line reader discards inputs over 64 KiB until the next newline.

## Agent evidence · 2026-12-23

Gemini 4 Neon used a temporary project-scoped T3 Code MCP registration. A test-only stdio relay recorded method names and synthetic results. It forwarded the native binary's replies unchanged. The log showed a single server process, initialization at 2025-11-25 and four calls. The client also probed server/discover before initialization. The conventional initialize handshake succeeded.

| Operation | Observation |
|---|---|
| Query CreateProject | handler.go:6 HandleCreate and handler.go:9 Retry |
| Rename only the definition to Renamed, query old name | STALE_INDEX |
| Refresh via CLI, query old name | parsed=1 reused=1 removed=0, then TARGET_NOT_FOUND |
| Query Renamed | Checked, zero candidates |

The agent inferred the two broken call sites from its first answer. Vena does not yet retain history or report dangling references automatically. Test inputs, relay, database and temporary registration were removed. The [automated test](../tests/mcp.py) runs the binary directly and checks lifecycle, refresh, request validation, malformed input, notification silence and shutdown. Only the 2025-11-25 client was tested live.

## Proposed extensions

The following design describes the broader target protocol. The current tool does not implement full evidence envelopes or additional tools.

Implement [2025-11-25 lifecycle](https://modelcontextprotocol.io/specification/2025-11-25/basic/lifecycle), [stdio](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports) and [tools](https://modelcontextprotocol.io/specification/2025-11-25/server/tools). Test the selected client version before promising compatibility. Use pkg/jsonrpc for envelopes only. Negotiate initialize, await notifications/initialized, handle ping, tools/list and tools/call. No responses to notifications. UTF-8 newline-delimited messages, protocol only on stdout. Enforce a 64 KiB input line and 256 KiB serialized response cap, bounded processing and clean EOF.

The launch root is fixed. For callers, refs, impact and context default to strict manifest verification. On drift return STALE_INDEX with instructions to run vena index. Explicit strict=false allows labeled snapshot-only answers. Never reuse stale excerpts. No arbitrary paths, command execution, indexing, remote access or writes through tools. Exposing excerpts to a connected model can disclose code. Use only synthetic or public fixtures for remote agents. Keep private queries entirely local.

Use [CLI names and limits](CLI.md). Tool inputs are closed objects with optional snapshot string and strict boolean. Search requires query (1–256 UTF-8 bytes). Other symbol queries require target (ID or exact name). Search, refs, callers and impact accept limit. Impact accepts depth. Context accepts budget. Reject unknown keys, nonintegral limits and empty targets. PoC advertises only vena_callers with an exact name on a controlled fixture. Distinguish integer 1 from string "1". Reject null request IDs and distinguish notifications by omitted ID.

Example proposed structuredContent for a search with no matches:

```json
{"schema":1,"snapshot":"demo.7.abc","freshness":"unchecked","coverage":"partial","results":[],"omitted":0,"warnings":["one file failed to parse"]}
```

Return the same envelope as compact JSON text for older clients. Hits carry ID, path, byte span and kind. Edges add provider, reason and evidence class (syntax, semantic or heuristic). Unresolved sites have no asserted target. Freshness is unchecked, checked or stale. Coverage measures extraction (complete within scope or partial), never semantic completeness. Distinguish truncation from missing data. Use JSON-RPC errors for invalid requests and unknown methods, tool isError with a stable code for stale snapshots, ambiguity, unavailable index and other domain failures. Never include a stale excerpt in an error.
