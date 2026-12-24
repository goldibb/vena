# Proposed CLI

For the implemented subset and exact invocation see the [README](../README.md) and [MCP probe](MCP.md). The table and flags below are design targets.

Commands run against the current directory or explicit `--root PATH`. No implicit parent traversal. No init required. `vena index` creates the external cache or refreshes it. `--full` discards reuse. Optional project policy can follow later. No command writes inside the analyzed tree.

| Command | Result | MCP equivalent |
|---|---|---|
| vena index | counts, exclusions, diagnostics, snapshot | CLI only |
| vena status | root identity, coverage, versions, snapshot | vena_status |
| vena search CreateProject | exact then prefix name matches, stable IDs | vena_search |
| vena symbol ID | declaration and span | vena_symbol |
| vena refs ID | observed references and gaps | vena_refs |
| vena callers ID | incoming call sites | vena_callers |
| vena impact ID --depth 2 | reverse paths including uncertainty | vena_impact |
| vena context ID --budget 4000 | selected excerpts and omissions | vena_context |
| vena mcp | stdio session | transport |

Accept a unique exact name in place of ID. Return sorted choices on ambiguity. Default depth 1, maximum 3. Default result limit 20, maximum 100. Context budget defaults to 4000, range 1–16000. Count UTF-8 bytes of the compact JSON evidence array as conservative estimated units, including punctuation. This is intentionally restrictive and model-independent. No exact tokenizer guarantee. Return an empty omitted result if even framing cannot fit. Exclude transport and fixed metadata from this budget, bound total responses separately.

Search and symbol default to strict checking in the CLI. Callers, refs, impact and context do so in both transports. Use `--snapshot-only` for explicitly unchecked historical results from the current generation. All queries support `--json`, `--snapshot TOKEN` and `--strict` for manifest checking. JSON uses the [shared envelope](MCP.md). Exit 0 for results including empty search, 2 invalid input, 3 missing or ambiguous target, 4 stale or unavailable snapshot, 1 internal failure. Diagnostics go to stderr. Defer `changes` until base selection and deleted symbols are tested. Defer full text to a separate opt-in mode.
