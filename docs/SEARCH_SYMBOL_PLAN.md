# Search and symbol lookup

**First failing acceptance case.** In an otherwise empty synthetic checkout, index
`a.ts` containing `export function save() {}` and `b.tsx` containing
`function save() {}` with `vena index --cache "$cache" --discover`.
Use an existing private directory outside the checkout for `$cache`.
From the same root run these proposed commands.

```sh
vena search save --cache "$cache" --limit 1 --json
vena symbol save --cache "$cache" --json
```

Search must return only `a.ts`, exit 0, with one remaining match and
`nextOffset=1`. Symbol must exit 3 with `AMBIGUOUS_TARGET` and both choices
in path order. Set `id` to the second choice’s ID and `token` to the returned snapshot.
`vena symbol "$id" --cache "$cache" --snapshot "$token" --json` must select only `b.tsx`, line 1, name bytes [9,13), declaration
[0,18), body [16,18). Selecting the first row or preferring exports fails.
At `1e944441435498dc9deda26e50fda7d799ffdae3`, [dispatch](../main.blood)
rejects both commands with usage (2) by inspection. No execution is claimed.

Approved for scoped CLI implementation against graph revision `86d990c`.
Verify each assumption with executable acceptance cases before relying on it.
This slice adds no MCP tools, indexing mode, parser, dependency or graph traversal.

## Inputs available at the pinned revision

| Source | Contract and consequence |
|---|---|
| [Scope](../scopes.blood) and [refresh](../storage.blood) | Canonical cwd selects the database under an external cache. Only scoped explicit and discovery indexes publish a graph. Manual databases and direct file scans cannot supply these results. |
| [Graph storage](../graph_storage.blood) | Require one graph_meta row with format `vena-graph-v2` ([graph extensions](GRAPH_EXTENSIONS.md)), resolver `syntax-v2` per the [read contract](GRAPH_READ_CONTRACT.md), matching root and current instance, generation, manifest and token. Input mode comes from vena_meta.format (`vena-graph-explicit-v1` or `vena-graph-discovery-v1`). graph_files holds relative path, digest, extractor and JSON facts. |
| [Symbols](../graph_storage.blood) and [declarations](../graph.blood) | graph_symbols has primary key id, path, name, kind and JSON declaration. Exclude synthetic module rows with empty names and empty payloads before decoding. Use function rows directly. Joining edges would lose unreferenced declarations and multiply popular ones. |
| [Go extraction](../main.blood), [web extraction](../web.blood) and [web scanner](../native/web.c) | Syntax evidence includes Go functions, TS/TSX top-level functions, signatures and supported variable declarators with arrow or function values. Visibility is the stored label (`go`, `local`, `export`). It does not establish accessibility. Read Go package and conditional flag from FileFacts. |
| [Existing reader](../storage.blood) and [MCP](MCP.md) | Callers reads vena_snapshot.token and legacy tables. Its content token can recur on reversion. Graph publication hashes instance, generation, manifest and resolver into graph_meta.token. Use only this graph token for these two commands. Never accept a callers token as an alternative. |

## Proposed CLI

Follow the [CLI targets](CLI.md) with a scoped cache and strict default for
both commands. The following grammar fixes the first three operands after
the verb. Remaining options may occur once each in any order.

```text
vena search QUERY --cache DIR [--limit N] [--offset N] [common options]
vena symbol TARGET --cache DIR [common options]
common options = [--json] [--strict | --snapshot-only] [--snapshot TOKEN]
```

- Validate before opening storage. Reject missing or extra operands, unknown
  or repeated flags, conflicting modes, invalid cache scope, `--db`, `--root`,
  `--explain` and pagination on symbol. No implicit refresh or parent search.
- Query and exact name are literal valid UTF-8, 1–256 bytes, without ASCII
  controls or ASCII whitespace. Reject leading `--`. No trimming, folding,
  normalization, substring matching, wildcard syntax or qualified-name parsing.
- Return IDs as `id:` followed by the exact stored key. Reserve this prefix
  for symbol targets. Accept 1–32768 bytes after the prefix, even-length
  lowercase hex with optional single `@N` suffix (canonical unsigned decimal
  u32). Reject malformed IDs. A syntactically valid absent key is a miss. Strip only
  the prefix and bind the entire key, never decode a path or retry as a name.
  Raw unprefixed strings use name rules. No ID truncation or abbreviation.
- Token is 64 lowercase hex characters. Limit defaults to 20, range 1–100.
  Offset defaults to 0, range 0–2147483647. Accept ASCII decimal digits only,
  reject overflow. Positive offset requires a token. Continue with the same
  query, root and freshness mode. The token pins the generation only, so a
  different query with that token starts an independent result set at its
  requested offset.

### Selection and identity

