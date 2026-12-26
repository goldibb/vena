# Third probe · durable callers snapshot

The [Blood storage adapter](../storage.blood) uses [bsqlite](../package.lock) directly. No native SQLite library is linked. The system sqlite3 CLI is an independent test reader. The dependency comes from the same Blood release as the compiler.

## Contract

Use a dedicated database in a private directory outside the input tree. Supply the **complete nonempty file list** each time. Omission removes a file. Keep separate databases for separate worktrees. Inputs and cache must be trusted.

```sh
db="$(mktemp -d)/index.db"
./vena index --db "$db" fixtures/go/*.go fixtures/web/*.ts fixtures/web/*.tsx
./vena callers CreateProject --db "$db"
./vena callers ProjectForm --db "$db"
./vena index --db "$db" --full fixtures/go/*.go fixtures/web/*.ts fixtures/web/*.tsx
```

- [Format v5](INDEX_FORMAT.md) stores absolute normalized keys and numeric line numbers. Relative and absolute inputs can be mixed. Imports and freshness checks follow the supplied absolute module path, preserving symlinks. Duplicate resolved paths, ambiguous normalization across symlinks and Go inputs in different directories fail with exit 2. In explicit database mode display paths follow the last successful input list even for reused files. Rebuild v1 to v4 using the final command above. Until then `callers` and MCP refuse them. Moving a checkout requires reindexing.
- Refresh reads each file, checks a versioned SHA-256 digest and parses only changed or new inputs. Bump the format or extractor version for incompatible changes. The full option bypasses reuse. Counts describe parser work, not bytes read.
- A transaction replaces the affected file rows, definitions and call candidates. The Go package check also covers reused rows. A failed parse closes the writer before commit. No source body is persisted. Paths, names, import specifiers and caller locations are sensitive.
- A query opens the committed database as a reader, reads the manifest and checks the [file filters and seals](INDEX_FORMAT.md#callers-tables) while matching the exact name. Resolution uses current snapshot visibility and relative module paths. This preserves unresolved sites for later edits without storing final target IDs. Scoped reads also resolve paths. Neither mode parses source files during lookup. Cached CLI results are explicitly unchecked against disk. MCP checks the files first.
- Limitations include full manifest scans, sequential writes, a single Go package and the [Go](GO_PROBE.md) and [web](WEB_PROBE.md) resolution limits. The [fifth probe](CONCURRENCY_PROBE.md) adds directory isolation and concurrent publication. There is no filesystem snapshot, change watcher or power-loss guarantee.

## Evidence

[Acceptance checks](../tests/index.sh) use five original files. After restart, a query succeeds with the caller file moved away. Unchanged refresh reuses five files. A same-size edit with preserved timestamp reparses one. Removing an export drops an untouched client's hit. Deletion, restoration and a malformed final input exercise pruning and rollback. Compare sorted logical rows with fresh databases and compare query output and exit codes with direct scans. Check integrity with SQLite. Separate cases cover path spelling changes and rejection of an unrelated database containing a user table.

A manual run used the public Go and TSX files identified in the earlier reports plus the TypeScript fixture. SQLite read 33 definitions and 76 candidate sites. The second refresh reused all three inputs. Indexed queries reproduced both Clean sites and all four useSidebar sites. This is functional evidence only.
