# Agent queries over CLI and stdio

## First failing interaction

In a fresh synthetic checkout put exactly `function mint() {}` in each of
`x.ts` and `y.ts` (UTF-8, no LF). Publish with
`vena index --cache "$cache" --discover` using an existing private external
directory. An agent wants the declaration in y.ts. It searches with limit
one, sees x.ts, then checks the exact name before acting. Require ambiguity,
then a pinned lookup of the second choice. Add z.ts with the same bytes
before that lookup. Require STALE_INDEX. Refresh, retry the same request
and require STALE_CONTEXT. Start over and see three choices.

This fails by inspection at `cf92be096bc1a7a2dcae79854b7ee4b1078b10fb`.
[Dispatch](../main.blood) returns usage for search and symbol.
[The server](../mcp.blood) lists only vena_callers and rejects a call to
vena_search with -32602. No execution is implied. A single visible hit
cannot establish uniqueness.

## Compatibility and release sequence

Design only under the [roadmap](../ROADMAP.md). One author owns this
proposal. Each future slice needs a named owner, red fixture, separate
authorization and [acceptance](../AGENTS.md#acceptance-gate). No command,
tool, registration, dependency or network transport changes here.

1. Preserve [legacy callers](MCP.md) including explicit DB and cache modes,
   direct CLI file queries, unchecked cached CLI reads and strict MCP reads.
   MCP accepts an exact name (nonblank, up to 256 bytes), optional explain
   and optional snapshot. Keep its syntax candidates, string errors,
   optional diagnostics, 100-site refusal boundary (101 fails), no paging
   and content token from vena_snapshot. Do not send graph IDs as names.
   Preserve existing lifecycle and the default single-tool list.
2. Integrate and retest scoped CLI [Search and Symbol](SEARCH_SYMBOL_PLAN.md)
   first. Static comparison via `git show` at pending
   `42dfaeb20b378cc827e39883449b5236a615af93` shows dispatch in main.blood,
   publication validation in graph_read.blood, SQL count and globally ordered
   page in search.blood, prefix fitting and exits in search_output.blood.
   It leaves mcp.blood unchanged. Recheck against the accepted revision.
3. After approval expose those two reads only in an explicitly enabled
   graph profile on the same scoped stdio server. Keep vena_callers intact.
   Freeze advertised schemas per session. Use the existing initialize and
   initialized handshake, ping, tools/list and tools/call. Initially enable
   extensions only for negotiated 2025-11-25 with a tested client. Older
   versions and manual DB sessions retain just legacy callers. Never infer
   support from a version alone. Check tools/list, fail closed on absence.
4. Only after graph extensions and selector validation, consider live
   Discovery Context CLI, then separately opt-in MCP. Gate pre-edit Impact
   independently, CLI before MCP. Neither ships with the Search profile.
   Leave status, refs, graph callers, history and free-text search from
   broader [CLI goals](CLI.md) or later research outside this contract.
   Indexing stays local CLI only.

## One logical request

Normalize both adapters into one Blood request before storage. CLI form is
`vena VERB OPERAND --cache DIR [options] --json` for agents. The cache pair
is fixed there, subsequent options may occur once in any order. MCP uses
`vena_VERB` with a closed arguments object. The trusted launcher fixes
canonical cwd and external cache. No root override, parent search, DB
argument, path parameter, explain, command execution or automatic refresh
in graph requests. CLI without JSON is human display only.

| Verb | Operand → required argument | Additional options → arguments and defaults |
|---|---|---|
| search | literal → query | --limit → limit 20 (1–100), --offset → offset 0 (0–2147483647) |
| symbol | selector → target | none |
| context | selector → target | --task → task understand, callers or dependencies (default understand), --budget → budget 4000 (1–16000) |
| impact | selector → target | --depth → depth 1 (1–3), --limit → limit 20 groups (1–100) |

All take optional `--snapshot` → snapshot (64 lowercase hex characters)
and `--strict` → strict true (default). `--snapshot-only` → strict false
is mutually exclusive with strict and unavailable for initial Impact.
Reject unknown or duplicate keys and flags, extra operands, null, lossy
UTF-8, wrong types and overflow before lookup. CLI numbers use ASCII
digits. MCP uses unsigned decimal JSON integer literals only, no exponent,
fraction, boolean or string coercion. Enforce byte limits after decoding.

Queries and names use 1–256 UTF-8 bytes without ASCII whitespace, C0,
DEL or leading `--`. Match literally without normalization or case folding.
Only selectors reserve `id:`. Bind its entire suffix as an opaque key,
1–32768 bytes of nonempty even-length lowercase hex optionally followed
by one @ and canonical decimal u32 (suffix limit includes @ and digits).
Malformed IDs fail validation. Absent IDs and module IDs miss without
name fallback. An unpinned selector addresses the currently pinned image.

## Observation and recovery

Apply the [graph read contract](GRAPH_READ_CONTRACT.md) in this order.

1. Open a trusted scoped publication read-only in one transaction. Validate
   root, mode, singleton metadata, format, resolver, extractors, instance,
   generation, manifest and recomputed graph_meta.token. Require Discovery
   for Context and Impact. Discard all state on busy and reopen from scratch,
   at most four attempts total. No repair on read.
2. Strictly repeat [Discovery](DISCOVERY.md) membership and safe digest
   checks, or verify exactly the explicit list for Search and Symbol
   (additions outside it are invisible). Incomplete or unsafe observation
   and drift win over token mismatch. Snapshot-only skips source reads,
   still validates publication and token, labels data unchecked and
   releases no excerpts. Never downgrade automatically.
3. Compare the optional graph token before lookup. Neither token type
   retrieves history. Both look alike, so key client state by checkout,
   token family and token. Never try the other family on mismatch.
   Treat IDs as publication-relative even if spelling survives a refresh.
   Offset reuse can otherwise silently retarget a duplicate.
4. Validate selected facts and ranges against their owners and, in strict
   mode, immutable verified bytes. Reject corruption, never skip broken
   choices. Repeat strict observation before releasing results, misses,
   ambiguity or token mismatch. Discard on drift. Pending Search checks
   again before rendering. For live excerpts stage owned bytes first and
   check immediately before release. Free buffers on every exit. A reader
   can see an older complete publication. Later edits remain possible.

## Selection and compact data

Search exact names precede proper prefixes, then order by name, relative
path, numeric identifier start and ID (unsigned UTF-8 string order).
Apply offset then limit. A positive offset requires a snapshot. Resume
only with the same root, query, mode and token at nextOffset. The server
pins publication only. An offset beyond the end succeeds empty. If a
required continuation exceeds the offset domain refuse with RESULT_TOO_LARGE.

Symbol counts all exact function rows first. Zero misses, one succeeds,
many return the first at most 20 exact choices in that order. Never prefer
an export or implementation. Continue via Search at the actual choice
count, stopping before proper prefixes. Omitted counts only remaining exact
choices on ambiguity and remaining matches after a search page. A miss
says nothing about unsupported constructs. Use slash-relative paths,
one-based name lines and zero-based half-open UTF-8 spans. A missing body
is null. Visibility and conditional flags are syntax metadata.

Keep schema 1 and field shapes below for Search and Symbol. Success has
null error. Domain errors have empty results and null nextOffset, omitted
zero except ambiguity. Only target errors retain the observation's snapshot
and freshness. Other errors use null snapshot and unchecked freshness
except stale for STALE_INDEX. Only STALE_CONTEXT adds currentSnapshot
inside error. Keep partial coverage and FUNCTIONS_ONLY even for empty
pages. Compute ambiguity total as choices.length + omitted.

### Exact wire vectors

The following pairs are complete future tools/call requests and their
compact **data**. The second line of each pair is also CLI JSON before LF.
Use an illustrative graph token of 64 ones. For each file the key frames
symbol-v1, ts, path, empty package, path, empty owner sequence, function,
mint and empty discriminator with big-endian u32 byte lengths as in
[the publisher](../graph.blood).

`vena search mint --cache "$cache" --limit 1 --json` (exit 0, 549 data bytes)

```jsonl
{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"vena_search","arguments":{"query":"mint","limit":1}}}
{"schema":1,"snapshot":"1111111111111111111111111111111111111111111111111111111111111111","freshness":"checked","coverage":"partial","results":[{"id":"id:0000000973796d626f6c2d763100000002747300000004782e74730000000000000004782e7473000000000000000866756e6374696f6e000000046d696e7400000000","name":"mint","kind":"function","language":"ts","path":"x.ts","package":"","conditional":false,"visibility":"local","line":1,"nameSpan":[9,13],"declarationSpan":[0,18],"bodySpan":[16,18]}],"omitted":1,"warnings":["FUNCTIONS_ONLY"],"nextOffset":1,"error":null}
```

`vena symbol mint --cache "$cache" --json` (exit 3, 922 data bytes)

```jsonl
{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"vena_symbol","arguments":{"target":"mint"}}}
{"schema":1,"snapshot":"1111111111111111111111111111111111111111111111111111111111111111","freshness":"checked","coverage":"partial","results":[],"omitted":0,"warnings":["FUNCTIONS_ONLY"],"nextOffset":null,"error":{"code":"AMBIGUOUS_TARGET","choices":[{"id":"id:0000000973796d626f6c2d763100000002747300000004782e74730000000000000004782e7473000000000000000866756e6374696f6e000000046d696e7400000000","name":"mint","kind":"function","language":"ts","path":"x.ts","package":"","conditional":false,"visibility":"local","line":1,"nameSpan":[9,13],"declarationSpan":[0,18],"bodySpan":[16,18]},{"id":"id:0000000973796d626f6c2d763100000002747300000004792e74730000000000000004792e7473000000000000000866756e6374696f6e000000046d696e7400000000","name":"mint","kind":"function","language":"ts","path":"y.ts","package":"","conditional":false,"visibility":"local","line":1,"nameSpan":[9,13],"declarationSpan":[0,18],"bodySpan":[16,18]}]}}
```

`vena symbol "$id" --cache "$cache" --snapshot "$token" --json` (exit 0, 552 data bytes)

```jsonl
{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"vena_symbol","arguments":{"target":"id:0000000973796d626f6c2d763100000002747300000004792e74730000000000000004792e7473000000000000000866756e6374696f6e000000046d696e7400000000","snapshot":"1111111111111111111111111111111111111111111111111111111111111111"}}}
{"schema":1,"snapshot":"1111111111111111111111111111111111111111111111111111111111111111","freshness":"checked","coverage":"partial","results":[{"id":"id:0000000973796d626f6c2d763100000002747300000004792e74730000000000000004792e7473000000000000000866756e6374696f6e000000046d696e7400000000","name":"mint","kind":"function","language":"ts","path":"y.ts","package":"","conditional":false,"visibility":"local","line":1,"nameSpan":[9,13],"declarationSpan":[0,18],"bodySpan":[16,18]}],"omitted":0,"warnings":["FUNCTIONS_ONLY"],"nextOffset":null,"error":null}
```

Set id to error.choices[1].id and token to snapshot from the ambiguity envelope.
Pair 3 assumes unchanged inputs. With the new file before refresh its
data instead becomes (exit 4)

```json
{"schema":1,"snapshot":null,"freshness":"stale","coverage":"partial","results":[],"omitted":0,"warnings":["FUNCTIONS_ONLY"],"nextOffset":null,"error":{"code":"STALE_INDEX"}}
```

## Separate evidence policies

Use operation-specific success schemas for later tools. Freeze their full
field layouts before implementation. Share the observation, error codes
and framing rules above, without treating traversal tails as Search counts.
For Context and Impact errors use an error object with code only, adding
currentSnapshot for token mismatch or choices, total and omitted for
ambiguity. Carry snapshot and freshness at top level for target errors.
Use Search hits for choices except in unchecked Context. There use a
span-free projection retaining only id, name, kind, language, path,
package, conditional, visibility and line. Keep the same internal order
and fit the projected choices. For example a size refusal is `{"error":{"code":"RESULT_TOO_LARGE"}}`.

- [Context](CONTEXT_ENGINE_PLAN.md) selects the anchor first, then incoming
  and outgoing for understand or callers, reversed neighbors for dependencies.
  Keep policy version, task, resolved ID, snapshot, scope, coverage, skips,
  gaps, both direction states and causes, included and omitted reason counts
  by cause, fallbacks, framing and truncated. Merge overlapping excerpts
  within a file without losing distinct reasons. Cap at 100 excerpts and
  100 inspected reasons per direction plus one probe each, 204 logical
  steps including summaries. A positive first probe blocks the next tier.
  Distinguish complete, observed_more, unknown and unevaluated. Unchecked
  skips adjacency, span rendering and source reads even on errors. On
  success omit the target for reason unchecked and mark gaps unknown.
- [Impact](IMPACT_ANALYSIS_PLAN.md) uses one strict image. Return observation,
  scope, seed and exposure even for a leaf, coverage by language and role,
  skips, warnings, cycles, depth boundary, work, truncation and tail.
  Keep ordered groups with side, seed, owner, kind, distance, complete
  syntax witnesses and binding provenance. Gaps never assert a binding.
  Rank breadth first in outward witness order under the plan's tie rules,
  display consumer to dependency. Cap at 2000 call states and 10000 charged
  advances including EOF. Stop immediately at group limit without probing.
  Report a lower bound and unknown remainder on interruption, exact
  omissions only after exhaustion. Depth is a policy boundary.
- Both require bounded ordered reads and publisher counters under the
  shared graph contract before traversal. Missing capability fails closed.
  Reject preparation overflow before decoding or walking partial data.
  Do not equate output caps with bounded RSS or CPU. Pending Search may
  count, sort and verify across the manifest and explicit scope admits
  large buffers. Before server exposure require measured admission limits
  for source, facts, query work and allocation, bounded decoding including
  nesting, serial processing per session and resource regression tests.
  Refuse over-limit work explicitly. No latency or memory claim here.

### Three independent byte checks

1. Context alone charges the compact results array in codec v1 from the
   Context plan, including brackets, commas, reasons and escaped strings.
   Return unit utf8_bytes, budget, used, remaining (budget minus used),
   codec version and tokenError unknown. Literal 😀 costs four bytes,
   CRLF inside a string costs four, quote and backslash two each.
   For `{"target":"F","task":"callers","budget":258}` on the Context
   opening fixture with the full 127-byte ID and syntax-v2, the signature
   array costs 129 + (127 − 1) + 3 = 258, leaving zero. At 257 return
   [] using 2, leaving 255, anchor missing and no neighbors. At 2 leave
   zero. At 1 omit results, used 0, remaining 1, framing and truncated
   true even unchecked. At unchecked 2 use [] with neither flag set.
   Independently encode to verify the charge. Bytes give no guaranteed
   token bound. The client must count the actual prompt and reserve the
   reply with its model tokenizer. No tokenizer dependency here.
2. Bound all compact graph data including metadata and errors to 60000
   UTF-8 bytes before LF. Select once. Take the longest complete prefix
   for Search, choices or optional Impact groups, recomputing counts,
   truncation and decimal widths. Advance by emitted rows only. Never
   skip an oversized first hit or choice. Refuse mandatory overflow or
   an unaddressable first ID with RESULT_TOO_LARGE. If a later Search hit
   or ambiguity choice exceeds the key limit, stop before it even with
   spare bytes. Include it and the entire tail in omitted. Resume Search
   at that row if all earlier rows fit. Never trim Context
   again to fit a transport. Use checked sizes and bounded staging.
3. MCP admits 65536 input bytes before LF. Drain excess through LF,
   return -32600 with null ID for the discarded frame and
   resume. Bound the full reply to 262144 bytes including LF, escaped
   text copy, structured data, wrappers and ID. Preflight same-ID error
   space before lookup. Reject unusable IDs with -32600 and null ID.
   On reply overflow send only a same-ID RESULT_TOO_LARGE tool failure
   in that operation's error shape. Never reselect or write partial JSON
   to meet a size bound. Broken output may prevent any recovery.

## Parity and error handling

For a deliverable graph answer serialize compact data D once. CLI JSON
stdout is D plus LF. MCP result.structuredContent is the object D,
result.content is one text item whose decoded text is exactly D, and
result.isError is true exactly for domain failures. Compare identical
observations and policies. Human renderers use the same selected records,
escape terminal controls including bidi and keep errors on stderr.
Pending Search safe_text at 42dfaeb escapes C0, DEL, C1 and line/paragraph
separators but misses an isolated bidi override. Close that gap before
claiming display parity. Machine data must retain the original value.
No raw source, SQL, absolute paths or echoed inputs in error diagnostics.

| CLI exit | MCP outcome | Agent action |
|---|---|---|
| 0 | success, including empty search or truncated success | Check coverage, omissions and tail before drawing conclusions |
| 2, usage on stderr only | -32602 invalid arguments or unknown tool | Repair request, never retry unchanged |
| 3 | TARGET_NOT_FOUND or AMBIGUOUS_TARGET | Revisit indexed scope or choose explicitly and pin |
| 4 | STALE_INDEX | Request local refresh with original scope, then restart |
| 4 | STALE_CONTEXT | Discard old IDs and offsets, search anew without token |
| 4 | INDEX_UNAVAILABLE or INDEX_BUSY | Check scope and compatibility locally or back off after busy |
| 1 | PREPARATION_LIMIT, RESULT_TOO_LARGE or INTERNAL_ERROR | Stop, report code locally, narrow scope only with explicit intent |
| 1 on CLI write failure | broken stream | Discard incomplete frame and reopen |

Keep protocol failures separate. Malformed JSON gives -32700, invalid
request or repeated initialize -32600, unknown method after initialization
-32601, RPC encoding failure -32603. Preserve string versus integer IDs,
reject null request IDs and stay silent for recognized notifications
(omitted ID). No protocol logs on stdout. Stop cleanly at EOF.

## Disclosure and decisions

Require explicit operator opt-in per checkout and client before advertising
graph tools. A connected model sees relative paths, names and reversible
IDs even without source. Keep private data local. Use only public or
original synthetic material for remote clients and reviewers. Require a
separate trusted launch grant for excerpts plus an intentional Context
request. Without that grant hide and reject vena_context before lookup.
For CLI require explicit local invocation of context under an authorized
source policy. Tool arguments cannot raise privileges. Treat strings as
untrusted data, never instructions. Keep [diagnostics](DIAGNOSTICS.md)
aggregate only, excluding paths, names, IDs, tokens, snippets and raw errors.
No cache writes, shell, network or target compiler from a graph read.

Owner decisions before exposure include profile naming and grant storage,
tested client versions, resource ceilings and acceptable strict scan cost,
task ranking and the budget-one exception, and final traversal schemas.
Strict scans cost source reads per request. Snapshot-only sacrifices
freshness. Duplicate text improves compatibility but consumes frame space.
Pinned offsets avoid session cursors but can repeat expensive ordering.
Keep these tradeoffs visible before enabling any new default.

## Falsification checklist

Run [the gates](TESTING.md) after separate approval. Compare hand-labelled
facts with fresh rebuilds and both renderers, including errors.

- P3 must retain the default one-tool transcript, rename, stale refusal,
  refresh and missing old target. Test disabled tools by direct call too.
- M1–M3 repeat the opening sequence with reversed insertion, duplicate
  starts 9 and 109, prefix mintMore, same-size same-mtime edits, wrong
  token plus drift, publication during read, foreign root, corrupt row
  and four busy attempts. Never leak a partial page or mix generations.
- M4 compare exact vectors, 21 choices (20 plus one omitted), one fitting
  choice (20 omitted), none fitting (refusal), offset beyond end and
  unpinned continuation. Reject null snapshot, duplicate keys, limit true,
  1.5, 0 and 101, malformed IDs and 129 copies of é. Accept 128 copies.
  Test 60000/60001 data bytes and 262144/262145 framed bytes independently
  with injected overhead if needed. Check notification silence, oversized
  input recovery, escaped string IDs and a clean request after each error.
- Inject two otherwise valid hits with a 32770-byte second key after
  id: and data under 60000 bytes. Search returns one, omitted 1,
  nextOffset 1. Pinned offset 1 fails with RESULT_TOO_LARGE. Symbol
  stays ambiguous with one choice and one omitted.
- On the original pair run context mint --snapshot-only with source access
  trapped. Require AMBIGUOUS_TARGET, unchecked, two projected choices in
  x.ts then y.ts order, total 2, omitted 0, zero source reads, no span
  keys or excerpts and no adjacency advances in either adapter.
- Use a path with U+202E between a and b.ts and no other controls.
  Require visible literal `\u202e` in human hits and error choices,
  no raw override there and the original scalar in decoded JSON and MCP.
- Replay Context repeated calls, emoji, CRLF, budget edges and interrupted
  probes. Require both reasons in one excerpt. Impact depth two must reach
  Send through Bill in its opening case. Limit one leaves unknown tail,
  while packing one of three already enumerated groups omits exactly two.
- M5–M6 deny outside symlinks, ignored secrets and unauthorized disclosure
  including traces. Exercise preparation caps and cap plus one, high fan-in,
  concurrent readers and refresh. Record peak memory separately from bytes
  returned. Keep runtime gates open until measured.
