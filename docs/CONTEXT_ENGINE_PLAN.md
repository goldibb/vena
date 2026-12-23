# Task-based context selection

Research only, based on `71edbad`. Implementation and any new transport
surface need owner approval.

## First failing case and input contract

Ask for the callers of the unique Go function F with a context budget of
4000. Use this original `p.go` with LF endings and a final newline.

```go
package p
func F() { H() }
func G() { F(); F() }
func H() {}
```

A selector that takes one snippet per incoming edge repeats G. One that
keeps only the first line hit loses the second call. Require F's signature,
one G excerpt with two distinct reasons at [38,39) and [43,44), then H's
signature. Reversing edge enumeration must give identical bytes. Repeating
a provider record must change neither cost nor output. This is a red case
for a future selector. There is no context command to run today.

The proposed Blood selector takes a validated request (one exact target,
task, budget, optional snapshot and verification mode), a pinned graph
reader and a matching observation of eligible source buffers for excerpts.
It returns a bounded evidence envelope or one error. It has no filesystem,
network, parser or command execution capability. It never writes an index.

## Current boundary

[CLI dispatch and scan facts](../main.blood) support indexing, callers and
stdio MCP. [Storage](../storage.blood) resolves v3 candidates at query time.
The stored path, line and owner cannot identify two same-line byte ranges
or recover a declaration extent. Cached CLI callers skip disk verification.
[The server](../mcp.blood) advertises only `vena_callers`, verifies the
manifest before comparing the content token and returns syntax candidates.
Its [limits](../limits.blood) are 100 hits and 60,000 data bytes.
[Discovery](DISCOVERY.md) also checks additions on strict reads. Explicit
lists cannot see unlisted additions.

Scoped indexing also publishes [graph v1](../graph_storage.blood) with
resolver `syntax-v2`. It stores declarations, sites, decisions and bound
edges. Its incoming and outgoing indexes end in relation and textual site
ID. Neither those indexes nor the path/start site index provides bounded
numeric adjacency by endpoint. [Declarations](../graph.blood) carry name,
extent and body ranges. The [web extractor](../native/web.c) treats the
whole variable initializer as body. Cutting there loses arrow parameters.

Keep the existing tool, token, limits and [diagnostics](DIAGNOSTICS.md)
unchanged. Everything below is proposed under the [graph read contract](GRAPH_READ_CONTRACT.md).
The [CLI](CLI.md) and [MCP extensions](MCP.md) remain drafts.

## Graph and source boundary

1. Validate arguments and external cache scope. Support scoped Discovery
   only for both initial consumers. Reject manual and explicit-list images.
   Pin one read-only transaction on the canonical checkout. Require unique,
   compatible snapshot and graph metadata, root, mode, instance, generation,
   manifest, resolver, per-file extractors and recomputed publication token.
   Pin only `graph_meta.token`. Reject inconsistent or incompatible images
   as `INDEX_UNAVAILABLE`. Never repair or fall back to caller facts.
   On busy discard everything and restart with a fresh handle, four total
   attempts before `INDEX_BUSY`.
2. Strict by default, repeat safe Discovery including policy, untracked
   membership and file digests. Incomplete verification or drift returns
   `STALE_INDEX` before a supplied token mismatch (`STALE_CONTEXT`), then
   perform lookup. Pairing images belongs to Impact and requires compatible
   scope and policy. A token cannot retrieve a historical image.
3. Use [Symbol](SEARCH_SYMBOL_PLAN.md) ID and exact name rules for callable
   declarations. Bind opaque IDs to checkout and token. Count all matches.
   Zero gives `TARGET_NOT_FOUND` within this index, one selects the target.
   For multiple matches return `AMBIGUOUS_TARGET` with the longest fitting
   prefix of up to 20 choices (name, path, numeric name start, ID order),
   exact total and omitted count. Compare strings as unsigned UTF-8 bytes. Charge the complete error data including
   counts. Never skip a large first choice or resolve ambiguity by clipping.
   If one required choice or mandatory metadata cannot fit, use the bounded
   size error below.
4. Use only immutable bytes from that successful verification. Validate
   file membership, digest, integer bounds, UTF-8 boundaries and nesting
   before slicing any half-open range. Check sites against their owners
   and decisions against edges and digests. Preserve spelling and CRLF.
   Corrupt facts fail the whole request as `INDEX_UNAVAILABLE`.
