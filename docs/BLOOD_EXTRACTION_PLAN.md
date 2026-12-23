# Blood symbol extraction after the isolated probe

**Decision requested.** Approve one additional expression shape in the isolated
experiment. Keep the existing function headers and return two unresolved
sites for a call nested in an argument. Stop there for review. This plan
authorizes no implementation, product language registration or graph writes.

## First failing acceptance case

One owner would take the [oracle](../experiments/blood-parser/oracle.blood.in),
[Blood reader](../experiments/blood-parser/probe.blood.in) and
[C bridge](../experiments/blood-parser/bridge.c) together. Freeze the expected
report first. Pass one immutable UTF-8 buffer with LF, final newline and no BOM.
Change only the last call in the [original fixture](BLOOD_LANGUAGE_SUPPORT.md).

```blood
namespace vena
// ł leaf()
priv fn leaf() -> u8 { 1 }
pub fn run() -> u8 { leaf(leaf()) }
```

At `0db0534d40f78a8e456b8e0512ae8f84432a6016` the oracle explicitly expects
`gap` for this mutation. Replace that expectation in the proposed red test
and reproduce the failure before changing the reader. This is intentionally
a syntax test. The outer call supplies an argument to a zero-parameter
declaration. Neither type correctness nor a target follows from the spelling.

| Fact in report order | Name bytes | Whole bytes | Exact whole slice |
|---|---|---|---|
| Private function `vena.leaf` | [36,40) | [28,54) | `priv fn leaf() -> u8 { 1 }` |
| Public function `vena.run` | [62,65) | [55,90) | `pub fn run() -> u8 { leaf(leaf()) }` |
| Outer call owned by `vena.run` | [76,80) | [76,88) | `leaf(leaf())` |
| Inner call owned by `vena.run` | [81,85) | [81,87) | `leaf()` |

Require exactly these four facts, two unresolved sites, zero edges and no
diagnostics. Use zero-based half-open byte ranges throughout. Check slices
and offsets independently. With CRLF add two to every endpoint in row one
and three in the other rows. The comment contributes no site. Rename only
the inner occurrence to `lost()` and require unchanged offsets and outer
spelling, updated enclosing slices and no cached target.

## Evidence boundary

The [experiment report](../experiments/blood-parser/README.md) supersedes
the earlier feasibility questions for these inputs only. It records seven
passing tests on Apple arm64 with Blood 0.0.19, Tree-sitter 0.25.10 and
Blood ABI 15. One parser accepted Go, TS, TSX and Blood in sequence at
startup. Each source parse uses a fresh parser. See the [pin and hashes](../experiments/blood-parser/grammar.sh)
and [license inventory](../experiments/blood-parser/LICENSES.md). No new
dependency is proposed.

- Observed successes include simple namespace changes in order, top-level
  line comments, explicit `priv` and `pub`, a single function name, empty
  parameters, a scalar return and one numeric literal or bare zero-argument
  call in a block. Empty, whitespace-only and comment-only inputs yield no facts.
- The oracle rejects dotted function names, qualified calls, the parameter
  shadow case, the anonymous `=>` header and the nested example as gaps.
  It also checks malformed input followed by restoration and the record cap.
  A gap proves abstention, without identifying which grammar branch matched.
- The reader matches fixed preorder chains. The bridge sends kind, start,
  end and depth, including unnamed ancestors in depth. Unknown named kinds
  and the anonymous `=>` marker map to zero. Field roles and most anonymous
  tokens are absent. A matching chain alone cannot certify every modifier
  or distinguish every source form.

## Smallest change to investigate

