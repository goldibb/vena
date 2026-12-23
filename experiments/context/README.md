# In-memory Context experiment

Stages 1–2 of [the selection plan](../../docs/CONTEXT_ENGINE_PLAN.md)
against the [graph read contract](../../docs/GRAPH_READ_CONTRACT.md).
This nested Blood 0.0.19 package has no dependencies beyond the standard
library, no host capabilities and no arguments. Its entry point checks the
original F/G/H fixture silently. Nothing here opens a repository or exposes
a command, MCP tool, transport or model input.

From this directory, with a separate store for each checkout, run serially:

```sh
b="$HOME/.cache/vena-poc/bin/blood"
export BLOOD_DB="$HOME/.cache/vena-poc/context-$(git rev-parse --show-toplevel | shasum | cut -c1-16)"
"$b" --version
"$b" test --engine native
"$b" test --engine vm
"$b" check
"$b" lint
"$b" build -o "$BLOOD_DB-smoke"
"$BLOOD_DB-smoke"
```

## Input contract

All records are original synthetic data. The caller supplies one immutable
Discovery observation with a verified schema, opaque token, eligible UTF-8
buffers, unique paths, digest labels and prevalidated publication counters.
The selector borrows these records and returns owned evidence. Numeric
indices are local references within one image. Each image supplies its own resolved focus for the same request, including
after a busy retry. No ordinal carries over between images.
One file index identifies one path and digest throughout the observation.
The fixture issuer vouches for actual digest equality, extraction, executable
body boundaries, language visibility, lexical proof and binding validity.
The prototype checks span nesting and UTF-8 boundaries. It does not derive
facts from spelling, parse code, compute hashes or implement lookup.

A Call is the joined projection of a verified bound direct call, decision
and site. Site IDs are unique across this projection, so equal IDs determine
both endpoints. The role and relation are both call. A safeLine is a positive
attestation of two safe lexical boundaries and no sibling declaration.
Absence suppresses that form, including at module scope. Lines use LF or
CRLF and include the terminator. Directional gap counts are optional indexed
summaries for the chosen focus. Extraction gaps and unsupported roles are
separate. None means unknown. The reader never sums directional counts into
a global count. Resolver classification remains upstream.

The synthetic publisher validates and folds raw duplicates before sorting
the complete stream for each endpoint direction. Line validation is cached
by owner and range. Each site still has to lie inside its attested line. This setup costs memory
linear in fixture size and precedes reader work. It assumes trusted small
fixtures within Discovery and graph limits. Sizes represents pre-fold
publisher totals including facts outside this projection. No encoded graph
decoder or physical paging is tested. The immutable vectors support direct
ordinal access with no batches, prefetch or scan at read time. Only the
bounded reader charges summaries, rows, EOF and probes. A probe contributes
no reason. The work knob can interrupt the two 100-row directions early.

## Prototype decisions and checks

- A–C use the proposed task names, understand by default, and numeric site
  order before choosing a form. Rebuilding the projection simulates reopen.
  F owns [10,26), G [27,48), H [49,60). G calls F at 38 and 43.
  F calls H at 21. Synthetic fan-out isolates ordering from parsing.
- D and M use explicit signature and lexical evidence. Go case labels and
  arrow parameters come from fixtures. No scanner guesses missing spans.
- E–F use scripted attempts. A failed verification stands for a changed
  digest, membership, ignore policy, symlink or unreadable tree. Final drift
  discards even staged errors. Busy discards the attempt before retrying.
  Owned values model lifetime. No real race, handles or RSS measurements.
- G–J exercise injected packer ranges and caps, rollback, codec and framing.
  The evidence field contains compact array bytes. At one byte it is absent.
  Omission counts refer to reasons. A strict framing omission is derived from
  framing and strict together. Unchecked takes precedence. Tests use short
  IDs for arithmetic only, plus the 127-byte symbol vector. Display and token
  arithmetic are isolated test oracles. No tokenizer or renderer is shipped.
- N checks supplied counters only. Real preparation limits, storage, release
  checks, ambiguity choices, transport budgets and parity belong to later
  stages. Source authorization remains undecided. Only synthetic excerpts
  are eligible here. No performance or integration claim follows.