5. Stage owned output, then repeat strict Discovery against the pinned
   observation immediately before release, including misses, ambiguity
   and token errors. Discard on drift with `STALE_INDEX`. A later write
   falls outside this observation. Publication alone cannot change it.
   Keep the first buffers through encoding, never borrow beyond their
   lifetime. Release on every success, failure and retry. Stream the final
   digest pass one file at a time. Measure per-process RSS with up to
   64 MiB retained input plus graph, encoder and allocator overhead. If
   retention proves too costly, require safe reopen and matching digest
   on every reread before slicing, plus the same final verification.
6. Explicit snapshot-only still checks identity, token and lookup. Skip
   disk verification, source access, span rendering and adjacency entirely.
   Return unchecked target metadata and stored coverage only, with the
   accounting below. Never infer zero gaps from skipped work.

### Declaration contract

Require a versioned extractor and publication migration with full rebuild.
Publish a grammar-derived signature range or an explicit unsupported
status for each declaration. Start at the declaration node (declarator
for a variable), end after the last header token before the body, including
`=>` for arrows. Preserve interior trivia. Use the complete declaration
node for a bodyless prototype. Require
`extent <= signatureStart <= nameStart < nameEnd <= signatureEnd <= end <= fileBytes`.
Check against the actual executable body boundary, distinct from the
initializer. Missing schema, split characters, reversed or inconsistent
published ranges are errors. Unsupported forms yield no signature.
Never scan for braces or reconstruct text from a descriptor.

Require explicit language visibility or unknown. [Go extraction](../main.blood)
uses `go` and the publisher tests for `export`. Neither establishes Go
export status. Use Go's Unicode uppercase rule and explicit web export
facts. Context consumes exact bytes. For future paired analysis require
versioned component digests or exact buffers for byte changes and supported
descriptors for parameter claims. No such inference belongs in selection.

Only pass eligible source to an authorized local consumer. Treat every
string as untrusted data, including comments and paths. Escape terminal
controls, keep text in JSON values and never act on instructions in it.
Ignore filters cannot detect embedded secrets. Keep excerpt delivery off
by default for MCP until the launch policy explicitly allows it. Use only
public or synthetic input with remote agents. No text cache, prompt logs
or paths, IDs, tokens, snippets or raw errors in traces.

## Selection policy v1

Prefer a closed task enum over free-text inference. It gives the same
request the same priority order without a model, training data or new
dependencies. A fixed neighborhood is simpler but wastes space on the
target body when the question concerns callers. Defer weighted scores,
embeddings, history, tests inferred from filenames and multi-hop impact.
Follow the default order in [architecture](ARCHITECTURE.md).

| Task | First | Second | Third |
|---|---|---|---|
| `understand` (default) | Full declaration with body, then signature | Incoming caller | Outgoing callee |
| `callers` | Target signature | Incoming caller | Outgoing callee |
| `dependencies` | Target signature | Outgoing callee | Incoming caller |

- The target is mandatory for nonempty evidence. For an incoming site try
  its enclosing callable's complete declaration, then the complete physical
  line containing the site, including its terminator if present. Require the
  line content to lie within the owner's byte extent with only whitespace outside it. Require verified lexical boundaries at both ends, including for module lines. Skip the form if proof is missing, a multiline token crosses either boundary or a sibling declaration shares the line. For module scope use only the
  line. Mark callback attribution as supplied by the graph. For an outgoing
  site use the callee signature and cite the source site in the reason.
  Never cut a token or invent an ellipsis. A missing optional form permits
  fallback. A missing required anchor suppresses all neighbors.
- Admit only bound direct calls with matching site and decision. Keep
  imports, JSX and type uses outside the call set. Report unsupported
  roles separately from call gaps. Count ambiguous, missing, excluded and
  unsupported outcomes once per site and relation for target-owned uses
  or incoming decisions explicitly listing this target as an alternative.
  Deduplicate the union. Unrelated spelling matches contribute nothing.
  Require bounded indexed summaries or mark unavailable counts unknown
  with partial coverage. Propagate extraction gaps even for a leaf.
  Preserve [provenance](decisions/0003-evidence.md).

### Global order and termination

