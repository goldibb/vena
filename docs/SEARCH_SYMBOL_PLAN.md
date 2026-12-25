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
| [Graph storage](../graph_storage.blood) | Require one graph_meta row with the current graph format ([index format](INDEX_FORMAT.md)), resolver `syntax-v2` per the [read contract](GRAPH_READ_CONTRACT.md), matching root and current instance, generation, manifest and token. Input mode comes from vena_meta.format. graph_files holds relative path, digest, extractor, package, counts and seals. |
| [Symbols](../graph_rows.blood) and [declarations](../graph.blood) | graph_symbols holds the spans, flags, name and sort key of each declaration, and one row for each module, which is no hit. The public ID follows from path, package and name and is not stored. Joining edges would lose unreferenced declarations and multiply popular ones. |
| [Go extraction](../main.blood), [web extraction](../web.blood) and [web scanner](../native/web.c) | Syntax evidence includes Go functions, TS/TSX top-level functions, signatures and supported variable declarators with arrow or function values. Visibility is the stored label (`go`, `local`, `export`). It does not establish accessibility. Go package and conditional flag are columns of graph_files. |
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
  the prefix. The path in the key only finds the file, then the entire key must
  equal the ID of a symbol in it. Never retry as a name.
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
4. Validate selected rows before output. Require a matching seal and sort key,
   positive line and ordered nested byte ranges.
   Strict mode also checks UTF-8 boundaries and identifier bytes against
   verified buffers. Reject corrupt data as `INDEX_UNAVAILABLE`. Never skip a
   broken row to manufacture uniqueness or return stale source text.

### Read cost

The first version read the facts of every file on each search, because the
format had no other evidence that no row was missing. The
[compact index](INDEX_FORMAT.md) replaced this on 2026-12-25 (owner decision
D1-a).

- **What is read.** Every lookup reads the schema, one short row per file and
  the sort keys of all symbols. A name lookup then reads one page of the sort
  index and the facts of the files on it. An ID names its file, so a hit and a
  miss both read at most one file. No lookup reads uses.
- **What stops a lookup.** A lost or added declaration of any file and an altered
  sort key, by a digest of all keys. A name lookup also counts the keys that
  match and those before its first and last hit. An index entry that is missing
  or leads elsewhere therefore gives `INDEX_UNAVAILABLE`, never a shorter answer.
- **What is not noticed.** Other damage in a file that is not on the page. It does
  not change the answer. The next refresh reads the facts of every file.
- **Freshness cost.** Default strict mode also reads and hashes every indexed
  source file twice per query, before and after the lookup. The storage format
  does not affect this work.
- **Memory.** A lookup holds the list of files and the facts of one file at a
  time. The engine keeps the numbers and sort key of every match before the page.
  It refuses to keep more than 128 MiB, so a very deep offset can return
  `RESULT_TOO_LARGE`, even when it came from `nextOffset`. A sort key holds
  the name and the path, and the first version kept whole hits instead.
  Strict Discovery also holds all accepted sources at once, up to its 64 MiB
  total. Strict explicit indexes hold one source at a time, as raw bytes and
  as decoded text, so the peak is about twice the largest file. A file that
  grew to 200 MiB after indexing peaked at 425 MB before `STALE_INDEX`. Files
  above 1 GiB are refused by size before they are read.
- **Target.** The 100 ms goal at 5,000 files applies to `--snapshot-only`.
  On one Apple Silicon Mac with 100,000 synthetic declarations, prefix
  searches on the first page, exact lookups and misses had medians of
  23–35 ms at `632d500` and 30–48 ms at `10184ee`. Strict mode also checked
  the source files and took 321–336 ms and 398–592 ms respectively.
  At offset 99,980 the snapshot-only medians were 71 ms and 100 ms,
  and the strict medians were 358 ms and 721 ms.
  A separate run alternating the same two binaries under load gave medians
  of 125 ms and 141 ms at that offset, with maxima of 168 ms and 173 ms.
  Deep pages can exceed the target. At `10184ee` the snapshot-only queries
  used 16 MB of peak RSS on the first page and 46 MB on the last.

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
engine, see [read cost](#read-cost). Never emit a partial object. Output I/O failure can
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

This section records the plan for the first version, with the graph format of
that time. [Read cost](#read-cost) describes the current one.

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
