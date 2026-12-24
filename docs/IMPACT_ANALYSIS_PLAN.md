# Impact analysis plan

Research only, based on `71edbada`. Start with pre-edit analysis of one
verified Discovery image. Identify consumers worth inspecting for a
hypothetical body edit. Show references, public exposure and test coverage
separately. No prediction of breakage, new command, MCP tool, dependency,
schema change or implementation approval follows from this plan.

## Pre-edit input and first failing case

Take one pinned graph, a Search ID (`id:<hex>[@N]`, optional separate snapshot, unpinned selects current) or unique exact name,
depth 1–3 (default 1) and group limit 1–100 (default 20). Reject invalid
limits. Use these original LF-terminated files in the checkout root.
`fee.go` contains `package p\nfunc Fee() {}\n`. The bytes of `use.go` are

```go
package p
func Bill() { Fee() }
func Send() { Bill() }
```

Ask for Fee at depth two. Require Bill at distance one via [24,27) and
Send at two via [46,50) then [24,27), with both hops in use.go. At depth
one return Bill and mark the depth boundary. A direct-only reader misses
Send. A known target with no observed uses still returns a seed summary,
exposure and coverage. These are expected results for a future reader.

## Shared read and evidence prerequisites

Follow the [graph read contract](GRAPH_READ_CONTRACT.md). The integrated
[publisher](../graph_storage.blood) stores `vena-graph-v2` with `syntax-v2`,
file facts, symbols, sites, decisions, lookup probes and bound edges.
It replaces rows on publication. A token cannot retrieve a previous image.
The [callers tool](../mcp.blood) retains its own token and limits.

1. Validate arguments and external cache scope. Pin a read-only transaction
   per image. Validate metadata cardinality, format, canonical root, input
   mode, instance, generation, manifest, extractors, resolver and recomputed
   graph token. Reject corrupt or incompatible stored facts as
   `INDEX_UNAVAILABLE`. On busy, discard the whole attempt and reopen all
   handles, at most four attempts total. Never create or repair the index.
2. Require scoped [Discovery](DISCOVERY.md). In strict mode repeat membership
   and safe digest checks before comparing any supplied `graph_meta.token`,
   then select the target. Disk drift or incomplete validation wins as
   `STALE_INDEX`, then old token as `STALE_CONTEXT`, then
   `TARGET_NOT_FOUND` or `AMBIGUOUS_TARGET`. Count all exact candidates
   before limiting choices. No traversal on failure. An empty index cannot
   establish absence in source. Reserve unchecked snapshot-only for a later
   single-image mode with explicit unchecked status and no fresh claims.
3. Use immutable verified bytes throughout. A reread requires the same
   digest. Validate half-open UTF-8 boundaries, spelling, containment,
   site owner, endpoints, decision and binding links against that image.
   Before release repeat strict membership and digest checks even for
   misses, ambiguity and stale-token answers. Discard both sides on any
   live drift. A later write falls outside this observation.
4. Qualify every opaque ID by checkout, side and publication. Keep the
   versioned stable declaration key separately for pairing. Require checked
   declaration, identifier, signature and optional implementation ranges,
   explicit visibility and provenance. Compare exact component bytes or
   versioned digests over those ranges. Keep bodies out of storage and
   excerpts out of answers. Missing required proof blocks that operation.
   Unsupported descriptors leave semantic details unknown.

[Declaration facts](../graph.blood) lack separate signature bounds.
[Web extraction](../native/web.c) can put the entire initializer in the
body. Require arrow parameters and return annotation through the arrow
in signature evidence and isolate the expression or block as implementation.
[Go extraction](../main.blood) marks visibility `go`, while the publisher
tests for `export`. Require a versioned Unicode Lu check on package function
names and explicit inline named export evidence for supported TS/TSX.
Do not infer visibility from the current exported flag alone.

| Synthetic change | Required classification |
|---|---|
| Multiline Go signature, change a parameter type, then edit only the body in a separate pair | Signature bytes change first, implementation bytes second. Explain the type only with a supported descriptor. |
| Go Écho versus écho, exported Fee renamed fee | Public then private in each pair. Removal and addition, retain old exposure. |
| Bodyless prototype | Checked signature, absent body, unsupported execution path. |
| `export const f = (x: number) => x + 1`, change number to string or only 1 to 2 | Signature-only or implementation-only respectively. Never lose x. |
| Prefix use.go with `//😀\r\n`, then separately split the emoji with a span | [32,35) and [54,58), no changed declaration or binding. Invalid span rejects the image. |

