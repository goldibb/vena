# Context and impact design review

**Decision — revise both designs before implementation.** Keep both as research. No graph snapshot, new command, MCP tool, dependency or expansion of the PoC is approved here.

Both reviewers independently received the same brief, both plans, the same base and unapproved graph, and no runtime results. Both confirmed local access via `git show`. Neither saw the other's findings. T3 reported `gpt-6.3-astra` for Codex and `gemini-4-neon-high` for the requested Antigravity `gemini-4-neon`.

| Plan | Reviewer | Correctness | Maintainability |
|---|---|---|---|
| Context | Astra | Revise ordering, partial reads and packing boundaries | Conditional pass with one comparator and explicit boundary tests |
| Context | Neon | Revise cursor, signature, framing and error bounds | Revise optional fields, unchecked mode and buffer lifetime |
| Impact | Astra | Revise deletion evidence, rebinding, prefixes, seeds and Go test coverage | Revise scheduling and evidence types |
| Impact | Neon | Revise graph prerequisites, witness order, limits and history policy | Revise shared contracts and separate Git acquisition from the first slice |

## Frozen inputs

References use line numbers in these exact objects. The two plans live on separate commits.

| Key | Git object |
|---|---|
| C | `bbf5aa08d8729e9ef6bb74a7846bb5f93075dc81:docs/CONTEXT_ENGINE_PLAN.md` |
| I | `d00dc6ccc79c178e67af7e75437dcd52f920b977:docs/IMPACT_ANALYSIS_PLAN.md` |
| Base | `8e5d78dcd8e20dbf4e5052d6da661f9e49a3dfc8` |
| G | `1e944441435498dc9deda26e50fda7d799ffdae3` (unapproved) |

## Shared blockers and recommended decisions

1. **Order before paging.** C103–130 ranks by preferred excerpt, I87–93 by site. G `graph_storage.blood` 24–29, 113–115 indexes relation and textual site ID. Offset 100 can sort before 9, and the earliest callee declaration can belong to outgoing site 102. Both reviewers reject sorting an arbitrary first page. Prefer one numeric site order if the owner accepts the ranking change. Otherwise require a separate ordered context cursor, including module-line keys. Fail closed without bounded access. Reverse physical insertion order in the 102-site fixture.
2. **Freeze declaration evidence.** C65–72 needs exact signature bytes. I26–31, 154–160 and 181–192 need separate change evidence and visibility. The [graph plan](SYMBOL_GRAPH_PLAN.md) lines 87–89 describes a descriptor. G `graph.blood` 6–9 lacks signature bounds, and G `native/web.c` 103–106 treats the whole initializer as a variable's body. Cutting before it loses arrow parameters. G `main.blood` 80–82 sets Go visibility to `go`, while G `graph_storage.blood` 82 checks for `export`. Require checked spans, versioned component digests or exact buffers, and explicit visibility. Test multiline Go, prototypes, Unicode exports and expression arrows. Digests detect byte changes. Only supported descriptors can explain parameter changes.
3. **Define one read contract.** C50–78 and I57–63 agree on checking identity, then disk drift before token mismatch, then lookup. Keep that precedence. Start both with scoped Discovery. Impact mentions explicit lists while Context defers them. Comparing unlike scopes could manufacture removals. Check scope and policy compatibility before pairing. A strict excerpt uses the immutable verified bytes. A live diff must also recheck before release and discard both sides on drift (I140–146). Label immutable historical inputs separately. Test stale disk with old token, refresh with old token, and a write after hashing.
4. **Select once across transports.** C62–63, 194–198 and I59–61, 110–116 leave different bounds. Impact's wire limit alone could let CLI admit more witnesses than MCP. Propose a common 60,000-byte data cap, then check the entire 256 KiB frame including escaped copy and request ID. Cap sorted ambiguity choices by count and bytes, report omissions, and fail oversized mandatory metadata with a bounded error. Test exact limits and one-byte overflow on both transports. The current [caller limits](../limits.blood) alone impose no future Impact contract.

## Context blockers

- **Prove the tail (Astra, C126–130, 217–224).** Lookahead proves more rows exist. Exhaustion exactly on the last row cannot prove that. Distinguish complete, observed more and unknown. Return only an ordered prefix and keep deliberately unevaluated adjacency separate.
- **Count after union (Astra, also a Neon test gap, C143–152, 214–215, 245–250).** At 100 disjoint excerpts, continue inspecting reasons. A contained reason can fit, a bridge can reduce the count and a new disjoint excerpt can fail. Test all three and require exact rollback one byte below the bridge cost. Count reasons independently of excerpts.
- **Freeze the boundary matrix (Neon, C75–78, 162–180, 206–220).** Astra accepts byte accounting. Neon objects to the absent field and suggests charging an empty array zero or raising the minimum. Keep the [CLI](CLI.md) line 19 minimum of one and exact byte accounting. An absent field costs zero and `[]` costs two. At one, signal framing in metadata, set truncation and classify the target only once, as unchecked when applicable. Above one, unchecked mode returns metadata and an empty array with adjacency unevaluated. This is a proposed clarification. Test both modes at one and two. Rejecting unchecked Context would also require revising [MCP](MCP.md) line 36.