Propose changing v1 ranking to the shared site order, subject to owner
approval. Within task tier compare site path, numeric start, numeric end,
site role, relation, site ID, source ID and target ID in that order.
Compare strings by unsigned UTF-8 bytes. The target stands alone first.
Direction follows from tier. Freeze order before choosing forms, including
module lines. A self-call contributes once per direction. Never recurse.

Require publication-time unique directional entries keyed by endpoint
then the full tuple, or an equivalent proven bounded seek. Fold identical
provider duplicates and select the canonical decision before paging.
Conflicts fail as unavailable. Seek strictly after the last tuple within
the pinned image. Fetch at most 100 unique reasons per direction plus
one existence probe, joining evidence only for inspected reasons.
Never sort a limited page. Without bounded ordered access fail closed
with `INDEX_UNAVAILABLE`. Retaining excerpt ranking would require a
different global index including module line keys.

Drain tiers in order. A deterministic reader work stop between complete
rows preserves only the proven prefix. Stop both tiers on interruption
or a positive cap probe in the first direction, so a lower tier cannot
overtake unseen higher ranks. Continue after ordinary packing omissions.
Apply the shared preparation limits in GRAPH_READ_CONTRACT.md.
Allow 204 logical steps across both directions. Charge one before each
deduplicated cursor advance (including EOF or lookahead) and one per
direction for its indexed gap summary immediately before that direction's
first advance. Never precharge the next direction or charge a skipped
direction. After observed_more in the first direction, leave the second
gap count unknown with no summary read. No raw scans.
Two full directions cost at most 2 × (1 + 100 + 1). Use injected lower
caps for interruption tests (1 before the first row, 101 after row 100).
Prefetch and cache hits never change charges.
Only a logical probe establishes a witness, never incidental prefetch.
A failed or corrupt read is an error, never a work stop.

| Direction state | Proof | more | Remaining scan count |
|---|---|---|---|
| complete | EOF observed, including a negative probe at 100 | false | 0 |
| observed_more | A distinct next row witnessed outside the prefix | true | unknown |
| unknown | Interrupted without EOF or a witness, even after row 100 | unknown | unknown |
| unevaluated | Skipped by mode, missing anchor or earlier tier stop | unknown | unknown |

A probe consumes work but contributes no inspected reason. Report the
stop cause separately (cap, work, policy or blocked tier). Never encode
unknown as zero. In the opening case `dependencies` gives F, H, G.

## Packing and accounting

Keep three separate records. An excerpt owns path, start, end, text and
ordered `why`. A selection reason identifies the target or a unique
(direction, relation, source, target, site ID) in this publication.
An omission cause accounts for an inspected reason that failed to fit.
Distinct sites survive even if their text matches.

Use the target field order below. For an edge encode those same fields
then `rule,siteId,sitePath,siteStart,siteEnd,siteRole,relation,callback,binding`
in that order. Here `id` identifies the excerpt owner (module ID for a
module line). For incoming, source is id and target is the resolved envelope ID. For outgoing reverse the pair. Do not serialize separate `source` or `target` fields. The field `role` is incoming or outgoing, `rule` is the decision reason,
`callback` is boolean and `binding` is the import site ID or null. Use
`syntax-v2` for current decision provenance and the actual version after
migration. The envelope supplies publication and syntax class. All
variable excerpt evidence, including IDs, counts against the array.

Process reasons in rank order, even with 100 excerpts already accepted.
For each distinct supported form stage a trial without mutating the winner.

1. Union all transitively intersecting ranges in the same file and digest.
   Adjacent ranges stay separate. Never merge by equal text. Slice the
   union once, retain all reasons by rank and place it at the earliest
   contributing rank.
2. Check the resulting count (at most 100), then encoded evidence bytes.
   Containment adds a reason and a bridge may free slots. Commit only a
   fitting trial. Otherwise discard every change to ranges, order, reasons,
   cached sizes and fallback counters. Try the next form against the
   original winner, then classify once and continue. A failed target
   stops selection before adjacency.
3. Never evict or revisit earlier omissions. This greedy policy may leave
   space unused. Rank governs inspection, not a promise that every earlier
   reason fit.