Report public removal, export loss or signature change even with zero local
edges. Added exports can affect resolution. A body change merits behavioral
review. A descriptor may explain parameter order, types, optional/rest
markers, constraints and declared returns. Mark inferred returns, overloads,
re-exports, receivers and dynamic dispatch unknown where unsupported.
Equal text cannot prove semantic equivalence.

## Ordered bounded walk

Use one Blood breadth queue over incoming dependencies, keyed by side,
seed and node. Store consumer → dependency. Start every admitted seed at
zero and mark it visited. Expand only bound calls, stopping at module
owners and the requested depth. Keep callback attribution. Imports, JSX,
value and type references where supported are terminal. Expand only distances 0 through depth−1. Every step including
a gap costs one hop. At depth one include Bill calling Fee but exclude
imports of Bill until depth two. Never enqueue terminal evidence.
Keep them separate from calls. Excluded uses are diagnostics only.

Use one total order before paging. Within a priority group compare relative
path, numeric start, numeric end, role, relation, site ID, source ID and
target ID. Strings use unsigned UTF-8 bytes. For a failed lookup substitute
a tagged scope, namespace, requested name and module probe key for the
target field. Match those probes to the dependency, including relevant
alternatives. A spelling in an unrelated module supplies no evidence.
Require bounded ordered adjacency and lookup access with continuation
after the full tuple. Enforce [publication uniqueness](GRAPH_READ_CONTRACT.md).
Reject repeated published keys within one stream. The current relation
and textual site indexes cannot supply this order. Validate bounded,
ordered adjacency and reverse lookup capabilities on every input image
during index validation, before traversal. If either is absent or cannot
guarantee the required order, return `INDEX_UNAVAILABLE` (CLI exit 4,
MCP tool error). Never substitute a raw scan, sort a limited page or
return partial findings.

1. Process distance first, then side (base before head), stable seed key,
   kind (call, reference, gap), witness and owner. Compare whole sequences
   of site tuples lexicographically **from seed outward**. Reverse only
   for display. A gap ends the outward search at its failed decision.
   Map a single pre-edit image to one side with one selected seed.
2. For each side and seed stream calls first, then references, then
   gaps. Within kind visit the frontier in outward witness order, each
   parent in numeric site order. For gaps open at most two ordered streams per parent, first
   alternatives keyed by parent ID, then probes keyed by the parent's
   canonical (scope, namespace, name, module). Require publisher-normalized
   keys. Unsupported mappings count as coverage gaps, never wildcard scans.
   Load one head or EOF per stream in that order. Merge by full tuple,
   breaking ties by stream order. Refill only the consumed head before
   selecting again. Stop with unknown tail if a required head cannot be
   obtained within budget. Charge each fetched head once, even on ties.
   Fold a shared decision by site and relation, retaining its alternatives. Require ordered seeks before enabling
   this walk. Equal-length parent prefixes in order followed by sorted
   steps produce globally ordered witnesses within the kind.
   First occurrence wins for every group (shortest distance then least
   full outward path). Group calls by owner and terminals by kind, owner,
   relation and normalized lookup key for gaps or referenced endpoint
   for references, per seed and side. Preserve all failed-step alternatives.
   Count distinct sites and retain the first
   two distinct sites in full outward witness order per group, using
   each site's earliest witness. Only call owners enter the next frontier.
   Commit each complete group representative immediately. Until exhaustion
   label counts as lower bounds. Samples are append-only in witness
   order, never replaced. Mark cycle counts partial on every early stop. Stop immediately on admitting the requested number of groups,
   before any refill or EOF probe. Report an unknown group remainder
   even if the last group happens to consume the last physical row.
   Advance distance only after completing all streams at this distance.
3. Never requeue a visited owner or list the seed as a consumer. Record
   self and ancestor edges in the seed summary, with count and first two
   distinct proofs in outward order per seed across committed rows.
   Include the predecessor segment proving ancestry. A cross edge to a
   visited peer proves no recursion. Do not enumerate cycles.
