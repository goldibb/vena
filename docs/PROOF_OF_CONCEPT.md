# Proposed feasibility experiment

**The [Go](GO_PROBE.md) and [TypeScript/TSX](WEB_PROBE.md) in-memory probes, the [persistence probe](INDEX_PROBE.md) and [MCP agent test](MCP.md) have been authorized and run. The remaining plan awaits approval.** Timebox 48 elapsed hours, maximum two implementers. Plan for about 32 person-hours across two normal days. The windows below are checkpoints, not continuous shifts. Reserve 4–6 working days total for two implementers if follow-up is authorized. Preserve failed or incomplete gates at cutoff. A decision is due at the cutoff even if incomplete. No private inputs, product packaging or comparative measurements.

## Inputs and preparation

Host observed during research: macOS 27.3 arm64, Apple Clang 21, no blood on PATH. [Release checksums](https://github.com/anomalyco/blood/releases/download/v0.0.19/SHA256SUMS.txt) list blood-0.0.19-macos-arm64.tar.gz with SHA-256 `7cbb55dae59d7224e2d1fb1c6a204a4d360105c258f7a8a0e463637ced922128`. Only the published digest has been read. Verify the archive before extraction. Keep std-store adjacent, use an isolated store, confirm blood --version and check for dispatch overrides. Include preparation in the clock. Freeze SDK, generator, runtime, grammar, scanner and bsqlite revisions, licenses and hashes. If preparation fails, report it as a blocker. Disable downloads during execution.

Use one real public file each from Go standard library, a React TSX project, dotnet/runtime and Blood examples. Record revision, path, license, checksum and hand-selected anchors before parsing. Keep them outside Vena, exclude files with unclear terms and do not redistribute. Add original paired callers for deterministic edit tests. Only these original samples may enter the agent session.

## First 48 hours

- Day one. A owns the manifest, minimal grants, native parser adapter and pipeline. Verify the archive and native host, link Go then TSX. B owns storage and MCP. Verify bsqlite provenance before use, persist a bound row and reopen it. Agree on the hand-labeled fact and span format before implementation. Integrate both paths in one arm64 binary before expanding. At hour 12, reduce failing FFI to a scalar call, explicit lengths and opaque handles. Try a separately linked shim. Record a blocker if still failing.
- Day two. A extracts real Go and TSX anchors and a controlled two-file Go call. B exposes only vena_callers. Run a real agent against the original fixture, rename the callee, refresh via CLI, then ask again. Require the exact persisted edge first and a missing old target afterwards. Check the unchanged caller was not reparsed. Record binary dependencies, transcript, failures, reproducer and cleanup.
- At hour 48 decide. If the vertical slice passes but full gates remain, report conditional and request a bounded continuation. With one implementer serialize A then B and keep the same cutoff. Never infer a pass from a stub.

## Full experiment

Within remaining time or an approved extension, add real C# and Blood anchors, link all four grammars and storage together, repeat handle lifetimes and complete delete/restore, malformed inputs and full rebuild parity. P1 uses real files locally. P3 uses only original samples through an agent. If bsqlite is unsuitable or provenance remains unclear, isolate a native SQLite adapter and repeat the same persistence tests. Verify grammar ABI, scanner linkage and header versions separately on failure. Capture MCP negotiation on mismatch. A harness cannot replace an agent.

**Go** requires every P gate in [testing](TESTING.md), including four real files, one persisted resolved edge, unchanged caller repair and real tool invocation. FTS5 failure alone defers text search. **Conditional** means a named missing gate with a bounded follow-up requiring approval. **Stop** on unresolved native instability, data loss, containment failure or no credible integration path. Keep Blood unless the owner explicitly revises the decision.