The [release grammar](https://github.com/anomalyco/blood/blob/v0.0.19/editors/tree-sitter/grammar.js)
defines `call_expr.function` as a postfix expression and a repeated
`argument` list. An argument can have a binder, label and `value`, or be a
spread. These rules suggest the following traversal. The nested tree, field
assignments and token coverage still need observation at the pinned parser.

1. Capture both the positive tree and near misses with field names, depths,
   anonymous tokens and byte spans. Compare the projected records. If a
   rejected shape projects identically, preserve the distinguishing field
   or token in the bridge before accepting either. Keep policy in Blood.
2. Bound each subtree at the first subsequent depth less than or equal to
   its root depth. Consume one statement containing one outer call. Require
   the observed `primary → path → path_segment → identifier` in the function
   position of both calls. Allow exactly one plain positional argument whose
   entire value is a bare zero-argument call. Keep the existing zero-argument
   and number cases. Reject any unconsumed child or unsupported marker.
3. Stage the outer site then the inner site under the same declaration
   occurrence. Advance past the complete subtree once. Never rescan all
   descendants for calls or merge equal spellings. Publish only after the
   last record validates. A bounded two-level walk suffices for this slice.

## Additional acceptance cases

| Input or injected condition | Required result for the first slice |
|---|---|
| Original LF and CRLF, two namespaces, empty sources | Preserve the existing oracle byte for byte. Reset namespace and owner between buffers. |
| Replace the outer expression with `leaf(1)`, `leaf(leaf(), leaf())`, `leaf(leaf(leaf()))`, `leaf(x.leaf())` or `leaf(arg: leaf())` | Gap on a clean unsupported tree, zero facts including the earlier declaration. Confirm the tree for each variant. |
| Retain `fn x.run`, `run(leaf: u8)`, `{ => leaf() }` and qualified-call controls | Gap, no owner or candidate leaks. Add a valid nested call followed by an unsupported function to catch early publication. |
| Delete the outer closing parenthesis, then restore the exact buffer | Require a parse error and zero facts even if recovery retains both names. Restoration must reproduce all four facts. Stop and investigate if the root is clean. |
| Original 25-record fixture plus 230, 231, 232 copies of `// c\n` | At 255 and 256 records retain the original facts. At 257 return only overflow. Recheck counts if the wire layout changes. |
| Inject reversed, out-of-bounds, non-root empty or mid-`ł` spans | Range error before slicing. Also require child containment and ordered disjoint siblings. Nested extents may overlap by containment. |
| Simulate length above u32, failed registration, absent tree or invalid output count | Host error, no facts. Reject oversized input before narrowing or reading bytes. Test the length guard without allocating a huge buffer. |

Keep the existing 1,024-word buffer and four-word records initially. Count
markers as records. A root parse error precedes traversal, overflow discards
the entire prefix, and only a complete positive multiple of four within
capacity reaches decoding. Permit zero width only for the root. Release
cursor, tree and parser on every acquired path. The output cap does not
bound parser memory or nesting. Input limits, hostile-depth tests and
native fuzzing remain necessary before wider use.

## Later options, in priority order

Each row needs separate approval and a failing oracle. Cost estimates are
relative to the small first slice and describe work, without timing claims.

| Priority and cost | Grammar evidence and proposed fixture | Acceptance and main risk |
|---|---|---|
| 2 · medium | A block repeats `statement`. Try `{ leaf()\nleaf() }` with a real newline, then a comment between calls. | Two distinct sites in source order. Inspect newline-sensitive punctuation and keep closure headers excluded. A comment or string containing call text adds no site. |
| 3 · medium | `struct_item`, `enum_item` and `type_item` share a named header. Start with `pub struct Box { value: u8 }` under a simple namespace. | One type declaration with name and full extent, no call or function definition. Freeze separate variant, field and alias fixtures before claiming member coverage. Whole-file abstention limits mixed-file coverage. |
| 4 · high | `parameter` has a name and optional default. Blocks admit `let_statement`. Revisit `run(leaf: u8)` and a local binding of the same name. | Record binder span, lexical owner and visibility interval. Preserve a syntactic site while blocking a same-name global edge. Establish initializer and default scopes before resolving. |
| 5 · high | A function body can be an expression or absent. Probe `pub fn run() -> u8 = leaf()` and a bodyless header separately. | Require one owned call in the expression case. A prototype has no implementation extent. Verify compiler acceptance separately from grammar recognition. |

Defer dotted paths, inferred namespaces, imports, receivers, generic calls,
`call_block_expr`, closures, quotes, generated code and package manifests.
A block call can wrap an ordinary call. Counting both would duplicate the
site and attributing its body to the outer function could invent a caller.
Compiler parity, implicit visibility and inherited scope remain open.

## Conditions for graph integration

Keep the probe report in memory. A future adapter needs the following
agreements with [Discovery](DISCOVERY.md) and the [symbol graph](SYMBOL_GRAPH_PLAN.md).

- Supply the exact hashed bytes, root-relative path, language, checkout,
  membership and policy versions. Define eligible Blood sources and module
  identity first. A written namespace alone cannot establish a package.
  Never follow imports on disk or invoke a target compiler.
- Replace display strings at the boundary with declarations, implementation
  spans, lexical scopes and sites keyed by file, identifier span and role.
  Preserve whole-call spans for evidence. Use the graph's owner keys and
  duplicate occurrence rules. Two sites in this fixture must survive even
  if their eventual targets coincide.
- Require explicit coverage and diagnostics per file. Keep unresolved
  decisions until lookup, visibility, shadowing and ambiguity rules exist.
  Only a bound decision may create an edge. Track negative lookups so a new
  declaration can invalidate an unchanged caller.
- Version the grammar, scanner, bridge and extraction rules. Compare refresh
  with full rebuild on rename, deletion, malformed edit, restoration and
  policy change. Never serve old facts as current after a failed refresh.
  Agree on atomic failure versus published gaps before storage work.

After approval, follow the [test plan](TESTING.md) in the isolated package
with its own store. Preserve red and green evidence, rerun the original
regressions and native checks, then submit the same frozen revision and
evidence independently for Astra and Neon correctness and quality review.
This design adds no executed parser evidence. Combined P0, full P1, graph
invalidation, persistence, MCP, containment and release gates remain open.
