# Logical model and invariants

Proposed, rebuildable cache. One database per canonical worktree root and checkout identity under a user-private cache directory (0700, files 0600). Include canonical Git common directory and worktree gitdir when known. Never use branch name alone. Revalidate identity on every open. Two agents in one checkout share committed generations. Two worktrees never share mutable facts. Later share immutable extraction blobs keyed by bytes, language, grammar and rule version only. Resolve path-dependent facts per worktree.

| Relation | Key and payload |
|---|---|
| meta | instance nonce, schema, generation, manifest digest, config, provider versions, coverage |
| file | root-relative case-preserving path, content digest, language, parse status |
| declaration | ID, file, kind, qualified name, signature, start/end bytes |
| site | file, span, owner, relation, spelling, lookup scope, status |
| lookup | scope and name → dependent sites including misses and wildcard imports |
| edge | site, source ID, target ID, relation, evidence class, provider, reason |
| text (optional) | file, span, body and transactional FTS row |

Index both edge directions by relation, declarations by name and file, sites by file. Use foreign keys. Represent spans as half-open UTF-8 byte ranges. Preserve CRLF. Reject offsets splitting code points. Convert producer coordinates against the matching bytes.

Local IDs encode a versioned tuple of language, module, relative path, lexical owner, kind, name and overload discriminator. Use length-prefixed components and exact comparison. Line shifts preserve identity. Signature changes affecting overloads, moves and renames may create new identities. For indistinguishable locals use snapshot-scoped IDs and mark unstable. Never silently pick a duplicate. Keep SCIP IDs as aliases with producer scope.

## Refresh protocol

1. Serialize refresh per worktree before reading the baseline. Hash eligible bytes in sorted path order, including untracked eligible files. Fingerprint configuration, manifests, aliases, build flags and provider versions. Reuse only when bytes and extraction inputs match. A grammar, scanner, language mapping or rule change forces re-extraction of affected files even when their bytes match. A complete scan still costs I/O.
2. Stage changed facts. Remove deleted and replaced sites, old edges and FTS rows. Compute the union of old and new names, importers, lookup misses and reverse dependencies before deleting evidence. Re-resolve until stable across cycles. Fall back to full resolution for unknown scope, configuration or provider change. PoC may re-resolve all sites.
3. Recheck observed inputs and baseline generation before commit. Retry boundedly on drift, otherwise abort. Publish facts, diagnostics and generation in one transaction. Failure preserves the previous snapshot. For recoverable syntax errors publish partial status without old edges. A no-op keeps its generation. On incompatible schema rebuild separately with a new instance nonce.
4. Readers pin one transaction per request. A snapshot token binds instance, generation and manifest. This guarantees database consistency only. Metadata reads default to **unchecked** against disk. Search, symbol, dependency and context queries require strict checking by default. Batch related queries against one verified manifest within a request. Full hashing is an explicit I/O tradeoff. A future watcher must rescan on event loss. Validate every excerpt from the same buffer used to hash it. Refuse changed excerpts. A strict check rescans the manifest and reports the observation, never continuous freshness. Expire old tokens on publication. Bound busy waits and WAL growth by closing readers promptly.

A later diff compares two explicit manifests, including old edges for removed declarations. Git HEAD alone cannot describe dirty state. Cross-worktree conflict warnings must identify both snapshots and a common base, with uncertainty for renames.