4. Charge at most 2,000 distinct call states including roots and 10,000
   logical adjacency or lookup advances per request across sides and seeds.
   Charge tentative states once. Cross-stream matches, lookahead and
   cache hits count as ordinary advances. Bound each page
   by the remaining allowance. Apply the per-image fact limits below to single-image reads too.
   Require publisher-verified size counters before decoding. Keep logical charges independent of caching and insertion order.
   Only an explicit logical cursor advance returning EOF closes a stream.
   Each advance costs one work step against the same 10,000-step budget,
   whether it yields a row or EOF. Count rows and EOF steps separately.
   Debit before advancing. Never charge a buffered head twice. No advance
   after a work or group stop. Short pages, physical EOF flags, cache
   contents and incidental prefetch prove nothing. Physical batch size
   cannot change witnesses, charges, omissions or tail status. A charged final EOF
   on step 10,000 can prove exhaustion only if all required streams are
   closed, all pending heads consumed and no eligible frontier remains.
5. On interruption keep the ordered prefix, discard any incomplete row and mark cycle counts partial.
   Retain work charges and earlier complete layers. Report the reason,
   affected sides and seeds, and unknown remainder including untouched
   frontiers. At the exact cap require positive end evidence to declare
   exhaustion. Distinguish witnessed further rows from unknown tail and
   deliberate depth boundaries. Another raw row need not imply another
   group. Never infer an exact omission count from lookahead alone.

Keep [syntax provenance](decisions/0003-evidence.md) on every bound hop.
Carry both endpoint IDs, site ID, path, digest, span, role, relation,
provider, rule version, evidence class and binding reason including alias
links. A failed step carries owner, site proof, lookup key, outcome
(missing, ambiguous or unsupported), reason and sorted alternatives.
It has **no target ID**. Keep decision changes as seed causes apart from
path hops and omission reasons. Never traverse a gap or join sides.

| Adversarial fixture | Expected result |
|---|---|
| A → C precedes both A → B sites, B → D precedes C → D. Include D → D and D → A. Query D. | Depth one B then C. Two adds A once via B, counts three sites and samples both A → B sites before A → C. Three adds no owner. Record self at one and ancestor at three. Adding A → D makes A direct. |
| Add B → C to the acyclic diamond without D's outgoing edges | B remains direct. No cycle proof from the cross edge. |
| Missing adjacency cursor with valid reverse lookup and otherwise valid image | INDEX_UNAVAILABLE, CLI exit 4, zero traversal reads, no fallback scan or partial results. |
| Missing reverse lookup cursor with valid adjacency and otherwise valid image | Same failure even when a direct call would fill the group limit. Repeat with each side of a pair and an unordered cursor. |
| Reverse insert 102 incoming sites including starts 9, 100 and 109 in one path | Numeric order 9 before 100 before 109 across page boundaries. Identical first group after reopen. |
| Reference stored before higher-priority call, limit one | Call first, unknown tail. Interrupt before first call and require no reference. |
| One gap in the last probe stream, all other streams at EOF, depth one, limit one, physical pages 1, 17 and 10,000 | Byte-identical responses including counters, partial cycle status and unknown remainder. No EOF advance after admission. With limit two, require a charged final EOF for completion. At 9,999 prior steps the last row exhausts work with unknown tail. At 9,998 the row and EOF fit exactly. |
| 10,000 direct callers, limit 20 | First 20 callers in witness order with incomplete counts, including under reversed insertion. |
| Ambiguous A via B and C to D, B first in outward order | One gap via B retaining both alternatives under either insertion order. Fold 25 identical JSX uses of one endpoint into one reference group with 25 sites and two samples after exhaustion. |
| First seed has 10,000 distinct self-call sites in the first call stream without EOF evidence, second seed has a caller | No consumer groups. First seed records 10,000 distinct self-edges with partial cycle count and first two proofs. Second seed unvisited. Repeat with 10,001 sites, reversed insertion and pages 1, 17 and 10,000. Same prefix and charges. |
| Identical provider facts versus corrupt duplicate key | One published row and one traversal charge after folding. Corrupt stream fails INDEX_UNAVAILABLE. |
| Same gap via both lookup heads | Two head reads before first emission at limit one, one site. With one advance left on entry and no proof about the other head, emit no gap and report unknown tail. |
| Injected state cap of 20 with proven end versus a required 21st at limit 100, duplicate provider inputs and cached replay | First fits, next state interrupts the layer. Same logical charges on replay. |
| Import and JSX alone, unsupported dispatch, same spelling in another module | Zero calls. Supported terminal evidence or explicit coverage gaps only. No unrelated gap. |

