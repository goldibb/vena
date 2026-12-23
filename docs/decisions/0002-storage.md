# ADR 0002 · One SQLite database per worktree

Proposed. Start with Blood sql.sqlite over bsqlite, indexed edge tables and bounded Blood traversals. Transactions simplify crash recovery and sharing. Per-worktree duplication buys isolation. Reduce simultaneous C integration risks. Switch the adapter to upstream SQLite if provenance, locking, SQL support or recovery gates fail. Repeat every storage gate. Defer FTS5 when unavailable. Revisit graph storage only after measured traversal bottlenecks. See [invariants](../DATA_MODEL.md).
