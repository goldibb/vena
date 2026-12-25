# Graph extension adapter

## Unicode data

[native/uppercase.inc](../native/uppercase.inc) holds the General_Category=Lu
ranges used for Go export status.

- Source: Python's `unicodedata`, built from the Unicode Character Database
  at https://www.unicode.org/Public/15.0.0/ucd/.
- Version: 15.0.0.
- License: [Unicode License V3](UNICODE-LICENSE.txt).
- Obligations: keep the copyright and permission notice with every copy of
  the data, including binaries, or in associated documentation. Do not use
  the name of a copyright holder to promote the software without written
  permission.

`python3 native/uppercase.py` rewrites the table and `--check` compares it.
Both need a Python with Unicode 15.0.0 data, such as 3.12, and stop with a
message otherwise. The extension test runs the comparison, or reports a skip
on another Python. Vena itself gains no runtime dependency.

## Publication

The tables are described in the [index format](INDEX_FORMAT.md). A refresh also
rebuilds from source if a graph table, an index or a row of a file, symbol,
summary or stream is missing. The seals of a file reject accidental changes to
reused facts and keep the live cache. A refresh counts stream rows but does
not read them. Recover from a changed row or seal with `--full`. A seal is not
a defense against hostile replacement.
Resolver and symbol IDs are unchanged. Opening, freshness and token checks
belong to the outer reader. No live Context, Impact or transport changes are
included.

Equal raw declarations fold into one symbol, and equal raw sites into one
site. Conflicting facts at one position abort the publication. No current
extractor emits copies. The stored row counts them, and search sees one.
Resolution is deterministic for each unique site and relation.

### Limits

The publisher counts declarations, decisions and steps, plus the compact JSON
size of every declaration, site and decision, including raw duplicates. The
limits are those of the [read contract](GRAPH_READ_CONTRACT.md) and no others.
Storage envelopes and indexes are not counted. These are logical limits, not
a measured memory ceiling.

They also bound the streams. A bound decision has two rows and every other
row takes a counted step, so an image has at most 1,000,000 rows. A row holds
numbers and the path of its use. Probe rows add text that repeats text
already counted in their decisions. In practice the 64 MiB of facts comes
first. One measured direct call took about 600 bytes with short paths and
about 2,000 in a 260 byte directory, because decisions hold symbol IDs.

Exceeding a limit never fails indexing. The publisher stores the counters and
coverage with an empty stream table, and callers keep working. Opening a
cursor then fails with ResourceLimit. The counters have a digest, so a lowered
value fails with Corrupt instead of showing an empty stream. So does any other
invalid access. The two errors are meant to map to PREPARATION_LIMIT and
INDEX_UNAVAILABLE.

## Declarations

Components are half-open UTF-8 ranges over the exact source buffer. The
signature starts at extent and ends at signature_end. The code that runs
starts at implementation and ends at body_end. For an arrow or a function
expression, body starts earlier, at the whole initializer, which is the body
span that search publishes. Otherwise both starts are equal. A prototype has
zeros for body, implementation and body_end.

The signature of a prototype is its whole declaration node. In TypeScript
and TSX the node ends at its semicolon. Without one, it includes every
comment that follows before the next line feed outside a comment, so a
block comment that starts there counts with all its lines. An edit of such a
comment alone changes the bytes of the signature. In Go, a comment after the
prototype stays outside the signature and does not change it.

Exposure is the language visibility.

| Value | Meaning |
|---|---|
| export | Go name starting with Lu, or an inline web `export` |
| default | Inline web `export default` declaration |
| local | Not exported in Go. In a web file, not exported inline and nothing below applies |
| unknown | The web file has an export list, a default expression, `export =`, `export as namespace` or an exported import alias, also inside a namespace. Any of them may expose the binding. So may a declaration file such as a.d.ts, where a module can export every declaration implicitly |

A re-export with a source and an empty `export {}` do not affect local
bindings. Exposure describes the binding, not its value: a function copied
into another exported variable or a CommonJS export stays local. So does a
top-level name of a script without imports or exports, although other scripts
of the same program can see it. The older visibility field still serves Search
and callers.

## Lines

A site carries its full physical line only if the line is safe to quote alone.
A zero line_end withholds it. The adapter withholds a line that

- cuts a multiline token, template or template type,
- is shared by two module statements,
- holds anything but whitespace outside the owner of the site, or
- for a use at module scope, touches a declaration, import or export that does
  not contain it.

Extraction outside graph mode never publishes line ranges.

## Coverage

Coverage is partial even for indexed leaves. It counts unresolved calls by
outcome, and every import, module and JSX relation as other_roles. A digest
binds each summary to its symbol. An unresolved use also counts once for each
symbol it lists as an alternative. An ambiguous module specifier lists the
module symbols. Directional counts overlap by the shared counts.

## Cursors

Within one transaction open_stream seeks the first row by tag and endpoint.
A stored row refers to symbols and files by number. Readers get the names back
with each row.

| Tag | Endpoint | Peer |
|---|---|---|
| incoming, reference-in | Target symbol | Owner of the site |
| outgoing, reference-out | Owner of the site | Target symbol |
| alternative | Candidate symbol | Owner of the site |
| probe | stream_key(value, name_key) or stream_key(module, path) | Owner of the site |

Incoming and outgoing hold direct calls, and the reference tags other bound
relations. Only unresolved uses have alternative and probe rows.

The rows of one cursor follow path, start, stop, role and relation, with
numeric offsets. The site ID is not stored, because it is path, start, stop
and role joined by colons.
Each advance returns one complete row or EOF. The cursor is private to the
transaction and only a logical advance counts as inspection. The unique index
covers tag, endpoint, key and use. A hash binds the row to these and to the
public IDs behind its numbers. An altered name or number therefore fails with
Corrupt instead of relabeling rows, and a lost row fails the count when a cursor
opens. Readers check schema, counters, hash and order on the rows they visit.
They do not audit unrelated rows. If the tag, endpoint or key of a row
was altered, or its entry in the sort index, its own stream lacks it without an
error. A cursor of the stream that it moved to never shows it, and fails if the row
itself was altered. Fix this before a command reads streams.

A cursor reads 32 rows at a time. It verifies the whole file of each symbol it
names and keeps the public IDs of these files until it is dropped.

Owner decision of 2026-12-24: the digests protect the local database against
accidental damage, such as a crash, a torn write or a bug. A deliberate edit
that recomputes them is out of scope, because the database can be rebuilt from
source and whoever can replace it already has access to the user's files.

## Native records

Slot names in [records.blood](../records.blood) must match the enums in
[graph_ranges.h](../native/graph_ranges.h), [go.c](../native/go.c) and
[web.c](../native/web.c).

## Search

Search validates every declaration it reads with coherent_decl, which the
extractors share, and derives symbol IDs with the publisher's declaration_key.
Its body span and order did not change with v2 or v3.
