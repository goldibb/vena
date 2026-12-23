# Graph extension adapter

The Go adapter uses derived Unicode 15.0.0 General_Category=Lu intervals
from Python's unicodedata 15.0.0 (Unicode Character Database,
https://www.unicode.org/Public/15.0.0/ucd/). Retain the accompanying
[Unicode notice](UNICODE-LICENSE.txt) with redistributed data. Generation
requires Python only. No runtime library is added.

## Publication and consumption

Graph v2 with extractor12 rebuilds v1 and missing extension schemas in
the staging transaction. The existing resolver and IDs are unchanged.
The file seal checks accidental changes to reused facts, not hostile
replacement of the cache. Use only a compatible, pinned publication and
verified source bytes. Opening, freshness and token checks belong to the
outer reader. No live Context, Impact or transport changes are included.

Declaration components are half-open UTF-8 ranges. The signature starts
at extent and ends at signature_end. The executable starts at body and
ends at body_end, with two zeros for prototypes. Use exact source buffers.
The initializer start remains private to callback attribution. Exposure
records Go Lu and inline web named or default export syntax. Local means
no such inline export. Separate export lists are outside this subset.
Legacy visibility remains available to Search and callers. A zero line_end
withholds line evidence. The adapter rejects lines crossing multiline
tokens, shared module statements and non-whitespace outside an owner.
Coverage is partial even for indexed leaves. Directional counts overlap by
the shared counts, and other_roles is separate from call gaps.

The publisher counts raw declarations, sites, decisions and derived stream
keys by compact JSON size, including duplicate inputs. Storage envelopes,
indexes and summary metadata are separate. A site with conflicting facts
aborts before resolution. A decision is deterministic for each unique
site and relation. Preparation overflow uses ResourceLimit and invalid
access uses Corrupt for future PREPARATION_LIMIT and INDEX_UNAVAILABLE
mapping. Counters are logical limits, not a measured memory ceiling.

Within one transaction open_stream seeks the first key by tag and endpoint.
Use incoming/outgoing for direct calls, reference-in/reference-out for other
bound relations. For gaps use alternative with stream_key(symbol, ID) or
stream_key(module, path), and probe with stream_key(value, name_key) or
stream_key(module, path). Each advance returns one complete tuple or EOF.
The cursor is private to the transaction. Only a logical advance counts
as inspection. The unique index covers the canonical serialization of
the entire tuple. Physical position follows global Blood tuple order,
including numeric offsets. Readers check schema, bounds, canonical form
and monotonicity on consumed rows. They do not audit all unrelated rows.

## Integration

Search at 42dfaeb adds Eq to Declaration, a schema constant and manifest
and token helpers. Keep those and the v2 fields, extractor and extension
hooks. Its synthetic Declaration in search_tests.blood needs signature_end
12 and exposure local for the function f fixture. The Go adapter changes
precede CLI dispatch in main.blood. No storage.blood changes are required.
Run both branches' regressions after the integration owner reconciles them.
