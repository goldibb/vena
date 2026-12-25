# Local diagnostics

## Investigate a result

Run from the checkout root. The CLI writes one JSON object as the final stderr line after ordinary warnings. Standard output and exit status retain their existing meaning. Only the trailing flag is accepted. Usage errors (exit 2) produce neither diagnostic JSON nor a trace record.

```sh
cache="$(mktemp -d)"
./vena index --cache "$cache" fixtures/web/*.ts fixtures/web/*.tsx --explain
./vena callers createProject --cache "$cache" --explain
./vena callers createProject fixtures/web/*.ts fixtures/web/*.tsx --explain
```

MCP accepts `{"target":"createProject","explain":true}` on the existing `vena_callers` tool. Look for `diagnostics` in structured content. The equivalent text includes it too. If the combined object would exceed the tool payload limit, the original result takes priority. Invalid protocol requests do not start an analysis.

## Interpret the evidence

- `snapshot_state` distinguishes a direct scan, an unchecked indexed lookup, a checked MCP manifest, a stale or invalidated manifest, and a published or unpublished refresh. An unchanged refresh also reports `published`, because the published index already matches. Only [discovery](DISCOVERY.md) checks additions. Its `skip_*` counters count excluded entries, including pruned directories once each. A checked result with `STALE_CONTEXT` means the supplied snapshot token differs from the current one. Vena checks the manifest first and skips candidate lookup on a token mismatch.
- `candidates` counts extracted sites with the requested spelling after import alias handling, only when one definition was selected. On complete success this equals `result_count + excluded + unsupported_import + unresolved_import`. Excluded sites cannot match this definition under the current rules. Unsupported imports include package and directory specifiers. An unresolved relative import has no unique module in the manifest. Constructs skipped during extraction are invisible. A zero count cannot prove completeness.
- `duration_ns` uses the monotonic clock and excludes trace writes. `manifest_ns` covers the final completed manifest scan including MCP digest checks. A zero phase time may mean the phase never completed. `retries` counts additional reader attempts. Only the final attempt contributes site counts.
- `response_bytes` counts CLI result lines including newlines or the MCP structured object before diagnostics and protocol wrapping. It cannot establish token savings. Index operations expose `parsed`, `reused` and `removed`. Check the outcome and publication state before treating these as committed counts.

## Optional local capture

Without `VENA_TRACE_DIR` diagnostics are never persisted. To record a controlled session, provide an existing absolute, private directory outside the checkout and all input trees. Use a dedicated local directory owned by the current user, mode 0700, without dot or parent segments or a symlink at the final component. Run with a trusted environment. The sink compares directory identities up to the filesystem root and refuses unresolved ancestry. The cwd guard cannot discover arbitrary repository boundaries in explicit file mode.

```sh
trace="$(mktemp -d)"
VENA_TRACE_DIR="$trace" ./vena callers CreateProject fixtures/go/*.go
cat "$trace"/vena-*.jsonl
```

One process owns one 0600 JSONL file. The sink stops before a complete line would exceed 4 MiB per process or the current process file size limit. Records are limited to 4096 bytes plus newline. No rotation or global quota yet. Stop the session and delete the dedicated directory when done. Never publish private metadata. The closed record omits query text, paths, identifiers from source, raw errors, snapshot tokens and agent logs. Existing CLI warnings and tool results may still contain private information.

Recording is best effort. A failed write does not change a query result. Missing records and a partial final line after interruption are possible. Do not infer request totals from incomplete logs. No network service, aggregation database or background reader is involved.

## Turn observations into regression tests

1. Check scope, snapshot state, outcome and the denominator before classifying a symptom. Repeated reads or later edits alone do not prove a defect.
2. Reproduce locally. Write an independent synthetic example with a positive case and a negative control. Keep private observations and derived data on the device.
3. Require a failing check, fix the cause, verify direct, indexed and MCP behavior, then run the concurrency gates. Prioritize a single incorrect cross-worktree result over frequent unsupported cases.
4. Recheck the original scenario locally before closing the issue. Record the version and limits of the evidence.
