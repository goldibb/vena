# Index format

One SQLite file holds two groups of tables in one transaction. The callers
tables (`vena_*`) serve `callers` and MCP. The graph tables (`graph_*`) serve
`search` and `symbol`, and exist only in scoped indexes. The definitions are
in [storage.blood](../storage.blood) and
[graph_schema.blood](../graph_schema.blood). This page explains why they look
as they do and what a reader may rely on.

## Versions

| Value | Where | Meaning |
|---|---|---|
| `vena-callers-v5` | `vena_meta.format` | Written with `--db`, callers tables only |
| `vena-graph-explicit-v3` | `vena_meta.format` | Written with `--cache` and a list of files |
| `vena-graph-discovery-v3` | `vena_meta.format` | Written with `--cache --discover` |
| `vena-graph-v3` | `graph_meta.format` | Graph tables |

No reader accepts an older format, and none migrates. `index --cache` replaces
an older index in its transaction, `index --db` only with `--full` and never one
that was written with `--cache`, such as the old `vena-discovery-v1`. The graph
keeps its instance and raises its generation, so a token of the older graph
is recognized as old. Nothing else of the older index is reused.

An upgrade of a cache must recognize its format and, if `graph_meta` exists,
the graph format. Some older indexes have no graph table. If the table
exists, it must have exactly one row. An unknown format or a missing or
duplicate row prevents even `--full` from rebuilding the cache. Use another
cache directory. A different resolver with two known formats allows a
rebuild. The resolver alone does not tell us the age of the index.

## Numbers instead of texts

Files, symbols and uses have integer keys: `file_id`, `sym_id` and `site_id`.
A full build of the graph assigns them in the order of the paths and of the
facts in a file, so equal inputs give equal rows. The callers tables number
files in the order of the input. Texts with few possible values are
codes. Their tables in [codes.blood](../codes.blood) are part of the format: a
code is a place in a table, so add texts at the end and never move one.
Paths, names and specifiers are stored once per file, symbol or use.

Public IDs are not stored. They follow from path, package and name, and a
duplicate name adds its start. An ID contains the path, so a reader finds the
file first and then compares the whole ID with those of the file.

`search_ord` and `site_ord` are sort keys in one BLOB. SQLite compares BLOBs by
unsigned bytes, texts in them end with a zero byte and numbers are big endian,
so the order equals that of the separate fields.

## Callers tables

`vena_files` maps each file number to its absolute path, display path, source
digest, Go package and a `proof` of 96 to 8256 bytes. The two indexes on `file_id` retrieve
the definitions in `vena_defs` and the calls in `vena_calls`. The old indexes
on names could hide a matching row if they lost an entry. They are gone.

The [writer](../caller_rows.blood) builds the proof from extraction results.
All numbers below occupy eight bytes in big-endian order except the one-byte
tags. Each text starts with its length in bytes followed by its UTF-8 bytes.

1. All but the last 64 bytes hold a Bloom filter. Allow two bytes per
   definition or call, counting repetitions. Round up to a power of two,
   with a minimum of 32 bytes and a maximum of 8192. For each name, hash the
   raw UTF-8 with SHA-256. Pair bytes 0, 1 and 2 with bytes 3, 4 and 5,
   respectively. Each pair selects bit `(first + 256 * second) % bit_count`,
   least significant bit first within each byte.
2. The next 32 bytes hold the SHA-256 digest of all definitions, then all calls, in
   extraction order within this file, including repetitions. A definition
   encodes tag 0, visibility code and name. A call encodes tag 1, line, name,
   import specifier and owner. Physical row numbers can change.
3. The final 32 bytes hold the SHA-256 digest of the file number, path, source
   digest, package, filter and row digest. The public snapshot token already
   covers the display path, which can change without reparsing.

A negative filter rules out a file only after checking its header. A positive
filter still requires an exact name match. A saturated filter may make a lookup
read every file. Checksums guard against accidental damage in a trusted cache.

## Graph tables