Use the [CLI budget](CLI.md) of 1–16,000 integer units, default 4000.
One unit is one UTF-8 byte in the compact serialized `results` array.
Fix field order as in the example, use decimal integers, no whitespace,
literal non-ASCII, escape quote and backslash, use JSON short escapes for
standard controls and lowercase four-digit Unicode escapes for the rest
of U+0000–001F. Do not escape slash or normalize text. Version this codec
and keep terminal rendering separate. Escape C0, DEL, C1 and bidi controls
visibly in human output including paths. Never write raw terminal sequences
or charge display substitutions against JSON. Machine JSON preserves
literal non-ASCII per this codec.

Charge both brackets, each object and every separator. Recompute affected
entries and separator deltas with checked arithmetic. Cache unchanged
escaped text and reason lengths so repeated sites do not rescan a shared
body. Stop counting at budget + 1 and reject a union longer in raw bytes
than the budget before copying. Independently measure the final serialized
array and require equality with the incremental charge before delivery.

For example, substituting a one-byte fixture ID for the graph handle, this
is the complete 129-byte signature array for the opening target.

```json
[{"path":"p.go","start":10,"end":18,"text":"func F()","why":[{"id":"F","role":"target","form":"signature","provider":"syntax"}]}]
```

At 129 it fits exactly. At 128 return no neighbors and charge 2 for `[]`.
At budget 2 the empty array fits. At 1, omit the evidence field entirely,
charge 0 and signal `framing` in fixed metadata. Never claim that `[]`
costs one byte. Replacing F in the ID with a literal emoji adds three
bytes. A source CRLF costs four bytes inside a JSON string.
For a second synthetic vector encode the [symbol key](../graph.blood)
fields `symbol-v1`, `go`, `.`, `p`, `p.go`, empty, `function`, `F`, empty
as big-endian u32 length plus bytes per field. Prefix the lowercase hex
with `id:` (127 bytes total). With provider `syntax-v2` the same array
costs 258 bytes. Never substitute short IDs in delivered evidence.

**Estimation error.** Byte accounting is exact for that array. As a proxy
for model tokens it has no promised error bound. Report `unit=utf8_bytes`,
`budget`, `used`, `remaining=budget-used`, codec version and
`tokenError=unknown`. Do not infer token headroom from remaining bytes.
For a future approved local tokenizer, fix model, tokenizer version and
exact input bytes, measure T tokens and record signed error `used - T`,
absolute error and relative error `abs(used - T) / T` for T > 0. Negative
means underestimation. A stub reporting 140 for the example gives −11,
11 and 7.86%. This tests arithmetic only. A hard model limit requires
counting the final prompt with its actual tokenizer, wrappers and reserved
reply space at the consumer. No tokenizer or calibration is proposed here.

## Omissions and transport

Return schema and policy versions, task, resolved ID, snapshot, freshness,
scope, coverage, gap counts, accounting, direction states, omission summary,
`framing` (boolean), `truncated` and the conditional `results` field.
For a resolved target inspect it once even when delivery is disabled.
Count each inspected reason exactly once, independent of excerpt count.
Report accepted fallbacks by form. Keep duplicate folds, gaps, Discovery
skips, probes and unvisited rows out of these counts.

| First applicable omission | Condition |
|---|---|
| unchecked | Snapshot-only target |
| framing | Strict target cannot pay for brackets |
| no_span | No supported complete form |
| result_limit | Every supported trial exceeds 100 after union |
| budget | At least one count-eligible trial, none fits in bytes |

Set `framing` exactly at budget 1. Set `truncated` for framing, byte or
count omissions, observed more or interrupted traversal. Policy exclusions
alone do not imply truncation. For any omitted target mark both directions
unevaluated with cause unchecked or anchor_missing. Do not invent neighbor
omissions. Unknown gap coverage is separate from truncation.

| Mode and budget for the short fixture | results | used | Single target omission | framing | truncated |
|---|---|---|---|---|---|
| strict 1 | absent | 0 | framing | true | true |
| strict 2 | [] | 2 | budget | false | true |
| unchecked 1 | absent | 0 | unchecked | true | true |
| unchecked 2 through 16000 | [] | 2 | unchecked | false | false |