Search matches the name field by exact bytes first, then proper byte prefix.
Order ascending by (exact=0 or prefix=1, name, path, numeric identifier start,
id), using unsigned UTF-8 bytes for strings. Never use row order, locale,
call counts, visibility, declaration body or resolver confidence as a tie-break.
Preserve every distinct row. Apply offset then limit to this global order.
A page beyond the end succeeds empty. Return the next offset only if more
rows remain. Do not retain a cursor or transaction between invocations.

Symbol by name counts **all exact** matches across languages, paths, packages
and signatures before limiting choices. Zero gives `TARGET_NOT_FOUND`, one
returns that declaration even if bodyless, two or more give
`AMBIGUOUS_TARGET`. Return the first 20 exact choices in search order and
the remaining count. Continue choices using search with that name, token
and offset 20, stopping at the first prefix. Symbol by ID is exact and
function-only. A module ID yields `TARGET_NOT_FOUND`.

[Symbol keys](../graph.blood) frame language, scope, package, path, owner
sequence, kind, spelling and discriminator with a version. They omit root
and generation. A unique function normally survives line shifts. Renaming
or moving it changes identity. All same-file duplicates acquire
`@<identifier start>`, including signatures and implementations. Adding or
removing a duplicate can change every ID in that group. A reused offset
can even select a different declaration. Pair IDs with root and snapshot
for follow-ups. An unpinned ID always means the current indexed row.

Include conditional Go declarations as syntax candidates. Do not choose an
OS, resolve overloads or turn an unsupported call decision into a missing
declaration. Imports, aliases, JSX uses, methods, classes, nested functions
and arbitrary variables do not generate additional hits. The graph has no
complete inventory of excluded constructs. A miss means absent from indexed
function rows. Never diagnose a particular unsupported construct from a miss.

## Read and failure order

1. After argument validation use the [scoped reader pattern](../storage.blood).
   Open read-only, begin one transaction and check cwd, mode, root, versions,
   generation and metadata. Validate graph_files extractor versions and
   recompute the manifest using refresh's sorted JSON-encoded triples
   (relative path, digest, extractor) plus the mode string. Verify the graph
   token with the publisher's formula. Share these routines with the writer.
   Reject missing, foreign, incompatible or inconsistent indexes. Never
   migrate on read. Retry Busy from open through result construction on a
   fresh handle, four attempts total. Discard partial answers.
2. Strict mode checks listed scoped paths and content digests for explicit
   indexes. Additions outside that list are invisible. For discovery repeat
   [discovery](DISCOVERY.md) and compare full eligible membership and bytes.
   Treat missing, unsafe, unreadable or changed inputs and incomplete scans as
   `STALE_INDEX`. Recheck root and inputs before emitting a strict answer,
   including misses and ambiguity. No filesystem scan prevents edits after
   the final observation. Snapshot-only skips source checks, retains cache
   and token validation and reports `unchecked`.
3. After the initial freshness check compare the optional token against the
   transaction's graph token. A mismatch gives `STALE_CONTEXT` with
   `currentSnapshot`, even in snapshot-only mode. There is no history lookup.
   A concurrent publication may leave a reader on a complete older image.
   Never combine metadata from one open with rows from another.
4. Validate selected rows before output. Require matching file, name,
   nonempty ID, valid JSON, positive line and ordered nested byte ranges.
   Strict mode also checks UTF-8 boundaries and identifier bytes against
   verified buffers. Reject corrupt data as `INDEX_UNAVAILABLE`. Never skip a
   broken row to manufacture uniqueness or return stale source text.

### Accepted read cost

Owner decision of 2026-12-23. This slice keeps the full check and does not
change the storage format. Gemini Neon raised the cost as finding P2 on
`6733883`. The owner accepted it for this stage. Neon has not closed it.

- **What is read.** Every search and every symbol lookup by name decodes the
  stored facts of every indexed file, one at a time, also with
  `--snapshot-only` and for misses. A found ID reads one file's facts. A
  missing ID reads all of them before reporting `TARGET_NOT_FOUND`.
- **Why.** In `vena-graph-v2` the facts are the only independent evidence that
  no row is missing and that the page boundaries are right. Checking only the
  files on the page would miss a lost row or a corrupt sort key elsewhere.
- **Known cost.** Work grows with total facts size, not with the page. Facts
  include call sites, which a lookup parses and discards. In one synthetic
  index of 200 files with 50 calls each, facts held 2,465,000 characters,
  declarations 47,000 of them, for 139,800 bytes of source.
- **Freshness cost.** Default strict mode also reads and hashes every indexed
  source file twice per query, before and after the lookup. The storage format
  does not affect this work.
