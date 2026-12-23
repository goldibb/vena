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

Graph v2 with extractor12 rebuilds v1 in the staging transaction. The callers
tables did not change, so `callers` and MCP still read a v1 cache before its
first refresh. A refresh also rebuilds from source if an extension table,
its uniqueness constraint or any of its rows is missing. The file seal
rejects accidental changes to reused facts and keeps the live cache. Recover
with `--full`. A seal is not a defense against hostile replacement.
Resolver and symbol IDs are unchanged. Opening, freshness and token checks
belong to the outer reader. No live Context, Impact or transport changes are
included.

Equal raw declarations fold into one symbol, and equal raw sites into one
site. Conflicting facts at one position abort the publication. Resolution is
deterministic for each unique site and relation.

### Limits

The publisher counts declarations, decisions and steps, plus the compact JSON
size of every declaration, site and decision, including raw duplicates. It
also counts the text held by derived stream rows, with its own 64 MiB limit.
Storage envelopes and indexes are not counted. These are logical limits, not
a measured memory ceiling.

Exceeding a limit never fails indexing. The publisher stores the counters and
coverage with an empty stream table, and callers keep working. Opening a
cursor then fails with ResourceLimit. Invalid access fails with Corrupt. They
are meant to map to PREPARATION_LIMIT and INDEX_UNAVAILABLE.

## Declarations

Components are half-open UTF-8 ranges over the exact source buffer. The
signature starts at extent and ends at signature_end. The executable starts
at body and ends at body_end, with two zeros for prototypes.

Exposure is the language visibility.

| Value | Meaning |
|---|---|
| export | Go name starting with Lu, or an inline web `export` |
| default | Inline web `export default` declaration |
| local | Not exported in Go, or no ES export form in the web file can expose it. CommonJS assignments are not inspected |
| unknown | The web file has an export list, a default expression or `export =` that may expose the binding |

A re-export with a source and an empty `export {}` do not affect local
bindings. The older visibility field still serves Search and callers.

## Lines

A site carries its full physical line only if the line is safe to quote alone.
A zero line_end withholds it. The adapter withholds a line that

- cuts a multiline token, template or template type,
- is shared by two module statements,
- holds anything but whitespace outside the owner of the site, or
- for a use at module scope, touches a declaration that does not contain it.

Extraction outside graph mode never publishes line ranges.

## Coverage

Coverage is partial even for indexed leaves. It counts unresolved calls by
outcome, and every import, module and JSX relation as other_roles. An
unresolved use also counts once for each symbol it lists as an alternative.
An ambiguous module specifier lists the module symbols. Directional counts
overlap by the shared counts.

## Cursors

Within one transaction open_stream seeks the first key by tag and endpoint.

| Tag | Endpoint | Peer |
|---|---|---|
| incoming, reference-in | Target symbol | Owner of the site |
| outgoing, reference-out | Owner of the site | Target symbol |
| alternative | Candidate symbol | Owner of the site |
| probe | stream_key(value, name_key) or stream_key(module, path) | Owner of the site |

Incoming and outgoing hold direct calls, and the reference tags other bound
relations. Only unresolved uses have alternative and probe rows.

Rows follow the global Blood tuple order, including numeric offsets. Each
advance returns one complete row or EOF. The cursor is private to the
transaction and only a logical advance counts as inspection. The unique index
covers a SHA-256 digest of the canonical row. Readers check schema, counters,
digest, canonical form and order on the rows they visit. They do not audit
unrelated rows.

## Native records

Slot names in [records.blood](../records.blood) must match the enums in
[graph_ranges.h](../native/graph_ranges.h), [go.c](../native/go.c) and
[web.c](../native/web.c).

## Integration

Search also derives Eq for Declaration, moves the graph_symbols schema into a
constant and adds manifest, token and declaration key helpers. Keep those with
the v2 format, extractor12, the extension hooks and the charge in add_symbols.
Its synthetic Declaration in search_tests.blood needs signature_end 12 and
exposure local for the function f fixture. The only storage.blood change
accepts v1 in read_generation. Run both branches' regressions afterwards.
