# Impact analysis plan

Research only at `8e5d78d`. No new command, tool, dependency or schema is
approved here. The question is which consumers and tests deserve inspection
and what evidence connects them to an edit.

## First failing case and input contract

Take two complete, compatible graph snapshots of one synthetic Go directory.
In the base, `fee.go` contains `package p\nfunc Fee() {}\n`. The unchanged
`use.go` contains these UTF-8 bytes with LF endings and a final newline.

```go
package p
func Bill() { Fee() }
func Send() { Bill() }
```

Delete only `fee.go`. A walk starting exclusively in the new graph loses both
consumers. At depth two expect a removed Fee, base Bill at distance one via
[24,27), base Send at distance two via [46,50) then [24,27), and a head
missing lookup at [24,27). The head still has Send → Bill. It has no edge
to Fee. Restoring the file reverses the lookup transition. This is a red
case for a future implementation, not a test run.

Require the [graph contract](SYMBOL_GRAPH_PLAN.md) per side. Pin checkout,
instance, generation, manifest, input mode, policy and provider fingerprints,
file digests, declarations with checked extents and visibility, sites with
owners, lookups including misses, decisions, reverse adjacency and coverage.
Diff also needs signature and implementation comparisons against the exact
hashed buffers or versioned component digests computed during extraction.
Do not persist source bodies. A pre-edit request supplies one target and one
snapshot. A diff supplies two explicitly identified observations. Each
returns evidence within those observations only.

## Current boundary

- [Caller selection](../main.blood) requires one exact definition by name.
  [Web matching](../web.blood) handles a subset of imports. The
  [store](../storage.blood) keeps candidate names, specifiers, display paths,
  lines and owners under `vena-callers-v3` or `vena-discovery-v1`. There is
  no persistent resolved graph, byte-level path proof or retained base.
  Repeated name queries could conflate owners and lose same-line sites.
- [Discovery](DISCOVERY.md) includes eligible untracked files without Git.
  Cached CLI reads are unchecked. [MCP code](../mcp.blood) checks freshness
  before the supplied token and advertises only `vena_callers`.
  [Impact CLI](CLI.md) and [expanded MCP](MCP.md) are proposals.
- Everything below depends on graph publication and a separate owner decision.
  Start in Blood with bounded indexed reads from direct bsqlite as in the
  [index probe](INDEX_PROBE.md), retaining the isolation proposed by the
  [storage decision](decisions/0002-storage.md). Avoid loading an entire
  graph or persisting transitive closure, which would add invalidation work
  even for unused paths. Keep impact independent of context generation.

## Before editing

Pin one scoped graph reader. Check identity and format, verify the stored
manifest mode strictly by default, then check the graph token, then select
an ID or unique exact name. Report disk drift as `STALE_INDEX`, token mismatch
as `STALE_CONTEXT`, absence as `TARGET_NOT_FOUND` and duplicates as
`AMBIGUOUS_TARGET` with sorted choices. No traversal on failure. An explicit
snapshot-only read labels freshness unchecked. Explicit lists cover only
their members. A verified scan describes one observation.

Return a review list for a hypothetical body edit. Include direct references
and public exposure separately so a caller considering a signature change
can inspect them too. Do not simulate a new signature, resolve hypothetical
overloads or predict a break. A known target with no observed uses returns
success with scope, gaps and omissions.

## One walk per side and seed

1. Store the direction consumer → dependency. Walk **incoming bound calls**
   breadth first from the seed at distance zero. A one-hop owner is direct.
   Two or three hops are indirect. Never follow outgoing dependencies into
   siblings. Module owners terminate a path. Keep callback attribution flags.
2. At every expanded node collect bound imports, JSX, value and type uses
   as separate terminal references where supported. Charge one hop and
   preserve the relation. An unused import cannot turn its module into a
   caller. Never expand a reference as a call. Keep reference and call
   findings distinct even for the same owner.
3. For each side and seed mark the seed visited before expansion. Visit a
   call owner once at its shortest distance. Record self or back edges as
   evidence without requeueing or reporting the seed as its own consumer.
   A repeated node alone does not prove a cycle. Flag recursion only for an
   self-edge or edge to an ancestor on the witness path. Do not enumerate all cycles.
4. Sort seeds by encoded key. Process each breadth layer in witness order,
   then incoming sites by relative UTF-8 path bytes, start, end, relation,
   source and target keys. The first path in seed-outward order wins ties.
   Keep one predecessor per visited owner. Retain site counts for each inspected owner pair
   and a bounded sample, deduplicating by graph edge key across providers.
   Return paths in consumer-to-seed order. Group by side, seed, finding kind
   and owner, keeping relation and site for terminal uses. Never splice sides.
5. Collect possible uses via matching scope, namespace, requested name and
   module lookup alternatives. Show the failing step and sorted alternatives.
   Missing, ambiguous and unsupported decisions stop there. A proven
   exclusion is diagnostic only. Never traverse a spelling match or invent
   a site for unobserved syntax. Preserve [syntax provenance](decisions/0003-evidence.md)
   on every hop. An indirect path establishes potential exposure only.

