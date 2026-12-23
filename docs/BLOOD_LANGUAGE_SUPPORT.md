# Reading Vena's own Blood source

## First failing case and acceptance contract

Give the extractor one original file, `probe.blood`, as immutable UTF-8 bytes with LF, a final newline and no BOM. Do not load a workspace. The current [native inputs](../native/prepare.sh) lack a Blood grammar. This is a proposed red case, never executed.

```blood
namespace vena
// ł leaf()
priv fn leaf() -> u8 { 1 }
pub fn run() -> u8 { leaf() }
```

Compare these hand-labeled facts using zero-based, half-open byte ranges in the original buffer.

| Fact | Name range | Whole construct |
| --- | --- | --- |
| Private function `vena.leaf` | [36,40) | [28,54) |
| Public function `vena.run` | [62,65) | [55,84) |
| Bare call inside `vena.run` | [76,80) | [76,82) |

Require exactly two declarations, one call site and no diagnostics. Ignore the comment at [21,25) where the same name occurs. The two-byte `ł` catches character counting. With CRLF, shift the three rows by 2, 3 and 3 bytes respectively. Check the slices as well as offsets.

- Delete the last `)` only. Require a parse diagnostic, no published facts from the damaged buffer and successful parsing of the original again. Reject a recovered tree even if both declarations survive.
- Replace only the call with `lost()`. Keep its site unresolved. Never infer a target from the old bytes.
- For this closed fixture a later resolver can expect one local candidate from `run` to `leaf`. Parsing alone cannot establish binding. A parameter named `leaf` must block that inference. Keep [resolution](ARCHITECTURE.md) separate.

## Recommendation

At the existing [language expansion stage](../ROADMAP.md), try the official generated Tree-sitter grammar through Vena's current native runtime first. Keep extraction policy and scope checks in Blood. Start with explicit source files, top-level functions and bare calls. Exclude package and workspace manifests, qualified calls, methods, closures, quotes and generated code from the first claim. Record unsupported sites as gaps. The approved experiment is limited to in-memory parsing. Product integration remains a separate decision.

## Static evidence at the release