## Selection and transport

Select once for all renderers. Include schema, observations, freshness,
scope, language and role coverage, skips, depth boundary, work counts,
tail status, truncation, warnings and every admitted seed with its causes.
Keep [diagnostics](DIAGNOSTICS.md) aggregate. No raw errors. Include side,
seed, owner, kind, distance and complete ordered witness in each group.
Limit ambiguity to the first 20 choices by name, path, numeric identifier
start and ID, with total and omitted counts. Preserve ambiguity even if
only one choice fits. If zero fit, return RESULT_TOO_LARGE as in Search.
Test both boundaries. Keep checkout, side and publication separate from
the wire ID. Pair comparisons use one token per side.

Measure compact UTF-8 JSON including escaping, punctuation and final
metadata, excluding LF. Choose the longest complete prefix within both
group limit and 60,000 bytes. Recompute status and counts for each candidate
prefix and independently measure the final encoding. Never skip an expensive
earlier row. Report exact group omissions only after complete enumeration,
otherwise a known lower bound and tail status. Oversized mandatory metadata
or causes yield a bounded `RESULT_TOO_LARGE` error. A future MCP adapter
must also fit the entire 262,144-byte frame including framing, request ID
and escaped copy. Fail with a bounded framing error without reselecting.
Validate ID size before admission to reserve error space.

Require identical [CLI](CLI.md) and [MCP](MCP.md) data at 60,000 bytes.
At 60,001 drop the last whole optional group or choice and update counts,
or fail for mandatory overflow. Exercise 20 and 21 choices, escaped CRLF,
emoji and long IDs. Frame size 262,144 fits, 262,145 fails. A walk stopped at one of three groups without lookahead reports an
unknown remainder. Separately pass three fully enumerated groups to the
transport selector with limit one and require exactly two omissions.

## Test evidence

The [Go file classifier](../graph.blood) marks `_test.go` conditional and
[resolution](../graph_resolution.blood) makes conditional uses unsupported.
Today an eligible invoice_test.go supplies a file candidate and coverage
gap only. Hand-built edges can validate traversal separately.

Require a supported versioned test profile, same-package membership,
verified testing import, checked top-level `TestInvoice(t *testing.T)`
declaration and bound calls before suggesting TestInvoice → Bill → Fee at
depth two. At depth one only Bill is reached. A package p_test control
remains unsupported. Exclude an unrelated same-name test from reached
results. A web `*.test.tsx` import or callback gives at most file evidence
without runner proof. Keep changed tests separate, mark base-only tests
historical and deduplicate by side and test ID or candidate file, preserving
shortest paths and seed links. Report ignored suites in aggregate.
No execution or sufficiency claim.

## Later comparison of supplied images

Start with two complete, immutable synthetic Discovery images with verified
bytes and manifests. Label historical inputs immutable, separate from a
live strict observation. Pin and validate both independently before pairing.
Require the same canonical repository, relative scope, input mode, path
normalization, eligibility and disclosure policies, graph and component
versions, extraction, resolver and build/test profile. Allow different
generations, instances, file membership and digests. Reject unlike scopes,
explicit lists or incompatible policies as `INCOMPATIBLE_SCOPE` before
computing removals. Distinguish changed ignore file contents from a change of policy version.
A changed supported configuration under the same policy
requires fresh resolution and a configuration cause. Reject uninterpretable
profiles. Never compare incomplete scans or use patch hunks as proof.

For supplied pairs require immutable bounded input trees with a trusted
in-memory membership check independent of Discovery. For each candidate
verify eligibility under both policies (intersection) including evaluation
of absent paths. A complete parent listing or proven missing ancestor in
the immutable tree proves absence. Unknown or inaccessible membership
suppresses comparison. Never persist or log hidden names. Discovery cache
pairs alone cannot prove removal. Test missing versus ignored and unreadable.
Require explicit absence proof for a removed file, including in the Fee
fixture. Apply common disclosure to both sides before emitting any evidence. If
either policy hides a path eligible on the opposite side, in either direction,
return only aggregate scope uncertainty
without a path, ID, witness, alternative or deletion claim. Suppress the
entire pair including derived consumers. Reverse the pair and require
the same suppression, including when a previously hidden file becomes visible. A missing eligible entry
alone cannot establish physical deletion.