Select once for all renderers. Independently of the evidence budget,
limit compact data including all metadata and errors to 60,000 UTF-8
bytes excluding LF. Apply the choice prefix rule above. Never repack
excerpts per transport. On overflow fail with a fixed code-only
`RESULT_TOO_LARGE` payload without echoed inputs. Before writing, also
check the entire MCP frame against 262,144 bytes including escaped text
copy, structured data, request ID, wrappers and LF. On overflow send
only the bounded error with the same ID. Bound input to 64 KiB and
preflight error framing too. Reject unframeable requests before lookup
with a bounded protocol error and null ID if no usable ID can be admitted.
No partial JSON on sizing failures.

After approval, share one serializer between `vena context ID --task callers
--budget 4000 --json` and an opt-in `vena_context`. Adding `task` extends
both draft contracts. Accept only target, task, budget, snapshot and strict
in MCP. Reject unknown keys, empty selectors, malformed handles, invalid
enums, booleans as integers and out-of-range budgets before reading.
Map CLI `--snapshot-only` to strict false. Reject conflicting modes. Use
[CLI exit codes](CLI.md) and [MCP errors](MCP.md), including invalid params
for bad arguments and tool errors for domain failures. Compare CLI JSON,
structuredContent and decoded text as the same object. No raw path input,
index refresh, arbitrary range reads or new behavior on `vena_callers`.

## Acceptance and delivery

Start each slice with independent labels and a failing case. These are
planned checks, not observed passes.

G and H inject ranges directly to isolate packing from parser and cursor
constraints. The following maps the [frozen review](CONTEXT_IMPACT_REVIEW.md) to
acceptance cases. Letters identify independent synthetic oracles.

| Finding and case | Stimulus and required outcome |
|---|---|
| A · opening and provenance | At 4000, understand returns full F then G then H. Callers returns F signature then G then H, dependencies F signature then H then G. G has both sites in numeric order. H is justified by [21,22). Reverse insertion, duplicate provider facts and reopen without changing bytes. Add H → F and F → F. Expect one hop, two directional reasons for the self-site and no repeated source. |
| B · shared 1, global cursor | Insert 102 outgoing synthetic sites in reverse, one path, starts 9, 10, …, 110, with earliest callee declaration at the 102nd site (start 110). Expect inspected starts 9 through 108, witness 109, no site 110 or lower tier. Repeat incoming with module lines, ties and fallback. Require identical prefixes at different batch sizes. Missing bounded access returns INDEX_UNAVAILABLE (CLI exit 4) without a raw scan. |
| C · Astra tail | Test each direction first. At 100 rows plus EOF expect complete. At 101 expect observed_more and 100 inspected. Stop just after row 100 of exactly 100 without probing and require unknown. Stop before row one and require zero inspected neighbors with unknown remainder. Both work stops truncate. A completed empty direction permits the next tier. |
| D · shared 2, checked signatures | With LF, `func Ż(\n x int,\n) int { return x }` has signature [0,22) and exported name. Lowercase ż is local. `function f(x: number): void;` gives [0,28) without body. `export const f = (x: number) => x + 1;` gives [13,31), including parameters and arrow. Use standalone declaration buffers. Reject a split Ż, a range ending inside the name, a missing schema and a signature consuming the expression. Explicit unsupported signature gives no_span when required. |
| E · shared 3, freshness | Same-size edit with restored mtime, new eligible file, ignore removal, symlink swap or unreadable subtree with an old token gives STALE_INDEX. After refresh the old token gives STALE_CONTEXT. Persist a write after hashing through release, including a miss and ambiguity. Require STALE_INDEX and zero released evidence. Corrupt metadata or wrong root gives INDEX_UNAVAILABLE. |
| F · Neon lifetime | Publish concurrently with unchanged disk. Return only pinned facts. Force busy retries, require no retained output across attempts and INDEX_BUSY after four. Check releases on all exits, two roots and the M6 RSS gate. No ignored bytes or sensitive traces. |
| G · Astra and Neon union | At the isolated packer boundary prefill 100 disjoint excerpts with ample test-only bytes. Independently add a contained reason (100), a bridge (99), or a disjoint reason (reject, still 100). Count reasons separately. Then use an injected cap of two with production encoding to exercise the same branches within 16,000. No public limit changes. |
| H · rollback | At the packer boundary in an ASCII buffer accept [0,5) and [8,12), then bridge with [4,9) to [0,12). Give the bridge one form and a long binding ID so its independently encoded merged cost B exceeds the prior charge. At B accept all three reasons. At B−1 require byte-identical prior array, unchanged cached charge, one budget omission and no fallback increment. Repeat with a smaller fitting fallback and require one fallback, no omission and no trace of the failed union. Adjacent ranges and identical text across files remain separate. |
| I · Neon framing and unchecked | Assert every cell of the boundary matrix, unknown neighbor counts, zero adjacency calls and zero unchecked source reads. At strict 128, 129 and 130 with the isolated short target require charges 2, 129 and 129. Repeat at 257 and 258 with the long vector for 2 and 258. Reject 0, 16001, fractions and booleans. |
| J · codec and quality | Quote and backslash each cost two bytes, ESC six, CRLF four, literal emoji four. Check JSON round trip and inert terminal display including C1 and bidi. Stub T of 0, 118 and 140 gives undefined relative error, 9.32% and 7.86%. Force body fallback and skip an oversized caller before a fitting caller. Many reasons sharing one range must preserve exact size without rescanning unchanged text. |
| K · shared 4, selection and errors | 21 small matches yield 20 choices and one omitted. Force only one to fit and require ambiguity with 20 omitted. Test oversized first choice and mandatory metadata. At 60,000 data bytes accept, at 60,001 shorten optional choices or fail for mandatory data. Independently test framed sizes 262,144 and 262,145 with escaped copies and string IDs. Use injected framing overhead if needed. Expect success then bounded error, never a smaller MCP selection. |
| L · gaps and parity | Shadowed Go calls add no neighbors. TS named alias binds once, extensionless sibling causes ambiguity on refresh. JSX, imports and type uses yield no direct call. Unrelated same-name gaps in another module leave target counts unchanged. Distinguish an indexed leaf from a miss. For every success require included plus omitted equals inspected, and identical CLI and decoded MCP data when authorized. Preserve single-tool regressions. |
| M · lexical boundaries | Place a call before a multiline comment opening or across a TS template or Go raw string boundary. If the full owner cannot fit, omit the unsafe line. Repeat with a sibling declaration on the same line and a safe isolated line as positive control. |
| N · preparation | At the shared limits allow traversal. At 64 MiB plus one encoded fact byte require PREPARATION_LIMIT, CLI exit 1 or MCP tool error, zero cursor advances and no excerpts. |

