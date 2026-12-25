# Repository discovery

From the checkout root, use a trusted, stable, private cache outside the project. The working directory is the explicit root, even in a subdirectory or a tree without Git. Vena never searches for a parent repository or invokes Git, project tools or hooks.

```sh
cache="$(mktemp -d)"
vena index --cache "$cache" --discover --explain
vena callers Target --cache "$cache"
vena index --cache "$cache" --full --discover
vena mcp --cache "$cache"
```

Discovery takes no file arguments and rejects `--db`. It replaces the entire scoped manifest, including when empty. An explicit list switches that cache back to explicit mode. Use separate cache directories to retain both. The discovery format marker prevents older explicit-only readers from treating multiple Go packages as one.

## Membership and privacy

Vena sorts directory entries and hashes sorted path, digest and display records with a mode marker. Tracked and untracked files follow the same rules. Only lowercase .go, .ts and .tsx suffixes qualify. No Git index, global excludes or .git/info/exclude are consulted.

Each regular UTF-8 .gitignore applies to its subtree. Last match wins, including nested overrides, ! negation, / anchoring, directory suffixes, comments, escaped literals, *, ?, simple byte classes and ** path components. A pruned directory cannot be reopened by a rule for a descendant. Use `build/**` followed by `!build/keep.ts` to retain one direct child. Matching is case-sensitive and byte-oriented. POSIX named classes, complex class escapes and all Git quoting corner cases are outside this subset. Use explicit mode when exact Git behavior matters.

Diagnostic and trace counters contain no filenames or patterns. Each excluded subtree counts once. Rules cannot reopen a safety exclusion.

| Counter | What is skipped |
|---|---|
| skip_repository | .git entries and nested directories with any .git marker, including worktree files |
| skip_dependency | vendor, node_modules, .pnpm and .yarn directories |
| skip_secret | Case-insensitive name filter for .env prefixes, .ssh, .aws, .gnupg, secret and credential substrings and common key, password and token names. See [policy](../discovery.blood). |
| skip_unsafe | Symlinks, multiply linked files, special entries and other devices |
| skip_ignored | Entries excluded by local ignore rules |
| skip_unsupported | Other ordinary files, including rule files |
| skip_binary | Source with NUL or invalid UTF-8 |
| skip_oversized | Source larger than 1 MiB |

The name filter cannot detect credentials embedded in ordinary source. Exclude sensitive paths before scanning. The index contains paths and extracted names. Keep the cache private. Source reads reopen each component relative to the working directory with no symlink following. An unsafe .gitignore, unreadable input, invalid UTF-8 listing or rules, parse failure, or exceeded traversal limit aborts publication. Limits are 128 directory levels, 1 MiB per encoded directory listing or rules file and 64 MiB total accepted source held in memory. These are input limits, not peak memory guarantees.

## Freshness and resolution

A writer acquires the cache lock before scanning. An incremental refresh hashes all eligible source and reuses unchanged parser facts. Go direct calls require both the same directory and declared package. Duplicate definitions remain ambiguous across the checkout. Build tags and qualified Go imports remain unresolved. Existing relative web import rules apply.

Cached CLI `callers` reads use the published snapshot without checking the disk. `search` and `symbol` repeat discovery and hashing before and after each lookup by default and report STALE_INDEX on membership or content drift. Their `--snapshot-only` flag skips both checks. In text output the CLI quotes caller hits, paths and targets that contain terminal controls. It escapes C0, DEL, C1, Unicode line and paragraph separators and bidirectional controls. JSON and MCP retain the original values. MCP repeats discovery and hashing without parsing and reports STALE_INDEX on membership or content drift. Rule edits with unchanged effective membership preserve the token. Publication is atomic. The filesystem scan itself is not a point-in-time snapshot. Avoid concurrent directory moves or edits and refresh after changes.

Run `python3 tests/discovery.py ./vena` after building. The synthetic oracle compares sorted logical rows and tokens with independent full rebuilds, exercises a live MCP reader and checks rollback, package separation, redaction and empty manifests. Permission denial is tested as an unprivileged user. Blood unit tests cover the rule matcher.
