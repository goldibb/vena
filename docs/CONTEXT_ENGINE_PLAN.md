# Task-based context selection

Research only, based on `8e5d78d`. Implementation and any new transport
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

Everything below is proposed. Keep the existing tool, token, limits and
[diagnostic counters](DIAGNOSTICS.md) unchanged. The [CLI](CLI.md) and
[MCP extensions](MCP.md) describe design targets. Neither v3 nor the
[symbol graph plan](SYMBOL_GRAPH_PLAN.md) supplies a shipped excerpt API.

## Graph and source boundary

1. The workspace adapter verifies checkout identity, policy, graph format
   and input mode. Start with scoped Discovery. Defer manual databases and
   explicit lists until equivalent containment and clear scope labels exist.
   Pin one transaction and its graph token (instance, generation, manifest
   and fingerprints bound to the checkout). On contention discard all work
   and retry the whole read within the storage limit, then return `INDEX_BUSY`.
2. Strict by default, repeat safe Discovery once, including ignore rules,
   untracked membership and hashes. Compare the complete eligible map.
   Drift or incomplete verification gives `STALE_INDEX` before testing a
   supplied token. A mismatch then gives `STALE_CONTEXT` before lookup.
   Reject unavailable or incompatible graphs with `INDEX_UNAVAILABLE`.
   No fallback to another checkout, v3 lines or the last good excerpts.
3. Resolve an ID or unique exact name. Return `TARGET_NOT_FOUND` or
   `AMBIGUOUS_TARGET` with bounded sorted choices where applicable.
   Read the declaration, bound incoming direct calls, bound outgoing direct
   calls, supporting sites and coverage from that same image. Require a
   checked signature span in addition to the graph's name and full spans.
   A signature descriptor alone cannot reproduce exact source. No name
   search for neighbors, guessed brace matching or import path reads.
4. Slice only the immutable buffer used for the successful digest check.
   Verify path membership, digest, half-open UTF-8 boundaries, containment
   and nonempty spans. Preserve CRLF and original spelling. Invalid graph
   offsets fail the request as unavailable. Release buffers after rendering.
   An edit after hashing cannot change returned bytes. `checked` describes
   that scan only. A later strict request detects persistent drift.
5. For explicit snapshot-only mode check identity and token, skip disk,
   return `unchecked` with target metadata, coverage and omission counts
   only. Never read live text against unchecked facts. The graph stores no
   bodies. An old token cannot request a historical generation.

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
| `understand` (default) | Target declaration with body, else signature | Incoming caller | Outgoing callee |
| `callers` | Target signature | Incoming caller | Outgoing callee |
| `dependencies` | Target signature | Outgoing callee | Incoming caller |

- The target is mandatory for nonempty evidence. For an incoming site try
  its enclosing callable's complete declaration, then the complete physical
  line containing the site, including its terminator if present. Require the
  line to lie within the owner's line range. For module scope use only the
  line. Mark callback attribution as supplied by the graph. For an outgoing
  site use the callee signature and cite the source site in the reason.
  Never cut a token or invent an ellipsis. A missing optional form permits
  fallback. A missing required anchor suppresses all neighbors.
- Admit only bound syntax decisions in v1. Keep JSX, imports and type uses
  outside the direct-call set. Report relevant ambiguous, missing, excluded
  and unsupported decisions separately by outcome, once per site and role.
  A gap can explain uncertainty but cannot introduce a neighbor. Propagate
  extraction coverage even for zero edges. Preserve [evidence provenance](decisions/0003-evidence.md).
- Order by task tier, distance (0 or 1), then evidence class (syntax only),
  excerpt file path in case-preserving relative UTF-8 bytes, preferred
  start, end, symbol key, site path, site start, end and relation. Compare
  offsets numerically and keys by canonical encoded bytes. Freeze rank
  before fallback. Include the site role and endpoints in the final tie
  break. Never use row IDs, wall time or locale. In the opening case
  `dependencies` gives F, H, G. A self-call has one site with two directional
  roles. No recursive expansion.
- Require graph cursors ordered by that key over unique reasons, with
  evidence joined after site selection. Do not rank a default 20-hit page.
  Propose at most 100 reasons per direction plus one lookahead each,
  fetched in bounded batches. Stop earlier on graph work exhaustion and
  flag the unknown tail. If ordered access cannot be bounded, fail with
  `RESULT_TOO_LARGE` until the graph supplies it. Do not materialize the
  graph or silently select an arbitrary prefix.

## Packing and accounting

A reason is the target or a unique (direction, relation, endpoints, site)
within the pinned snapshot. Fold duplicate provider rows before selection.
Use the graph's canonical provider and rule for each decision. Keep distinct
sites even if text matches. Each result contains path, start, end, exact
text and ranked reasons. Each reason records symbol ID, role, form and
provider. Edge reasons also carry rule, endpoints, original site path and
span, relation and any attribution flag. The envelope supplies the snapshot
and syntax class. All variable evidence belongs inside the charged array.

Process reasons in rank order. Tentatively union each proposed range with
all intersecting accepted ranges in the same file and digest, including
transitive overlaps. Adjacent ranges stay separate. Slice the union once,
retain all reasons in rank order and place it at the earliest contributing
rank. Never merge by text equality across files. A contained site still
costs its new reason. If the trial fails, restore the previous array exactly,
try the next distinct form, then skip and continue. Never evict accepted
evidence. This greedy rule can leave unused bytes and does not maximize
the number of snippets. A later bridge may reduce cost without reopening
earlier omissions. Cap the final array at 100 excerpts.