Apply [testing gates](TESTING.md) M1–M3 to graph prerequisites, M4–M5 to
the selector and transports and M6 separately after approval. Compare
incremental refresh with a clean rebuild, normalizing only instance-specific
handles and tokens. Test token expiry separately. Supply the same frozen
revision and evidence independently to Astra and Neon for correctness and
code quality. Close and recheck every finding under the [acceptance gate](../AGENTS.md#acceptance-gate) before integration.

## Estimates and unresolved decisions

| Stage after approval | Owner and dependency | Person-days |
|---|---|---|
| 1 · contract | Graph adapter owner labels A–F and M, then freezes cursor, spans and lifetime with synthetic records | 2–3 |
| 2 · prototype | Blood selector owner implements in-memory selection, G–J, M and omission invariants against stage 1 | 3–5 |
| 3 · graph prerequisites | Publisher owner adds the shared GRAPH_READ_CONTRACT.md prerequisites after stage 1 | 6–10 |
| 4 · strict local preview | Workspace and CLI owner connects stages 2 and 3 to the shared reader and exercises E–F and K–N | 3–5 |
| 5 · opt-in transport | MCP owner adds separately authorized schema, launch controls and K–L and N parity after stage 4 | 2–3 |
| 6 · hardening | Test owner exercises N, resource limits, isolation, replay and review fixes | 2–4 |

Allow 5–8 person-days for the synthetic prototype, 12–20 through
hardening with ready graph primitives or 18–30 including stage 3 once.
These are effort estimates assuming the shared Search reader exists.
Exclude that reader's implementation, Impact-specific change descriptors,
external review turnaround, dependencies, production rollout and tokenizer
work. Reprice after proving bounded seeks and measuring RSS.

Owner decisions remain on site ranking, the budget-one schema exception,
task names and source authorization. The current publisher cannot satisfy
the proposed reader yet. Ordered access, extraction fidelity, codec parity,
work limits and memory use need runtime evidence. This revision proposes
resolutions only. It carries no new review verdict or implementation approval.