## Impact blockers

- **Require the full deletion result (Astra, I19–24, 161–173, 208–215).** The opening assertions could pass with missing changed-owner seeds. Require the groups below and reverse the transition on restoration. A failed lookup ends with a key and outcome, without an invented target ID.

| Side | Seed and cause | Required consumers |
|---|---|---|
| Base | Fee removed | Bill at 1 and Send at 2 via Bill |
| Base | Bill lost a binding across the pair | Send at 1 |
| Head | Bill now has a missing Fee lookup | Send at 1 |

- **Preserve site identity (Astra blocker, Neon polish, I165–173).** Swap the imported targets of aliases x and y while leaving `x(); y()` intact. Even Neon's proposed outcome multiset can stay identical. Compare body-relative sites, roles and binding chains for unchanged bodies. Conservatively flag owners when correspondence is uncertain.
- **Guarantee the first result (both, I73–116, 222).** An early reference can exhaust work before a higher-ranked call. Commit only complete breadth layers in output order or read in exactly that order. Compare site tuples seed-outward and reverse only for display. In the diamond, put A → C before A → B but B → D before C → D. A must still reach D via B. Record self and ancestor edges in bounded seed evidence without reporting the seed as a consumer. A cross edge alone proves no recursion. Interrupt between reference and call at limit one and flood the first seed with lookup rows. Mark unvisited work unknown.
- **Admit seeds explicitly (both, I101–116, 161–177).** Deduplicate by side and stable seed, retaining all causes. Count a modified declaration on both sides twice. Reject more than 32 before traversal to avoid silently dropping public warnings. Test 31, 32, 33 and repeated causes.
- **Separate classification from reachability (both, I194–204, 227).** G `graph.blood` 45–51 and `graph_resolution.blood` 87–92 make Go test files conditional and their uses unsupported. Hand-built edges can test the walk. Require a supported test profile and verified declaration before claiming TestInvoice → Bill → Fee. Otherwise report a candidate file and coverage gap. Include an external test package as a negative control.
- **Gate history separately (Neon, I118–153, 174–177).** The [roadmap](../ROADMAP.md) lines 44–48 defers Git changes. Astra accepts the staged research. Neon flags scope and tracked files matching ignore rules. Retain the research sequence, starting with supplied images. Distinguish tree membership from disclosure eligibility. A tracked file hidden by new rules must yield scope uncertainty without a leaked path or false deletion. Before Git work require a release-specific reader review, numeric decode limits and separate errors for unavailable history, incompatible policy, preparation overflow and drift.

## Quality and optional simplifications

- C116–123, 134–167, 208–215. Distinguish evidence, binding reasons and omission causes. Remove constant rank fields from the v1 comparator. Reuse unchanged encoded lengths when many reasons share text and independently measure the final bytes. Keep terminal escaping separate from canonical JSON (C80–82, 157–159).
- I71–108. Use one breadth queue keyed by side, seed and node. Reuse bounded adjacency pages across seeds only if logical work charges stay reproducible. Keep imports and JSX terminal in Impact and outside Context calls (C111–115, I77–81). Report unsupported roles explicitly. Test unrelated same-name gaps in another module.
- Neon questions retaining all buffers and the tokenizer exercise. [Discovery](DISCOVERY.md) line 34 allows 64 MiB of source. [M6](TESTING.md) line 16 measures RSS per process. Four readers alone do not prove a violation. Measure before changing buffer ownership. Preserve the digest check on any reread. Keep token arithmetic illustrative, with relative error undefined at zero.

## Verification and remaining evidence

Both reviewers independently checked the examples. The coordinator also read the frozen fixtures as UTF-8 and resolved all 29 Markdown link occurrences in the plans against their own trees.

- C8–23, 169–192, 244–246. [10,18) spells `func F()`. G calls F at [38,39) and [43,44). F calls H at [21,22). The task orders are F/G/H for callers and F/H/G for dependencies. The target array is 129 bytes, 132 with an emoji ID. Escaped CRLF costs four. Target-only charges at 1, 2, 128, 129 and 130 are 0, 2, 2, 129 and 129. The stub gives −11 and 7.86% absolute relative error. No model-token guarantee follows. Full edge field order and realistic IDs remain unfrozen (C159–160).
- I9–24, 222–231. Bill → Fee at [24,27) and Send → Bill at [46,50) shift to [32,35) and [54,58) after the eight-byte prefix. Send → Bill survives deletion. In the diamond, depth one reaches B and C, depth two adds A once with two A → B sites, depth three adds no owner. Adding A → D shortens its path. X → Y and Y → Z on different sides never compose.
- C259–273 and I241–258 sum correctly. Context estimates 3–5 person-days for the synthetic prototype and 9–16 through hardening. Impact estimates 4–6 for pre-edit evidence and 13–21 through transport, including 7–12 for pair comparison and Git acquisition. Re-estimate after pricing graph prerequisites and validating the reader. These ranges exclude graph implementation and external review turnaround.
- Static design review only. No builds, runtime suites, M1–M6 results, comparative benchmarks or measured cursor and memory evidence. No approval follows from example arithmetic. After revisions, give both reviewers the same frozen inputs and evidence independently before integration.