Use depth 1 by default, range 1–3, and 20 result groups by default, range
1–100. Reject invalid values. Proposed initial request-wide ceilings are
32 seeds, 2,000 visited states and 10,000 inspected adjacency or lookup rows,
including duplicates, across both sides. Page ordered reads within the
remaining allowance. Count a state per side, seed and node. Process distance
before side (base first), seed and witness so deep walks cannot hide direct
hits. Order results by distance, side, seed, kind (call, reference, gap),
witness and owner. Annotate test candidates on the corresponding result.

Depth defines scope. Report the unexpanded boundary separately. On work
exhaustion return the proven prefix, affected sides, limit reason and unknown
remaining count. Never claim an exact total from a partial scan. For output
limits admit only complete witnesses in order, counting omitted groups when
known. Reserve space for status and seed summaries inside the proposed
256 KiB serialized response including any MCP text copy. Refuse if required
metadata cannot fit. Keep current caller limits unchanged.

## Git changes

**Recommended sequence.** First compare two supplied immutable manifests
in original fixtures. Later let a CLI-only, read-only local object adapter
materialize a base from an explicit full commit ID and compare it to either
another full commit ID or a strictly verified Discovery observation. Report
the ordered pair and resolved tree identities or worktree manifest token.
The latter compares final disk bytes including eligible untracked files.
It does not isolate staged changes. Never guess a parent, merge base or
branch. Defer index-only, merge-base and cross-checkout modes. A patch alone
cannot supply deleted callees or the unchanged importers needed for resolution.

- Require a verified repository root. Read only authorized local metadata
  and objects. Apply the same containment, ignore and resource rules to
  each virtual tree using its own rule files. Reject unsafe paths, duplicate
  keys, malformed objects and exhausted decode limits. Skip symlinks and
  submodules with aggregate coverage reasons. Never check out a tree, fetch,
  run Git, filters, hooks, compilers or project tools. Evaluate the pinned
  Blood Git package separately against [release research](RESEARCH.md).
  Verify object formats, packed objects, limits, provenance and transitive
  notices before adoption. Unsupported storage or missing history fails
  explicitly without fallback to HEAD.
- Build separate private scratch images under the external cache using the
  same graph rules. Reuse an existing pinned side only on exact provenance.
  Never replace the live index to analyze history. Recheck live inputs
  before returning. On drift discard the pair. Release both readers and
  clean scratch images on success or error. Fail the comparison on missing
  sides, invalid spans, parse failure, incompatible policies or incomplete
  scans. A bounded walk over valid images can still return partial results.
- Compare eligible path maps by digest. Distinguish proven tree deletion
  from leaving scope. Where exclusion prevents proof, report membership
  uncertainty and suppress newly restricted locations and evidence. Apply
  a common disclosure policy before presenting either side. Keep excluded
  paths out of output. A change to effective build or resolution inputs
  requires fresh resolution and a separate configuration reason. If the
  profile cannot be interpreted, mark affected coverage unknown.
- Pair only equal stable graph keys. Compare descriptor, visibility and
  implementation independently. Use checked half-open byte extents on
  their own side for optional hunk attribution. An insertion with an empty
  old interval cannot erase an adjacent declaration. Component comparisons
  take precedence over line overlap. Preserve unowned edits as file or
  module changes. Formatting inside a body may produce a conservative hit.
  A line shift alone changes locations, never the seed set.
- Seed removals on base, additions on head and modified declarations on
  both. Treat renames and moves as removal plus addition. Optionally annotate
  a unique one-to-one identical-blob move as a hint. Duplicate blobs,
  unstable handles and similar names cannot transfer identity or evidence.
- Resolve all sites on each side, including untouched files. Compare
  decisions by site key in byte-identical files with stable owners, including
  binding chains and failed lookups. Report lost, gained and retargeted uses.
  For a changed decision seed the affected owner on each applicable side
  for upstream review, keeping the decision as cause and deduplicating
  identical seeds. A module change stops at the module. In edited files
  avoid guessing site correspondence. Compare owner-local dependency sets
  and conservatively seed owners with changed bindings, including import
  edits outside their bodies. Keep unmatched sites side-specific.
- Bound pair preparation independently of query pagination using graph
  admission limits on both inputs and finite object, inflated-byte and
  decision-scan budgets. Freeze numeric adapter limits before Git work.
  Abort on preparation overflow. Never compare a truncated manifest.

## Public contracts and tests

Classify surface changes separately from reachability. Start with Go
package functions whose names begin with a Unicode uppercase letter and
inline named TS/TSX exports within the supported profile. Compare visibility,
parameter order, types, optional/rest markers, generic constraints and
declared returns when the adapter can describe them. Keep provider and
descriptor version. Missing descriptors, inferred returns, overload groups,
re-exports, structural interfaces, receiver methods and dynamic dispatch
need explicit unknowns where unsupported. Do not infer semantic equivalence
from unchanged text. Public removal, loss of export or changed signature
warrants external consumer review even with zero local edges. Added exports
can alter resolution. A body-only edit still warrants behavioral review.
No compatibility verdict follows from syntax alone.