- **Memory.** Fact checks hold one file's record at a time. Sorting retains
  `offset + limit` rows. With 200,000 synthetic matches, peak RSS was 19 MB at
  offset 0 and 203 MB at offset 150,000. Strict Discovery also holds all
  accepted sources at once, up to its 64 MiB total. Strict explicit indexes
  hold one source at a time, as raw bytes and as decoded text, so the peak is
  about twice the largest file. A file that grew to 200 MiB after indexing
  peaked at 425 MB before `STALE_INDEX`. Files above 1 GiB are refused by size
  before they are read.
- **Depth limit.** The engine refuses to retain more than 128 MiB of sorted
  rows. A deep offset can reach that before the matches end, even when it came
  from `nextOffset`, and returns `RESULT_TOO_LARGE`. In the same index offset
  199,999 failed. The threshold depends on path and name lengths. An offset at
  or past the end sorts nothing and still succeeds empty.
- **When to revisit.** A separate optimization stage may change the storage
  format. It follows the merge of this slice and Graph Extensions into `main`
  and precedes connecting Context. Its target is a search under 100 ms with
  5,000 files, confirmed by measurement. The decision does not say whether
  that means strict or snapshot-only, so the stage must report both until the
  owner names one. It also decides which checks belong to a query and which to
  publication. No design is chosen yet.

## Output contract

Use the proposed [shared envelope](MCP.md) as one compact UTF-8 JSON object
plus LF on stdout with `--json`, including domain errors. Example for an
empty strict search (illustrative token).

```json
{"schema":1,"snapshot":"0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef","freshness":"checked","coverage":"partial","results":[],"omitted":0,"warnings":["FUNCTIONS_ONLY"],"nextOffset":null,"error":null}
```

Both verbs return the same hit shape. For the opening fixture, the second
hit has these fields (ID shown in full).

```json
{"id":"id:0000000973796d626f6c2d76310000000374737800000005622e7473780000000000000005622e747378000000000000000866756e6374696f6e000000047361766500000000","name":"save","kind":"function","language":"tsx","path":"b.tsx","package":"","conditional":false,"visibility":"local","line":1,"nameSpan":[9,13],"declarationSpan":[0,18],"bodySpan":[16,18]}
```

Paths are slash-separated and root-relative. Language is `go`, `ts` or `tsx`.
Line is the one-based identifier line. Ranges are zero-based half-open UTF-8
bytes from (start, stop), (extent, end) and (body, body_end). The last pair
is null for (0,0). For arrows it covers the stored value expression. An
export wrapper can lie outside the declaration. No excerpts or absolute roots.

Coverage stays partial with the fixed warning above. On success omitted counts
matches remaining **after** this page. Symbol success has one result, zero
omitted and null nextOffset. Domain errors have empty results and null
nextOffset. Set error to an object with code, adding choices on ambiguity
(omitted counts remaining exact choices) or currentSnapshot on token
mismatch. Only target errors retain verified snapshot metadata or its
unchecked equivalent. Other errors use null snapshot, stale freshness for
STALE_INDEX and unchecked otherwise. Never include SQL, source or raw paths
in diagnostics.

| Exit | Meaning |
|---|---|
| 0 | Search page including zero hits, or one symbol |
| 2 | Invalid invocation, usage on stderr only even with JSON |
| 3 | TARGET_NOT_FOUND or AMBIGUOUS_TARGET |
| 4 | STALE_INDEX, STALE_CONTEXT, INDEX_UNAVAILABLE or INDEX_BUSY |
| 1 | RESULT_TOO_LARGE, internal failure or output failure (INTERNAL_ERROR where deliverable) |