The local source tag [v0.0.19](https://github.com/anomalyco/blood/releases/tag/v0.0.19) resolves to `2d107f137191b2c89b36998034017627a48fbf34`. The cached release binary reported `blood 0.0.19 (#54f5e63e, store vintage #c0ae8ad1)` with a checkout-specific external store setting. The version banner alone does not establish a reproducible build. The [earlier inventory](BLOOD.md) uses a different revision. This review follows the release [skill](https://github.com/anomalyco/blood/blob/v0.0.19/skills/blood/SKILL.md), [compiler workflow](https://github.com/anomalyco/blood/blob/v0.0.19/docs/compiler-workflow.md), [pipeline](https://github.com/anomalyco/blood/blob/v0.0.19/compiler/README.md), [package guide](https://github.com/anomalyco/blood/blob/v0.0.19/docs/guide/packages.md) and [FFI guide](https://github.com/anomalyco/blood/blob/v0.0.19/docs/guide/ffi.md).

### Compiler parser

- [blood.parse](https://github.com/anomalyco/blood/blob/v0.0.19/compiler/syntax/parse.blood) takes a string and returns `Surface` or fails with `Rejected`. It delegates to `parse_scoped` with an empty inherited namespace. For fragments, supply known context or mark it unknown. A refusal exposes diagnostics, including possible `Site.Text` ranges. Do not expect a partial tree or assume every diagnostic has a text site.
- [Surface](https://github.com/anomalyco/blood/blob/v0.0.19/compiler/syntax/surface.blood) defines `TextSpan.lo/hi` as half-open UTF-8 byte offsets stored in u32. Read `items`, `ns`, `name`, `span` and [name_span](https://github.com/anomalyco/blood/blob/v0.0.19/compiler/syntax/parse/item.blood). The name may cover a dotted path. Follow `Fn.body` into `exprs`, through block statements and tail, then `Call.callee` to a bare `Path`. Keep the call and callee spans separate. Arena IDs are local to this parse.
- A blind scan of all `Call` nodes would overcount. The [expression parser](https://github.com/anomalyco/blood/blob/v0.0.19/compiler/syntax/parse/expr.blood) synthesizes an inclusive-bound helper with a zero-width callee. Require source-backed syntax and owner traversal. Keep `DotCall` separate.
- Public source functions exist. A standalone consumer API remains unproven. The [compiler package](https://github.com/anomalyco/blood/blob/v0.0.19/compiler/package.blood) uses compiler trust, multiple dependencies and separate IR, syntax and parse batches. There is no independent syntax manifest here. [Workspace trust tests](https://github.com/anomalyco/blood/blob/v0.0.19/compiler/drive_core/workspace/pkg_manifest_tests.blood) cover downgrading copied manifests. Do not grant compiler trust to Vena. Reconsider this path as a syntax oracle if a normal offline consumer can import it without the driver or privileged workspace setup.

### Official Tree-sitter grammar

The release [metadata](https://github.com/anomalyco/blood/blob/v0.0.19/editors/tree-sitter/tree-sitter.json) declares version 0.1.0 and disables generated bindings. The [grammar](https://github.com/anomalyco/blood/blob/v0.0.19/editors/tree-sitter/grammar.js) needs the [external scanner](https://github.com/anomalyco/blood/blob/v0.0.19/editors/tree-sitter/src/scanner.c) for strings and newline-sensitive punctuation such as opening parentheses. The release lacks generated parser.c.

I rechecked the [previous mirror pin](RESEARCH.md) against the release. Both [grammar.js](https://github.com/anomalyco/tree-sitter-blood/blob/53868306130cb4039580b2d12bf9d57684f93ab8/grammar.js) and [scanner.c](https://github.com/anomalyco/tree-sitter-blood/blob/53868306130cb4039580b2d12bf9d57684f93ab8/src/scanner.c) match byte-for-byte by SHA-256. At mirror revision `53868306130cb4039580b2d12bf9d57684f93ab8`, [parser.c](https://github.com/anomalyco/tree-sitter-blood/blob/53868306130cb4039580b2d12bf9d57684f93ab8/src/parser.c) identifies generator 0.25.3, ABI 15 and the C entry point `tree_sitter_blood(void)`. Its SHA-256 is `c334a62616b50f25513569ee4f4c17a46d62a5b19cec4b4b37934076c1586382`. The [parser header](https://github.com/anomalyco/tree-sitter-blood/blob/53868306130cb4039580b2d12bf9d57684f93ab8/src/tree_sitter/parser.h) is present. Matching inputs do not prove how this output was generated.

[Vena's runtime](../native/README.md) is Tree-sitter 0.25.10. Its [C API](https://github.com/tree-sitter/tree-sitter/blob/v0.25.10/lib/include/tree_sitter/api.h) accepts ABI 13–15. Use the existing runtime once, compile the parser and scanner with their matching headers and check `ts_parser_set_language`. Follow the [Go probe](../native/go.c) for bounded input, root error checks and cleanup. Read `ts_node_start_byte` and `ts_node_end_byte` before releasing the tree. Reject oversized input before u32 conversion and validate every range against the buffer.

The [generated node schema](https://github.com/anomalyco/tree-sitter-blood/blob/53868306130cb4039580b2d12bf9d57684f93ab8/src/node-types.json) exposes `namespace_item`, `fn_item` and `call_expr`. Track namespace changes in order. Require one simple declaration name because the `name` field can repeat across dotted names. Traverse only the function's `body`. Inspect the `function` field of each call and require a single bare identifier path. Generic and block calls have separate shapes. Avoid counting a nested call twice. Actual tree shapes and exact byte parity still need observation.

### Other options and distribution

- Blood's [alpha Tree-sitter runtime](https://github.com/anomalyco/blood/blob/v0.0.19/pkg/tree_sitter/README.md) reads converted ABI 14/15 tables in `.bstb` v2 format. Only a JavaScript scanner ships. This route needs table conversion and a Blood-language scanner port. The line-oriented syntax highlighter lacks a tree.
- The [CLI](https://github.com/anomalyco/blood/blob/v0.0.19/compiler/drive/cli_parse.blood) offers `show --callers --kind calls` with workspace synchronization. Reserve it for future checks in a trusted synthetic workspace with an isolated store. It does not establish an in-memory extraction contract. Never dispatch a target checkout's compiler.
- The [legacy grammar](https://github.com/LegacyCodeHQ/tree-sitter-blood/blob/21e9a272b3f0f7251cee98c6818158e840238291/tree-sitter-blood/README.md) directs new integrations to Anomaly. Its [manifest](https://github.com/LegacyCodeHQ/tree-sitter-blood/blob/21e9a272b3f0f7251cee98c6818158e840238291/tree-sitter-blood/package.json) says 0.0.2. The [parser survey](PARSERS.md) found no external scanner there. Avoid a second dialect. Its [Apache-2.0 license](https://github.com/LegacyCodeHQ/tree-sitter-blood/blob/21e9a272b3f0f7251cee98c6818158e840238291/LICENSE) requires retaining applicable notices, supplying the license and marking modified files on redistribution.
- [Blood](https://github.com/anomalyco/blood/blob/v0.0.19/LICENSE), the [official mirror](https://github.com/anomalyco/tree-sitter-blood/blob/53868306130cb4039580b2d12bf9d57684f93ab8/LICENSE) and [Tree-sitter core](https://github.com/tree-sitter/tree-sitter/blob/v0.25.10/LICENSE) use MIT terms. Preserve each applicable copyright and permission notice in distributions. Review [Blood component notices](https://github.com/anomalyco/blood/blob/v0.0.19/THIRD-PARTY-NOTICES.md), including Unicode where applicable, and generated headers before shipping.

## In-memory feasibility experiment

One owner for the Blood adapter and fixture. Freeze the above oracle before any implementation. Run the missing-language case first, then link only the pinned additional grammar and scanner into the existing parser host. Feed the LF, CRLF, broken, restored and renamed buffers in memory, offline. Capture language registration, node kinds, original slices, normalized facts, diagnostics and cleanup on each path. Stop on any mismatch. No persistence, MCP, repository scan or target execution is needed.

Open questions are whether the combined binary links cleanly on arm64, whether recovery flags the malformed input and whether the spans match both newline forms. If the grammar disagrees, isolate the smallest failing buffer and check the compiler parser's accessibility separately before choosing a fallback. This would cover only part of [P1](TESTING.md). Combined-host P0, full P1, scope resolution, isolation, fuzzing and release gates remain outstanding. No builds, parser runs, installs or benchmarks were performed.
