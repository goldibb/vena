# Proposed architecture

One local Blood process per CLI invocation or stdio session. Both use the same query functions. The CLI alone owns explicit refresh. An MCP process opens short read transactions against the selected local index. No daemon is needed for sharing.

    root policy → manifest → language adapters → file facts → resolver → SQLite
                                                                         ↓
    CLI / MCP ← bounded response ← context and impact ← snapshot reader ←─┘

## Boundaries

1. **Workspace** binds one canonical root to an external private cache. Start with explicit roots and a language allowlist. Skip symlinks, VCS metadata, secrets, dependency trees, generated output, oversized, invalid UTF-8 and binary files by default. Report exclusion counts. Ignore files can exclude more. Never execute target code or repository commands. Recheck containment when reading through a root handle. Fail closed on path races.
2. **Extraction** owns one file at a time. Blood controls traversal and original language-specific rules. Link libtree-sitter with a fixed grammar registry, including scanners. A small C shim owns opaque parser/tree/cursor handles and returns status, node kind and checked byte offsets. No borrowed pointer survives a call. Reject unsupported ABI, malformed ranges and oversized input. Free every handle on normal and error paths. Only the index CLI process runs parsers. A scanner crash terminates that invocation. Readers in separate MCP processes retain the previous committed state. Verify with a forced crash. Consider stronger subprocess isolation before untrusted deployments.
3. **Resolution** consumes declarations, imports, lexical scopes and call sites. Bind only supported, unshadowed cases. Record candidates separately. A same-name match alone never proves a call. Cap traversal by visited nodes, depth and result count. Keep shortest deterministic paths with edge evidence. Use reverse edges for impact, forward edges for dependencies. A test path is a suggestion, never a successful check.
   - In Go, resolve package-level calls across files under an explicit build profile. Restrict receiver calls to locally proven concrete types. Leave interface dispatch open. In TS/TSX, follow explicit exports, simple path aliases and JSX references. Separate type imports from runtime calls. Conflicting star exports remain ambiguous.
4. **Persistence** starts with sql.sqlite over bsqlite using bound parameters. Require transaction, locking and reopen tests before retaining it. Disable extension loading if using upstream SQLite. Store compact facts and optional FTS5 text for allowed snippets. Keep source text indexing opt-in. Use indexed name lookup and bounded adjacency batches. No full graph per agent. See [publication rules](DATA_MODEL.md).
5. **Context** ranks the requested declaration, direct callers, dependencies, then deeper evidence by distance, confidence, normalized path, offset and ID. Merge overlapping ranges per file, include provenance and charge separators and labels before admitting complete excerpts. Prefer a short signature if the body does not fit. Report omissions. Treat source as untrusted data.
6. **Later providers** attach validated SCIP occurrences without overwriting syntax. Require a producer manifest with matching source, project configuration and dependency fingerprints. Reject unverifiable snapshots. Join definition and occurrence by producer identity, then use syntax at the site to distinguish calls from references. Conflicts stay explicit. Future HTTP, SQL and verification providers emit separate typed evidence.

## Example failure to design around

Adding another export can change a previously unique resolution in an untouched file. Tracking only reverse edges to the old declaration misses previously unresolved sites. Keep lookup dependencies for misses and invalidate the affected scope or conservatively rebuild. A wrong confident answer costs more than an explicit gap.
