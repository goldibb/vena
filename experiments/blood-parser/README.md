# Blood parser feasibility on Apple arm64

Run `./run.sh --missing-language` first (expected nonzero, undefined
`_tree_sitter_blood` on arm64), then `./run.sh`. Requires Git, Apple command
line tools, shasum and the trusted release at `~/.cache/vena-poc/bin/blood`.
First setup clones public sources into ignored `.work/.native`. See
[inputs and obligations](LICENSES.md). Repeat from the same directory
offline. Run serially. Remove only this experiment's .work to start fresh.
Templates keep experimental Blood sources out of the parent package.
The script stages a separate package with BLOOD_DB under .work.

## Observations

The initial one-test oracle failed to link without the grammar. The negative
mode repeats that failure with the final bridge. With the grammar added,
one Tree-sitter 0.25.10 runtime accepted Go, TypeScript, TSX, then Blood
ABI 15 in a startup check. Each buffer gets a fresh Blood-only parser. Both Blood C units include their local quoted
parser header. The grammar and scanner hashes match Blood v0.0.19.
The generated C hash matches the [pin](../../docs/BLOOD_LANGUAGE_SUPPORT.md).
Generation was not replayed.

Blood 0.0.19 (#54f5e63e, store vintage #c0ae8ad1) passed all seven native
tests, check, lint and build. The Mach-O arm64 executable links only
/usr/lib/libSystem.B.dylib dynamically. Its output follows in input order
(LF, CRLF, missing closing parenthesis, restored LF, renamed call).

```text
priv vena.leaf [36,40) [28,54) priv fn leaf() -> u8 { 1 }
pub vena.run [62,65) [55,84) pub fn run() -> u8 { leaf() }
call vena.run leaf [76,80) [76,82) leaf() unresolved
priv vena.leaf [38,42) [30,56) priv fn leaf() -> u8 { 1 }
pub vena.run [65,68) [58,87) pub fn run() -> u8 { leaf() }
call vena.run leaf [79,83) [79,85) leaf() unresolved
parse error
priv vena.leaf [36,40) [28,54) priv fn leaf() -> u8 { 1 }
pub vena.run [62,65) [55,84) pub fn run() -> u8 { leaf() }
call vena.run leaf [76,80) [76,82) leaf() unresolved
priv vena.leaf [36,40) [28,54) priv fn leaf() -> u8 { 1 }
pub vena.run [62,65) [55,84) pub fn run() -> u8 { lost() }
call vena.run lost [76,80) [76,82) lost() unresolved
```

The observed named tree has namespace_item → identifier and two fn_item
nodes separated from the namespace by a line_comment. Each function has
visibility, identifier, parameters, scalar_type and block children. Under
block → statement the call is call_expr → primary → path → path_segment →
identifier. The other body is primary → number. A root error rejects the
whole buffer before traversal. Cursor, tree and parser are released in
reverse order when acquired. No native handles survive a call.

## Limits

This is a partial P1 result for the [hand-labeled oracle](oracle.blood.in).
Only simple namespaces, explicitly visible top-level functions with empty
parameters, scalar returns and one number or zero-argument bare call in a
block are exercised. The reader matches named tree shapes, not compiler
semantics. Unknown shapes discard the entire report as a gap. The tests
include dotted names, qualified calls, nested calls and a shadowing parameter.
The bridge caps output at 256 records (named nodes plus anonymous `=>` markers) and rejects lengths above u32.
No resolution, incremental reuse, persistence, repository discovery, MCP,
C#, combined P0, product suite, isolation, fuzzing or release verification.


## Review regression checks

Before the fix, the anonymous block header in `{ => leaf() }` produced a
spurious owner, empty input returned a range error and record 257 returned
a generic host error. The regression tests now require a gap, no facts and
a distinct overflow report respectively. Record 256 still fits. Only the
root may have a zero-width range. The registration test checks all four
languages on a single parser and verifies the Blood ABI before parsing.
Running the binary under `sandbox-exec -p '(version 1)(allow default)(deny network*)'`
reproduced the output above byte for byte.