Bound compact JSON to 60,000 bytes excluding LF, also for text mode.
If necessary shorten a page or choice list from the tail, update omitted
and nextOffset where applicable and continue from the actual returned count.
If fewer than 20 choices fit, use that count for the search continuation.
If even one required hit cannot fit or its ID exceeds the input cap, refuse
with RESULT_TOO_LARGE. The same code reports an offset too deep for the
engine to sort, see [read cost](#accepted-read-cost). Narrow the query then.
Never emit a partial object. Output I/O failure can
prevent error delivery. In text mode print snapshot, freshness, coverage,
omitted and next offset followed by one escaped `path:line name kind id`
per hit and the three ranges. Send text errors and choices with available
snapshot metadata to stderr only. Escape terminal controls in all text.

## Acceptance oracle

Extend the opening fixture with the following exact UTF-8 strings (JSON
escapes, no implicit newline). Use a fresh cache, then repeat with reversed
explicit inputs and a full rebuild. Compare ordered facts independently of
tokens. Assert exits, streams, schema, complete IDs and slices against
hand-labelled expectations, independently of the query code.

| Path | File contents |
|---|---|
| c.ts | `"function save(x: string): string;\nfunction save(x: string) { return x }"` |
| d.ts | `"export const saveAs = () => 1"` |
| e_linux.go | `"package p\nfunc save() {}"` |
| f.ts | `"// 😀\r\nexport function café() {}"` |
| g.ts | `"function Save() {} function unsaved() {}"` |
| h.ts | `"import { save as put } from './a'; class Box { save() {} } function outer(){ function inner() {} put() }"` |

| Stimulus | Required observation |
|---|---|
| search save, limit 2 | Pages [a.ts, b.tsx], [c.ts@9, c.ts@43], [e_linux.go, d.ts]. Here @ denotes the stored suffix. Offsets 0, 2, 4 yield omitted 4, 2, 0 and next 2, 4, null. Offset 6 or 99 returns empty. |
| symbol save | Exit 3 with the first five exact rows above. No saveAs. Each returned ID round-trips to one hit. c.ts line 1 has null body, line 2 has [59,71). Go has package p, conditional true, name [15,19). |
| search sav, symbol sav, symbol saveAs | Same six search hits. Exact sav misses (3). Unique arrow succeeds with name [13,19), declaration [13,29), body [22,29). |
| search Save, ave, %, s_ and a single quote separately | Only Save matches the first query. All others succeed empty. No SQL pattern or substring expansion. |
| symbol café, search decomposed cafe followed by U+0301 | First returns line 2, name [25,30), declaration [16,35), body [33,35). Second returns empty. |
| search put, inner, Box or unknown | All empty. No extra save from the method. Exact outer succeeds. An existing module ID and `id:00` each miss. |
| Separate fixture with z.ts defining saveA and a.ts defining saveZ | search save orders z.ts before a.ts. Insert exact save in zz.ts and it ranks first. |
| Separate file with `function f() {}` followed by 85 ASCII spaces and another `function f() {}` | Identifier starts 9 and 109. The @9 row precedes @109 even under reversed insertion order. Removing the second declaration removes the first suffix. |
| 101 tiny files 000.ts through 100.ts each defining x | Default page and ambiguity choices contain 000–019 with 81 omitted. Limit 100 then offset 100 yields 100 and 1 without repeats. Exercise byte shortening separately with long paths and a single oversized row in a synthetic reader test. |
| Invalid inputs | Empty query, 129 copies of é, malformed `id:ff@-1`, uppercase token, limits 0/101/1.5, overflowing offset, unpinned positive offset and duplicate flags each exit 2 with empty stdout. 128 copies of é are accepted. |
| Add one LF before both c.ts declarations and before a.ts | Before refresh strict returns STALE_INDEX even with a wrong token. Snapshot-only with old token returns old rows unchecked. Refresh changes suffixes to @10 and @44, keeps a.ts ID, advances its line. Old pinned page and ID return STALE_CONTEXT. Unpinned old duplicate ID misses. |
| No-op refresh, then edit and revert with refresh after each | No-op preserves token. Reversion restores original facts with a different token. Same-size same-mtime edit must fail strict checks. A failed parse refresh preserves the last published image. |
| Add eligible file, remove listed file, swap listed file to outside symlink | Addition stales discovery only. Deletion or unsafe replacement stales both strict modes. No outside read. Empty discovery after refresh gives zero hits and target miss. |
| Foreign root, legacy cache, wrong extractor, corrupt declaration, busy on every attempt | First four give INDEX_UNAVAILABLE, last gives INDEX_BUSY. No rows, cache creation or repair. Race a publication between page reads and require a complete pinned image or explicit failure. |

## Gaps and minimal delivery order after approval

1. One test owner freezes the cases above in a new synthetic CLI suite using
   the [graph test](../tests/graph.py) harness pattern. Capture the initial
   usage failures. Verify graph rows independently before blaming lookup.
2. One storage owner factors read-only generation validation and strict
   observation out of existing paths. The current reader checks legacy
   manifests and returns a callers Answer. It cannot safely serve graph
   pagination as-is. Keep the existing callers and MCP contracts unchanged.
3. One query owner implements Blood selection over bound parameters.
   graph_names supports equality. Probe binary prefix range and ordered
   batching on pinned bsqlite before relying on them. Start with exact ID
   and exact name, then literal prefix. Numeric start is buried in JSON.
   Sorting IDs would misorder decimal suffixes. Stream bounded batches,
   sort same-name/path groups numerically and count remaining matches.
   Bound group memory explicitly or refuse oversized work. Avoid decoding
   whole file facts per hit. Cache package and conditional metadata per
   returned path. A composite index or projected columns require a separate
   versioned storage decision if the reader cannot meet these constraints.
4. One CLI owner wires dispatch, validation, serialization and help. Run the
   [test gates](TESTING.md), including native graph, discovery, publication,
   diagnostics, callers and MCP regressions. Confirm clean stdout, no writes
   to the checkout and deterministic reopen behavior. Give Astra and Neon
   the same frozen revision and evidence independently for correctness and
   code quality review. Resolve blockers and repeat both reviews before
   integration. No benchmark or expansion of the parser surface in this slice.