| Table | One row per | Notes |
|---|---|---|
| `graph_meta` | index | Format, root, instance, generation, manifest, resolver, token, digest of the sort keys and the next free numbers |
| `graph_files` | file | Path, digest, extractor, package, counts and two seals |
| `graph_symbols` | module or function | Spans, flags, hash of the public ID, sort key |
| `graph_sites` | use | Import, call or JSX use with its owner |
| `graph_decisions` | use and relation | Outcome, reason, binding, alternatives as numbers. The numbers are files for the reason `module` and symbols otherwise |
| `graph_edges` | bound relation | Source and target symbol |
| `graph_deps` | file and probe | What a file looked up, with prefix `m:` for a module path and `v:` for a name |
| `graph_coverage` | symbol | 15 counts, five each for incoming, outgoing and shared: four kinds of unresolved calls, and all relations other than calls |
| `graph_streams` | tag, endpoint, key and use | [Ordered reads](GRAPH_EXTENSIONS.md#cursors) |
| `graph_preparation` | index | Counters of the [limits](GRAPH_EXTENSIONS.md#limits) |
| `graph_file_prep` | file | The share of a file in these counters |

The next free numbers, `graph_decisions`, `graph_edges`, `graph_deps`,
`graph_file_prep` and `graph_files.uncertain` have no reader yet. The last one says why names of a file
stay unresolved. They let a later version change the graph of one file without
another format.

## Writing

Rows go into new tables in ascending order and without indexes. The indexes
follow in the same transaction. The engine then fills its pages, while an index
that exists before its rows leaves many half empty. Only a refresh that keeps the
callers tables also keeps their indexes. The writer loads with
foreign keys off, as a parent can follow its children, and then looks for rows
of every table that refer to a missing one. The tests also run
`foreign_key_check` and `integrity_check`.

The writer packs a changed index before publication only when more than a
quarter of its pages are free. This can happen after a format upgrade or the
removal of many files.

## Checks

- **Seals.** `decl_seal` covers path, package, condition and all declarations of a
  file, `site_seal` its uses. Whoever reads facts of a file recomputes the seal.
  The seals are SHA-256, the shorter `row_hash` and `id_hash` are its first 64
  bits.
- **Derived columns.** Sort key, ID hash and duplicate flag follow from the facts.
  They are compared with the facts and not covered by the seal. The ID hash
  goes into the hashes of stream and coverage rows. Stage 4 can then compute
  those without the ID.
- **Rows of streams and coverage** carry a hash that includes the public IDs
  behind their numbers. A row that points to another symbol fails. A row is
  missing from its own stream without an error if its tag, endpoint or key was
  altered, or if its entry in the sort index was. The older format noticed that.
  Another stream never shows the row. It stops with an error if the row itself
  was altered, and usually not if only its entry was. No command reads streams
  yet.
- **Lost rows** show in counts: per file for declarations and uses, in
  `graph_preparation` for streams. A cursor counts the streams in the table and
  through the sort index. That needs `INDEXED BY`, as the engine otherwise reads
  the table as soon as a few hundred entries match. Streams have at most
  1,000,000 rows, about as many as `INDEXED BY` can take.
- **Sort keys** of all symbols have one digest, `graph_meta.sort_digest`, over
  the keys in the order of `sym_id`. A lookup computes it again from the table.
  A search by name also counts there how many keys match and how many come before
  its first and last hit. Whatever is wrong with the sort index, an answer is
  then complete and in order, or an error.
- **Search** verifies the facts of the files it returns. By owner decision of
  2026-12-25 it does not read other files. Damage to them that leaves the sort
  keys alone does not change an answer. The next refresh checks their seals.
- **Refresh** reads the facts of every file. If nothing changed, it also compares
  the digest, looks up each symbol by sort key and each file by path, and counts
  the entries of both indexes. It builds the graph again if one of these does not
  fit. Above 1,000,000 symbols it does not notice added entries, which no search
  returns. A duplicate key in a unique index can prevent the engine from
  writing to the file. On `Error.Corrupt` a normal refresh first suggests
  `--full`. If that also fails with `Error.Corrupt`, the CLI suggests deleting
  the damaged cache file for `--cache` or choosing another file for `--db`.
- **Recovery.** Even a file that a reader can open may have a header or data
  page the writer refuses. For `Error.Unsupported` with current or unreadable
  format markers, the CLI suggests building in another cache directory or
  database file. A failed `--full` with this error also points to another
  destination, even if an old format marker is readable.
  Some errors have no hint, including `Error.NotFound` for
  missing tables. The same fallback works then. Recovery hints are text only.
- **Caller queries.** The CLI and MCP recompute `vena_snapshot.token` from the
  path, content digest and display name of every file before opening any source.
  Both readers check the definitions of the callers tables and indexes.
  A scoped index needs one graph header whose root agrees with the snapshot.
  A manual database must have an empty snapshot root. Missing, duplicate or
  conflicting rows signal damage. A consistent index from a different
  checkout is stale. Passing a scoped index to `--db` refuses it before
  reading the snapshot. After the usual freshness and expected
  token checks, both readers verify all [file headers](#callers-tables) and
  stream the definitions and calls of files that pass the filter. The file
  number of each row must match the key used to find it. They verify
  the resulting digests even on a miss, an ambiguity or an oversized result.
  Damage to a row of a skipped file can go unnoticed but cannot affect this
  answer. A mismatch fails the query without returning any hits.
- **Caller refresh.** In a recognized current format, a missing or altered
  callers index or an orphan triggers a rebuild. If the table definitions
  themselves are damaged, the writer recreates the tables without counting
  removed paths. This still requires a readable format marker. When keeping
  the indexes, the writer checks every file proof and compares the number
  of rows read through each file index with its table, even when every input
  changed. Replacing a file also replaces its proof. A failed check leaves
  the previous publication untouched. A full rebuild skips reuse.
- **Not noticed in the graph tables.** A lost or altered row of `graph_decisions`,
  `graph_edges` or `graph_deps`, and altered values in `graph_file_prep`,
  `graph_files.uncertain` and the next free numbers. No reader uses these yet. A
  refresh after any edit and `index --full` write all of them again. A refresh
  without changes refuses edges that refer to a missing row.
- **Internal numbers.** A full graph assigns consecutive `file_id`, `sym_id`
  and `site_id` values from 1. Before reusing a graph, refresh compares the
  lowest and highest values with the expected range for each nonempty table. A value
  outside that range triggers a rebuild, even if the order of the rows and
  their seals are unchanged. This check alone cannot detect an exchange of
  two numbers in the range.
- **Coverage and streams.** A refresh without changes counts these rows but
  can keep altered values, including a bad `row_hash`. The internal readers
  check hashes when they read a row, with the missing-row limitation above.
  No current command reads these results. Use `index --full` to rebuild them
  and reset the internal numbers.

The checks protect against accidental damage, not against somebody who edits
the database and recomputes them.
