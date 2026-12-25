# Fifth probe · concurrent snapshots on macOS arm64

## Run from the checkout root

Use one existing private local directory outside all source trees. Supply the entire intended manifest on every refresh. The cache option uses the canonical current directory as the scope. It does not search for a Git root. Run the server from the same directory.

```sh
cache="$(mktemp -d)"
./vena index --cache "$cache" fixtures/go/*.go
./vena callers CreateProject --cache "$cache"
./vena mcp --cache "$cache"
```

[Scope selection](../scopes.blood) uses the SHA-256 of the canonical cwd as the database basename. Two worktrees at the same commit get distinct databases. Scoped reads recheck the process cwd, stored root and source paths. Restart the server after moving a checkout. Scoped results derive checkout-relative paths from verified manifest keys, even when input used an absolute checkout alias. The manual `--db FILE` mode trusts the caller to choose and isolate the database. Keep both modes separate. Re-index pre-probe v3 databases once before serving MCP to populate snapshot metadata. Earlier formats require `--full`.

## Decision and evidence

A single rollback-mode bsqlite transaction on the live file excludes readers. With the previous executable at 0343b52, a FIFO held the writer inside refresh. One CLI read and three retries 20 ms apart returned Error.Busy. Killing the writer restored the previous answer. This checks bounded retry under a held lock. It does not evaluate WAL.

Use a staged copy for this probe. [Blood](../storage.blood) controls the refresh, validation, transaction, token and decision to publish. The [POSIX helper](../native/publish.c) owns the following operations.

1. Acquire an exclusive flock on a persistent private FILE.lock. Retry at 10 ms intervals for about two seconds. A timeout produces INDEX_BUSY and exit 1. Even a refused database may leave an empty lock file. Never remove the lock while clients may be active.
2. Recover marked staging debris, copy the last committed database to FILE.next and let bsqlite update only the copy. A second writer starts from the latest published state. It still hashes every source. Identical inputs reuse parser output.
3. Close the transaction and database. If nothing changed, discard the staging copy and leave FILE as it is, with the same inode. Otherwise fsync the staging file and rename over FILE on the same filesystem. Existing descriptors retain the previous inode. Each new query opens the published path again. A rename can race the bsqlite inode check. On Busy, restart the entire read with a fresh descriptor, up to four total attempts. Persistent contention can still return INDEX_BUSY. Failure before rename leaves the last published file intact.

Reserve FILE.lock, FILE.next and their SQLite sidecars for Vena. Use dedicated local rollback-mode databases with no other writers or external SQLite maintenance. Every refresh copies the database and checks the copy, even if nothing changed. Space is needed for both images, the rollback journal and any old images pinned by readers. Competing manifests use the last successful publication. They are never merged.

## Acceptance checks

- [Publication](../tests/publish.py) exercises lock expiry, rollback, old descriptors, orphan recovery, foreign staging files and unsafe file types.
- [Concurrency](../tests/concurrency.py) holds a writer with a FIFO, queries eight live MCP readers, checks timeout and SIGKILL recovery, races eight refreshes of one edit and requires exactly one reparse. During alternating complete manifests, all 256 replies must match one of two expected result and token pairs. A separate check keeps eight MCP and four CLI readers active through 40 publications in each of the two modes. The last database must pass SQLite integrity_check. Run `python3 tests/concurrency.py ./vena --stress` for 300 publications and 4,800 replies in the rotation phase.
- [Isolation](../tests/worktree.py) creates synthetic Git worktrees with divergent edits, checks path boundaries and rejects a replaced database from a nested root and a retargeted symlink in a live server.
- [MCP](MCP.md) distinguishes disk drift from an outdated client token. Tokens identify content. Reverting to identical inputs can restore a prior token. There is no history or changed-file list.

These checks cover process termination before publication and trusted inputs. They give no guarantee against power loss, disk exhaustion, hostile path races, network filesystems or concurrent filesystem edits during hashing. A successful strict read describes the checked manifest only. A cached CLI `callers` read skips content verification. There is no automatic file discovery, queue fairness, merge of competing edits or cross-worktree conflict detection.
