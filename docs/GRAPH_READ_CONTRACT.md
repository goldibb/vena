# Reading a published graph

This is the delivery contract for [Search and Symbol](SEARCH_SYMBOL_PLAN.md)
and a design constraint for [Context](CONTEXT_ENGINE_PLAN.md) and
[Impact](IMPACT_ANALYSIS_PLAN.md). Baseline `86d990c` had only the publisher.
Search and Symbol read the graph now. Context and Impact have no reader yet.
The [review](CONTEXT_IMPACT_REVIEW.md) records issues in their original
drafts.

## First failing case

Index two files defining the same function. Read one result and retain its
graph token. Add an eligible third file under Discovery. Strict continuation
must report `STALE_INDEX`. Refresh and retry with the old token. Expect
`STALE_CONTEXT`, never a mixed page. A new search returns three declarations.
A name lookup reports ambiguity even if only one choice fits.

## One observation per answer

1. Validate arguments and external cache scope. Open the canonical checkout's
   published database read-only. Pin one transaction. Retry busy operations
   from the beginning with a fresh handle at most four attempts total.
   Discard all intermediate results. No reader creates or repairs a cache.
2. Require one compatible metadata row per table. Check root, input mode,
   instance, generation, extractor versions, manifest and token using the
   [publisher](../graph_storage.blood) constants and encoding. The integrated
   resolver is `syntax-v2`. Reject inconsistent data as `INDEX_UNAVAILABLE`.
   Only `graph_meta.token` pins graph reads. The existing callers token and
   MCP tool keep their current semantics. A graph token identifies a
   publication, not a query or a historical retrieval service.
3. Default to strict. Repeat Discovery including membership, or verify
   exactly the listed paths for explicit Search and Symbol. Compare safe
   source bytes by digest. Fail incomplete or changed observations with
   `STALE_INDEX` before comparing a supplied token. A mismatch on a valid
   observation yields `STALE_CONTEXT`. Snapshot-only skips disk validation,
   labels results unchecked and never releases source excerpts.
4. Read and validate facts within that transaction. Use half-open UTF-8 byte
   ranges against the verified buffer. Recheck strict inputs before release,
   including misses and ambiguity. Discard results on drift. A later disk
   edit is outside this observation. Do not mix generations on retry.
5. Keep IDs opaque and pair them with checkout and graph token. A duplicate's
   offset can be reused after editing. Count all exact candidates before
   limiting choices. Never infer absence in source from an empty syntax index.

## Ordering and bounds

Apply a total order before pagination. Search uses exact before prefix,
then name, path, numeric identifier start and ID. Compare strings by unsigned
UTF-8 bytes. Pin positive offsets and continue after the last emitted row.
For future adjacency reads use path, numeric start, numeric end, role,
relation and stable site and endpoint IDs within each priority group.
An alternative ranking requires its own globally ordered access path.
Sorting a limited page cannot establish a global prefix.

Select once for all renderers. Cap compact result JSON at 60,000 bytes
excluding LF, including metadata. Count escaped output. Bound choices by
both bytes and count. Never split rows or silently drop required evidence.
A future MCP adapter must also check its entire 256 KiB frame including
request ID and escaped copies. Fail explicitly if framing cannot fit.
Distinguish exhausted input, a witnessed next row and unknown remainder
after interruption. Only report exact omitted counts when established.

## Deferred prerequisites

Context and Impact initially use Discovery only. Require compatible scopes
and policies before comparing images. A signature needs verified bounds,
including arrow parameters. A body offset alone is insufficient. Keep Go
test candidates separate from proven reachability. Start with one verified
image for pre-edit impact. Historical Git acquisition is a separate decision.
No source excerpts over MCP or new transport tools are authorized here.

Test reversed insertion, offsets 9 and 109, identical names across files,
a concurrent publication, old tokens with stale disk, same-size edits,
corrupt metadata, busy retries and exact byte limits plus one. Future
adjacency tests must distinguish a capped prefix from completed traversal.

## Shared research prerequisites for Context and Impact

For ambiguity require the first choice. If it or required metadata cannot
fit, return RESULT_TOO_LARGE. One fitting choice among many still means
AMBIGUOUS_TARGET. Use Search IDs unchanged with separate snapshot fields.

Reserve 6–10 person-days once across both designs for verified components,
visibility, lexical boundaries, rebuild, ordered tagged adjacency and lookup
cursors, gap summaries and publisher-verified size counters.
[Graph extensions](GRAPH_EXTENSIONS.md) implement them. Both enforce
Discovery limits and per image 100,000 declarations, 250,000 site decisions,
500,000 total probe, alternative and binding steps, 1 MiB per encoded fact
and 64 MiB total facts before decoding. Count duplicates. Fail overflow
with PREPARATION_LIMIT. These are proposals pending memory validation.

Charge raw duplicates against preparation limits only. At publication
fold identical provider records by directional endpoint and complete site
tuple, or lookup stream key and complete tuple. Reject conflicting evidence.
Each published stream must enforce unique keys. A repeated key within a
stream or invalid uniqueness constraint means `INDEX_UNAVAILABLE`. Different
lookup streams may point at one decision. Resume strictly after the last
key in each stream. Physical batch size never changes logical charges.
Both consumers reject preparation overflow before traversal with
`PREPARATION_LIMIT` (proposed CLI exit 1, MCP tool error, no partial data).
Test exact caps and one above each cap, including duplicate raw facts.