Use the [CLI budget](CLI.md) of 1–16,000 integer units, default 4000.
One unit is one UTF-8 byte in the compact serialized `results` array.
Fix field order as in the example, use decimal integers, no whitespace,
literal non-ASCII, escape quote and backslash, use JSON short escapes for
standard controls and lowercase four-digit Unicode escapes for the rest
of U+0000–001F. Do not escape slash or normalize text. Version this codec
and freeze edge field order in the transport fixture before implementation.

For a nonempty array charge two brackets, every encoded object and one
comma per join. Recalculate the complete trial, including changed metadata,
after merging. Use checked arithmetic and a counting encoder that stops
at budget + 1. Reject a raw span longer than the entire budget before
copying it. Reuse unchanged encoded entries. Serialize the winner with
the same codec and assert its measured size before delivery.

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

Fixed metadata and transport are outside the evidence budget. Bound them
independently. Propose 60,000 bytes for the shared data object and 256 KiB
for the whole encoded response, including MCP's second escaped text copy,
request ID and framing. Check both before writing anything. Refuse overflow
with a bounded `RESULT_TOO_LARGE` error, never stream partial JSON.

## Omissions and transport

Return schema and policy versions, task, resolved target ID, snapshot,
freshness, manifest scope, coverage, gap counts, accounting, results and
a fixed omission summary. Classify each inspected unique reason exactly
once as included or omitted. Count reasons separately from merged excerpts.
Use the first applicable failure in this order.

| Reason | Meaning |
|---|---|
| `unchecked` | Source delivery disabled by snapshot-only mode |
| `framing` | Strict request cannot pay for array brackets |
| `anchor_missing` | A neighbor cannot be returned without the target |
| `no_span` | No supported complete form available |
| `result_limit` | Every available form exceeds the excerpt count cap |
| `budget` | No count-eligible form fits with its provenance |

At budget 1 always suppress the field, including unchecked mode. Otherwise
unchecked results charge 2. In unchecked mode inspect only the target,
mark adjacency as unevaluated and leave neighbor counts unknown. Report fallback counts by selected form.
Set `truncated` for framing, budget, result limit or an unvisited tail.
Expose `scan_limit` per direction with `more=true` and unknown remaining
count on lookahead or incomplete traversal. Never count the tail as zero.
Keep graph gaps, Discovery skips and duplicate folds outside omission
totals. A failed verification returns only an error, never a partial envelope.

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

| Case | Required observations |
|---|---|
| A · opening fixture | Assert exact order for all tasks, both G reasons, no repeated text, identical output after reversed enumeration, duplicate evidence and reopen. Add H → F and F → F. Traversal stays one hop. |
| B · packing | Trial spans [0,5), [8,12), [4,9) in one ASCII buffer merge to [0,12). Force the bridge over budget by one byte and require byte-identical rollback. Adjacent spans and equal text in a second file stay separate. |
| C · accounting | Independently encode the example at 1, 2, 128, 129 and 130. Reject 0, 16001 and fractions. Exercise quotes, backslashes, emoji, CRLF, a huge body with a fitting signature, a huge caller followed by a fitting caller, and stub token counts 0, 118 and 140. |
| D · graph | Duplicate names require an ID. A shadowed Go call adds no neighbor. TS named alias binds once, an extensionless sibling causes ambiguity after refresh, JSX adds no direct call. Require explicit gaps and distinguish a known leaf from a missing target. |
| E · observation | Same-size edit with restored mtime, new eligible file, ignore change removing a file, symlink swap and unreadable subtree fail strict verification before old-token checks. After refresh reject the old token. Inject a split emoji span and reject the entire response. |
| F · isolation | Pause after hashing, edit disk and publish another generation. Return only pinned bytes or fail. Repeat across two roots and busy retries. Unchecked mode performs zero source reads. No ignored bytes, control injection or source in errors and traces. |
| G · bounds | Test 100 and 101 sites per direction, unknown tails, many sites in one excerpt, exact wire limits and one-byte overflow. Verify omitted + included equals inspected, even on target failure. Compare both transports and retain the single-tool probe tests. |

Apply [testing gates](TESTING.md) M1–M3 to graph prerequisites, M4–M5 to
the selector and transports and M6 separately after approval. Compare
incremental refresh with a clean rebuild, normalizing only instance-specific
handles and tokens. Test token expiry separately. Supply the same frozen
revision and evidence independently to Astra and Neon for correctness and
code quality before integration.

| Stage after approval | Owner and dependency | Estimate in person-days |
|---|---|---|
| 1 · contract | Graph adapter owner freezes A, D, ordered cursors, signature spans and verified buffer lifetime against synthetic records | 1–2 |
| 2 · prototype | Blood selector owner implements A–C and G in memory against that contract | 2–3 |
| 3 · strict local preview | Workspace and CLI owner connects real scoped graph reads, E–F and JSON parity fixtures | 2–4 |
| 4 · opt-in transport | MCP owner adds approved schema, launch controls, wire limits and G regression tests | 2–3 |
| 5 · hardening | Test owner exercises resource limits, isolation, replay and review fixes | 2–4 |

Allow 3–5 person-days for the synthetic prototype and 9–16 total for a
reviewable integrated preview with ready graph primitives. These planning
ranges exclude graph implementation, external review turnaround, new
dependencies, production rollout and model-specific token guarantees.
Re-estimate if ordered adjacency or safe buffer retention requires storage
changes. Decide task naming, the budget-one field exception and excerpt
authorization before freezing a public schema.