Pair unique stable declaration keys only. Compare signature, visibility
and implementation independently. Keep moves and renames as removal plus
addition even for identical blobs. Unstable duplicate handles never transfer
identity. Preserve unowned edits at module or file level. Module causes
stop there. Use side-local spans for optional hunk attribution. An empty
old interval cannot erase an adjacent declaration.

Resolve every site on each side including unchanged files. For stable
owners with byte-identical bodies match by body-relative start, end, role
and relation. For unchanged whole files also allow file-relative site
matching. Compare normalized binding chains (local alias, specifier,
imported name, resolved module and stable target), probes, outcomes,
reasons and alternatives. Ignore pure offset shifts in import links.
Keep original side proofs. Lost, gained, retargeted or uncertain decisions
seed the affected owner on each existing side. For changed bodies or
uncertain correspondence keep unmatched sites side-specific and seed
conservatively. Never equate dependency sets or outcome multisets.

Admit removals on base, additions on head and modifications on both.
Union all distinct causes by (side, stable seed), then sort and count before
traversal. Use side-local disambiguation for unpaired duplicates. Reject
more than 32 with `TOO_MANY_SEEDS`, never trim public warnings. Bound
preparation per side by the [shared image limits](GRAPH_READ_CONTRACT.md). Charge duplicates before deduplication. Abort overflow as
`PREPARATION_LIMIT` (CLI exit 1 or MCP tool error) without walking a partial image.

### Deletion oracle

Delete only fee.go from the opening pair. Require all three declaration
seeds below at depth two. Keep file inventory changes separate. The lost
binding cause links the base bound call at [24,27) to the head missing
lookup for directory ".", package p, name Fee at [24,27). Send → Bill at
[46,50) remains bound on both sides.

| Side and seed | Cause | Required call groups |
|---|---|---|
| Base Fee | Removed public function | Bill at one, Send at two via Bill |
| Base Bill | Previously bound Fee use lost | Send at one |
| Head Bill | Missing Fee lookup | Send at one |

Thus four call groups survive even though Send appears three times.
No head Fee or fabricated edge. Restore fee.go and require base Bill
(missing) and head Bill (gained) each with Send at one, plus head Fee
(added) with Bill at one and Send at two. No cross-side witness.

| Pair control | Expected result |
|---|---|
| Import F as x and G as y from the same module, then G as x and F as y. Keep `function Run(){ x(); y() }` unchanged. | Relative to the opening brace x at [2,3) changes F → G and y at [7,8) changes G → F. Two retarget causes per Run seed, one Run per side despite unchanged multisets. |
| Add then remove competing TSX sibling for an extensionless named import | Untouched owner loses binding to ambiguity then regains it. Explicit suffix control remains bound. |
| Move a file to one then two identical destinations. Base X → Y only, head Y → Z only in a separate pair | Separate removals and additions. No X → Y → Z path. |
| 15 modified declarations plus one removal, then 16 modifications, then 16 plus one addition | 31 and 32 admitted, 33 rejected before any walk. Repeated causes add no seed. Zero changes give zero groups. |
| Different subroots, changed policy version, absent side, truncated scan | Reject before pairing. No synthetic removal or partial comparison. |
| Stale disk plus old token, refresh then old token, write after hashing on a live side | STALE_INDEX, STALE_CONTEXT, then STALE_INDEX discarding both sides. Include same-size writes, miss and ambiguity. |
| Corrupt metadata, busy on second handle, publication during read | INDEX_UNAVAILABLE for corruption. Retry both together on busy, stop after four attempts. Never mix publications. |

## Deferred Git acquisition

The [roadmap](../ROADMAP.md) defers changes. Require separate approval and
a release-specific [Blood reader review](RESEARCH.md) covering object
formats, loose and packed reads, containment, transitive licenses and
notices. Record source, version and obligations before adoption. Proposed
per-side ceilings before allocation or inflation are 100,000 object reads,
128 tree levels, 32 delta links, 16 MiB per decoded object, 256 MiB each
for cumulative compressed and inflated bytes including repeated bases.
Apply stricter Discovery and preparation limits too. Validate exact limits
and one over for every counter before enabling acquisition.