Suggest tests reached by a supported path first. Require a versioned test
classifier with declaration evidence, for example a same-package Go
`TestInvoice(t *testing.T)` in `invoice_test.go` with a verified testing
import and supported profile. Identify test files by path convention alone
as weaker review candidates, including web `*.test.tsx` files with callback
sites. Never invent individual test names from strings. Separate changed
tests from reachable tests and label base-only tests historical. Deduplicate
by side and test ID or file, keeping shortest witnesses and seed links.
Exclude unrelated same-name tests. Report unsupported runners, external
test packages and ignored suites as coverage limitations. No execution,
pass prediction or guarantee that suggested tests suffice.

## Evidence and acceptance

Include schema, side tokens, freshness, scope, coverage by language and role,
skip counts, depth, work counters, truncation and warnings. Each finding
needs its seed and change reason, owner, distance, relation and ordered
witness. Each hop carries endpoint IDs, site path and digest, half-open UTF-8
bytes, provider, rule version, evidence class and binding reason. Preserve
CRLF and alias chains. Keep [diagnostics](DIAGNOSTICS.md) aggregate and
separate. No source excerpts or raw errors. Distinguish incomplete extraction,
unresolved decisions, missing external consumers and response truncation.

Hand-label the opening case and these independent synthetic controls before
implementation. Arrows below denote calls unless qualified.

| Case | Expected observation |
|---|---|
| A → B twice, A → C, B → D, C → D, D → D, D → A. B's site precedes C's by path. Query D at depths 1, 2, 3. | B and C direct, then A once via B, two A → B sites, no D result or loop. Adding A → D promotes A to direct. |
| Change exported Fee's parameter type, then edit only its body, then make it private. | Surface warning, behavioral review, then removal and addition with old paths. An unrelated private edit emits no public warning. |
| Move a file unchanged, then repeat with two identical destinations. | Separate side IDs throughout. Only the unique pair gets a hint. No cross-side path. |
| Add a competing TSX sibling to a TS named import. Then remove it. | Untouched caller loses a binding to ambiguity and regains it. Explicit suffix control remains bound. Import and JSX alone yield zero calls. |
| Base X → Y only, head Y → Z only. Query Z. | No X → Y → Z witness. A missing base aborts diff. An ignored removal leaks no path. |
| TestInvoice → Bill → Fee plus an unrelated test and a web test file with only an import. | Depth two suggests TestInvoice with two hops. No unrelated suggestion or web execution claim. A deleted test stays historical. |
| Prefix use.go with `//😀` and CRLF. Introduce a split code point separately. | Both sites shift eight bytes without a declaration change. Invalid span aborts preparation. |
| Duplicate target, stale disk plus old token, then refreshed disk with old token. | Sorted choices on fresh ambiguity. Drift wins over token mismatch. No traversal on either stale read. |
| Zero callers with unsupported dispatch, then high fan-in with limit one, then forced work exhaustion. | Explicit gap, deterministic first complete witness with known omissions on complete scan, then unknown remainder. |
| Commit pair versus dirty disk with an eligible untracked caller. Mutate disk during comparison. | Only the live pair includes that caller. Drift discards the result. No live cache replacement. |

Repeat with reversed enumeration, reopen and clean rebuild per side.
Compare normalized paths, spans, reasons and omissions to independent labels.
Test side identity and tokens separately. Record expected, returned, missed
and unsupported consumers and tests separately for direct and indirect
cases. Reject any invented bound hop. Apply [testing gates](TESTING.md)
after approval and send the same frozen revision and evidence separately
to both implementation reviewers.

## Delivery estimate after graph readiness

One owner per file set, sequential engineering days including fixture work.
These are planning ranges, excluding graph implementation, external review
turnaround and new language or semantic providers.

| Owner and slice | Prerequisite and exit | Days |
|---|---|---:|
| Query owner, internal pre-edit walk | Indexed reverse reads and verified tokens. Pass cycle, tie, stale and limit cases. | 2–3 |
| Evidence owner, surfaces and test mapping | Checked descriptors and test classifier inputs. Pass public and test controls. | 2–3 |
| Diff owner, immutable pair comparison | Independent images and decision enumeration. Pass deletion, move, rebinding and parity cases. | 3–5 |
| Git adapter owner, local acquisition | Approved dependency and containment limits. Pass dirty, packed, missing and malformed object cases. | 4–7 |
| Transport owner, approved exposure | Versioned envelope and resource gates. Verify CLI parity with any separately approved MCP surface. | 2–3 |

Stop first at internal pre-edit evidence (4–6 days including mapping).
The full sequence is 13–21 person-days assuming a usable local object reader.
Re-estimate if Git admission fails. Keep diff internal until base selection,
deletion and privacy gates pass. No comparative benchmark is part of this plan.