Accept explicit full local commit IDs for both sides or one base and a
strict live Discovery head. Record commit and tree IDs or live manifest
token. The live side includes eligible untracked files and final disk bytes.
Capture bounded directory listings privately before taking the live image
and verify them again before release, including absence proofs. Never log
hidden names. On drift discard both sides with STALE_INDEX.
No guessed parent, index-only mode, checkout, shell Git, hooks, filters,
fetch or project execution. Verify local root and object containment.
Reject malformed objects, unsafe paths and duplicates. Skip symlinks and
submodules with aggregate reasons. Evaluate each tree's own rules even for
tracked blobs. Use private external scratch images, never replace the live
cache and clean up on every exit.

Missing or unsupported history yields `HISTORY_UNAVAILABLE` without HEAD
fallback. Policy mismatch yields `INCOMPATIBLE_SCOPE`, decode overflow
`PREPARATION_LIMIT`, live drift `STALE_INDEX`. Require loose/packed parity,
malformed input rejection, hidden tracked file suppression and a dirty
untracked caller present only in the live comparison.

## Review trace and remaining gates

| [Review finding](CONTEXT_IMPACT_REVIEW.md) | Resolution and falsifying control |
|---|---|
| Shared 1, Impact witness order and scheduling | Ordered bounded walk, reversed insertion, interrupted layer, diamond and self-call flood |
| Shared 2, declaration proof | Shared prerequisites, multiline and bodyless cases, Unicode and expression arrow |
| Shared 3, compatible observations | Read sequence and supplied images, subroot mismatch and late drift |
| Shared 4, parity | Selection and transport, choices and both byte boundaries |
| Astra deletion and site identity | Deletion oracle in both directions and per-site alias swap |
| Both reviewers on seeds and tests | Pair admission at 31/32/33 and separate test profile controls |
| Neon history and shared contracts | Deferred acquisition, independent decode limits and disclosure checks |
| Quality concerns about evidence, repeated work and gaps | Tagged failed steps, one queue, reproducible charges and unrelated module control |

Before each approved slice hand-label original fixtures, then compare
normalized paths, spans, reasons and omissions after reversed enumeration,
reopen and clean rebuild. Check tokens separately. Record expected, returned,
missed and unsupported direct and indirect consumers and tests. Reject any
invented hop. Apply [testing gates](TESTING.md) including M1–M6. Measure
cursor work and peak RSS per process with retained buffers and retained
prefixes. Input limits alone cannot establish memory safety. Freeze actual
wire fields and error reservations before exposure. The current graph lacks ordered cursors, independent signature evidence,
verified size counters and a supported Go test profile. No runtime, resource,
Git reader or independent quality verdict is claimed. Give Astra and Neon
the same frozen revision and evidence independently for correctness and
maintainability review. Close and recheck every finding, including minor
ones. Require four unconditional PASS verdicts on the same final revision
under the [acceptance gate](../AGENTS.md#acceptance-gate) before integration.

## Revised estimates

Sequential person-days including fixture work, one owner per file set.
Count shared prerequisites only once across projects. Each row exits on
the corresponding controls above.

| Owner and slice | Days |
|---|---:|
| Graph owner, shared GRAPH_READ_CONTRACT.md prerequisites | 6–10 |
| Query owner, strict pre-edit walk and bounded layer evidence | 3–5 |
| Evidence owner, exposure and test candidate classification | 2–3 |
| Comparison owner, supplied images, disclosure, rebinding and seed admission | 4–7 |
| Membership owner, immutable absence checks and privacy controls | 2–4 |
| Transport owner, encoding and parity after separate approval | 2–3 |
| Hardening owner, M6, RSS, replay and integration fixes | 2–4 |
| History owner, separately gated reader validation and acquisition | 5–9 |

Internal pre-edit evidence totals 11–18 days including graph prerequisites,
17–29 through supplied pairs, 19–32 with transport and 21–36 after hardening. Optional Git brings
the total to 26–45 assuming a usable reader. Exclude shared Search reader implementation, new semantic or Go
test resolution providers, external review turnaround and comparative
benchmarks. Re-estimate after cursor and memory validation and reader review.
