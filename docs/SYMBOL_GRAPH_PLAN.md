# Symbol graph plan

**Wrong answer to prevent.** After adding `api.tsx`, a cached graph still lists
`client.ts:2 run` as a caller of `api.ts#save`. The client did not change.
Start with `api.ts` containing `export function save() {}` and this exact
`client.ts` (UTF-8, LF, no BOM).

```ts
import { save as put } from "./api"
export function run() { put() }
```

**Expected result.** Initially the identifier `put` at bytes [60,63) yields
one syntax-based call from `run` to `api.ts#save` via the named import.
Add `api.tsx` containing only `export function other() {}`. A strict Discovery
read before refresh reports `STALE_INDEX`. After refresh, the module lookup
has two alternatives, even though only one exports `save`. Return zero bound
callers for that ID and retain the site as `ambiguous/module` with both paths.
Removing the sibling restores one call without reparsing the client. As a
control, an explicit import from `"./api.ts"` keeps one call throughout.
This is a failing acceptance case for a graph that reuses edges by caller
digest alone. It is a design example, not a reported failure of the probe.

## What exists

The baseline includes diagnostics at `ab34d3d` and [Discovery](DISCOVERY.md) at `eec044c`. Follow the [logical model](DATA_MODEL.md),
[storage decision](decisions/0002-storage.md) and
[evidence decision](decisions/0003-evidence.md).

- [Graph](../main.blood) holds per-scan definitions and call candidates.
  [Web extraction](../web.blood) maps aliases to imported names. The
  [v3 store](../storage.blood) saves path, digest, package, definition
  visibility and candidate name, specifier, display path, line and owner.
  It resolves against the manifest at query time. It lacks declaration
  spans, persistent target IDs, standalone imports and a call/JSX distinction
  in stored rows. A name must select one definition across all inputs.
- [Cached CLI `callers` reads](INDEX_PROBE.md) are unchecked. [MCP](MCP.md) verifies
  listed files before comparing content tokens. It cannot detect additions
  outside that list. Reverting content can restore a token. The scoped
  [publisher](CONCURRENCY_PROBE.md) uses canonical cwd and staged replacement.
  Manual `--db` isolation belongs to its caller.
- Discovery snapshot `eec044c` has private `discover(mut data)` in `discovery.blood`. Its
  `Manifest` contains `sources` keyed by relative path and a byte count.
  Skip counts live in metrics. Storage builds absolute keys, hashes inputs
  and marks `vena-discovery-v1`. Discovery replaces scoped membership, even
  with zero files. Strict MCP rescans it. Same-directory Go package checks
  allow multiple directories. These are observations of that revision only.

## Proposed handoff

The integration owner adapts either input mode to one immutable observation
per refresh. No new public Discovery API is assumed.

| Producer | Required value and responsibility |
|---|---|
| Workspace and publisher | Under the writer lock supply verified canonical root, checkout identity, input mode and baseline instance/generation. Reject a mismatched root before reuse. |
| Discovery | Supply the complete eligible map or fail the scan. Own safe reads, ignore rules, limits, untracked membership and aggregate skip reasons. Never pass excluded paths or bytes to resolution. |
| Explicit input adapter | Preserve the complete nonempty list contract and display spelling separately. Omission removes membership. Strict verification covers only listed paths. Keep unscoped manual databases on the probe path until root binding is agreed. |
| Integration | Sort case-preserving root-relative paths by UTF-8 bytes with slash separators. Reject duplicate keys, escapes and unsafe normalization. Pair each with language, content digest and the exact buffer hashed. Derive a manifest digest from framed mode, paths, languages and digests. Supply versioned policy and resolution inputs separately. |
| Blood extraction and resolution | Read only those buffers and membership keys. Never open an import target, invoke a project tool or infer an excluded file's existence. Return file facts, coverage and derived decisions to storage. |

The digest, checkout identity, fingerprints and generation above are proposed
adapter or storage outputs. Discovery need not hash twice or own graph IDs.
Retain existing scan limits. An unreadable subtree or exhausted limit aborts
refresh. A completed empty scan removes all facts. Ignore edits preserving
effective membership need no graph update unless the policy version changes.
A mode switch replaces membership and invalidates the snapshot even for
identical paths. Keep legacy display-sensitive tokens separate.

## Facts and identity

Use the following logical records within one published instance. Examples
such as `api.ts#save` are labels only.

- **Symbol** has a local key formed from a version tag, language, module,
  relative file, lexical owner chain, kind, exact name and overload
  discriminator. Encode each component as UTF-8 preceded by its unsigned
  32-bit big-endian byte length. Frame nested sequences with a count.
  Use exact tuple equality even if a digest accelerates lookup. Go module
  scope here means directory plus declared package, web means file module.
  Keep build selection in resolution inputs. Use an empty discriminator for
  ordinary functions. Never use row order, line, absolute path or body hash.
  Line shifts and body edits preserve keys. Moves, renames and changes to
  overload identity can replace them. Indistinguishable declarations get
  separate unstable occurrence handles valid only in that snapshot.
  No first-match tie break. Bind external handles to checkout and ID version.
- **Declaration** records symbol, file, kind, visibility, signature descriptor,
  name span and full extent. A **definition** is a declaration with an
  implementation span. A prototype alone supplies no executable target.
  Initially accept a single body per supported function or web callable
  initializer. Preserve overloads as unsupported until grouping is proven.
- **Site** records file, exact identifier span, enclosing symbol or module,
  lexical scope, spelling and role. Its snapshot key is file, span and role.
  Distinguish direct call, JSX tag, value read, type use and import binding.
  A call contributes once to references. A declaration name is never a use.
  Keep callback attribution to an enclosing function explicitly marked.
- **Import** records module owner, specifier and span, imported and local
  names with spans, binding scope and type/value space, even when unused.
  Resolve module membership before export visibility. Record module and
  binding decisions separately. A bound import connects the module to the
  exported symbol via its binding site. It cannot imply a call.
- **Lookup** records every consulted scope/name/space or module path and
  dependent site, including absent files, missing exports and shadow checks.
  For extensionless paths retain both suffix probes even on a unique hit.
  Keep alternatives as typed module or symbol keys.
- **Decision** stores one outcome per site and relation with reason, provider,
  rule version, file digest and links to supporting occurrences and lookups.
  Only a bound decision produces an **edge** from owner to target keyed by
  site, relation and endpoints. Retain multiple evidence records without
  multiplying hits. Use module nodes for file-level sources and module targets.

All spans are half-open UTF-8 byte ranges against the recorded file digest.
Preserve CRLF. Reject reversed, out-of-bounds or split-code-point offsets.
Derive one-based lines while the buffer is available. The current native
records need extension for omitted roles, scopes and spans. Never reconstruct
a byte position from a stored line.

## Resolution and uncertainty

| Outcome | Rule and query consequence |
|---|---|
| Bound | One visible target under a supported scope rule. Show syntax evidence and binding chain. This makes no claim about runtime dispatch. |
| Ambiguous | Multiple viable modules or declarations. Keep sorted alternatives at the failing lookup step, with no bound edge. |
| Missing | Supported lookup found no eligible member or export. Retain the miss so additions can resolve it. |
| Unsupported | A construct, shadow boundary, build profile or dispatch rule cannot be decided safely. Record the reason when observable. |
| Excluded | A scope or namespace rule excludes this candidate, e.g. a parameter hides an import or a type binding cannot supply a value. Keep the exclusion separate from a positive edge. |

Apply exclusions per candidate. If no candidate survives because of a proven
shadow, record the exclusion for that lookup. A call through the parameter
itself remains unsupported. Propagate a failed import decision to dependent
uses. Unknown scope blocks binding. Track skipped syntax as coverage gaps
where the adapter cannot emit individual sites. Never count invisible sites
as observed misses. Keep semantic evidence reserved for a future validated
provider. A name match alone cannot upgrade evidence.

Start with [Go](GO_PROBE.md) bare calls within one directory and package.
Require a proven unshadowed lexical path. Flag conditional files as unsupported
where selection can affect the answer until a build profile exists.
For [TS/TSX](WEB_PROBE.md), start with file-local functions and inline named
exports via relative named imports. Prefer an exact member, otherwise require
one of the two supported suffixes. Keep package, directory, barrel and dynamic
resolution unsupported. JSX is a reference. Defer general value reads until
the extractor can distinguish declaration, type and value positions.

## Publication and invalidation

1. Keep direct bsqlite with bound parameters and the existing external private
   cache (directory 0700, files 0600). Use one database per canonical root
   with verified checkout identity on every open. Include worktree gitdir
   and common directory when safely known. Never key by branch or HEAD.
   Reject identity drift, including a copied database from another root.
   No shared mutable resolution or fallback to another checkout.
2. Stage under the existing persistent writer lock. Store metadata, files,
   symbols, declarations, sites, imports, lookups, decisions, alternatives,
   evidence and edges in the same image. Index exact names and files,
   lookup keys to sites, and both edge directions by relation and site.
   Require foreign keys and test enforcement on the pinned engine. Verify
   no dangling endpoints before publication. Keep source bodies out of storage.
3. Give the graph a distinct format marker and schema version. Reject older
   readers via format checks. Rebuild recognized legacy or incompatible
   caches into a separate fresh image with a new instance nonce using the
   complete inputs. Never reinterpret v3 lines as graph facts or overwrite
   unknown databases. Version ID encoding, manifest policy, grammar, scanner,
   extractor, resolver and provider/configuration independently.
4. Hash every eligible buffer. Reuse extraction only for matching bytes,
   language and extraction inputs. Replace changed file facts and prune
   deletions. Re-extract affected languages on grammar or scanner changes.
   **Resolve every site again initially**, including reused files and misses.
   A resolver-only change can reuse extraction. Rebuild on ID format changes.
   If a mode or configuration change has unknown effects, rebuild fully.
5. Later, before pruning, union old and new names, paths, exports, scopes,
   importers, misses and reverse dependencies. Invalidate affected decisions
   transitively, including wildcard dependents. Process cycles to a fixed
   point with a bounded worklist. Fall back to full resolution on uncertainty
   or exhaustion. Never publish an incomplete traversal as definitive.
6. Recheck baseline and inputs before publication. Abort on drift, parse
   failure, invalid spans, capacity failure or failed validation. Keep the
   old snapshot intact. Defer partial syntax publication in [the model](DATA_MODEL.md)
   until it can remove obsolete edges and expose incomplete coverage.
   Commit facts, coverage and metadata together in the staged transaction.
   Close, sync and rename as in the probe. No WAL or power-loss claim.
7. Pin one reader transaction per request. Retry the whole read on contention
   within the existing limit, discarding earlier counts. Bind a new version
   of the graph token to checkout, instance nonce, generation, manifest and
   fingerprints. Preserve generation on a true no-op. A changed publication
   advances it, so reverting bytes cannot revive a previous graph token.
   Old readers may finish on the pinned image. New requests reject old
   tokens. Introduce this contract separately from the current MCP token.

## Query boundary

Proposed internal operations follow the [CLI design](CLI.md). Keep the
single probe tool and ordinary output unchanged until a transport decision.

- Search names exactly, then by prefix. Return symbol IDs, qualified labels,
  kind and declaration locations. Symbol lookup returns declaration and
  implementation spans separately. A missing exact selector is
  `TARGET_NOT_FOUND`. Multiple matches yield `AMBIGUOUS_TARGET` and sorted
  choices. An ID selects one symbol even with duplicate names elsewhere.
- References return bound uses with role filters, including imports and JSX.
  Callers select only incoming direct calls. Dependencies select outgoing
  edges by relation. A site explanation returns the evidence chain or failed
  lookup and alternatives. For a symbol query, match gaps by scope,
  module alternatives and requested export name. Label these as possible
  uses only. A missing module with no known target remains discoverable by
  site or lookup key. Never count gaps as incoming edges. A known target with zero hits
  is a successful empty result within stated coverage. Defer multi-hop impact.
- Return token, verification state, coverage, ordered sites and omissions.
  Sort sites by relative path bytes, start, end, relation and target key.
  Default to 20 results, cap at 100 and enforce a serialized byte limit.
  Report truncation explicitly. Preserve current MCP refusal above 100 sites
  or 60,000 data bytes. Verify dependency queries strictly by default, using
  the stored mode. Check manifest drift before token mismatch, then resolve
  the selector. An unchecked read must say so. A check describes one scan.
- Keep [diagnostics](DIAGNOSTICS.md) compatible. Current candidates count
  only after unique selection and alias mapping. On complete success they
  equal results plus excluded, unsupported import and unresolved import
  counts. Graph outcomes have a different denominator. Give them a separate
  versioned breakdown by observed site role and outcome. Count each site once
  per role, independent of alternatives. Keep traces aggregate, optional and
  free of paths, spellings, IDs, tokens, source and raw errors.

## Delivery and acceptance

Assign one owner per file set. Each starts with a failing
hand-labeled case from the table before changing the producer.

1. Integration owns the observation adapter and mode checks. Freeze Discovery
   membership and the explicit control (A, F). No graph schema yet.
2. Language owners supply checked declaration, binding and use records.
   Resolution owns in-memory IDs and decisions. Start with Go (B, C), then
   web (A, D, E). Verify both directions before persistence.
3. Storage owns staged graph publication with full re-resolution (F–I).
   Require reopen and fresh rebuild parity before selective invalidation.
4. Query owner exposes bounded reads and explanations internally (J).
   Agree on versioned transport compatibility before exposing new commands
   or changing caller semantics.

| Case | Synthetic change | Required result and negative control |
|---|---|---|
| A | Opening example, then remove both modules and restore only `api.ts` | Call counts 1 → 0 → 1 → 0 → 1 across the opening sequence and extension. Distinguish ambiguity from missing. Exact suffix control stays bound while that file exists. |
| B | `a/f.go` defines `F` in package p. `a/g.go` defines `G` calling `F()` twice on one line. Add identical `b/f.go`. | Two distinct sites from G to a/F, none to b/F. Name selection ambiguous. Inserting a blank line shifts both spans by one byte and preserves stable IDs. Renaming F to H replaces its ID and leaves two misses in a. |
| C | In a separate Go fixture add `func G(F func()) { F() }` beside package function F. Replace the parameter with a local function variable F. | Neither case binds the package function. Require shadow evidence or an explicit unsupported scope. A plain unshadowed G binds once. A selector `x.F()` adds no bare call. |
| D | Export Card from `card.tsx`. Import it as C in `view.tsx` and render `<C />` once. | One import binding and one JSX reference to Card, zero direct calls. Replacing JSX with `C()` gives one call. A type-only import gives no value edge. |
| E | In the opening fixture remove only the export modifier, restore it, then change the specifier to a package name. | Missing export → bound → unsupported package. No fallback to a local spelling in another file. Restoring export reparses only the provider. |
| F | Ignore the sibling in A, unignore it, then exclude all source. Switch to an explicit list of the original pair. | Discovery yields one call, ambiguity, then zero files and zero facts. Explicit mode yields one call. An ignored sibling or symlink never becomes an alternative. An unreadable rules file aborts publication. |
| G | Change `save` to `send` with size and mtime preserved. Revert, repeat unchanged, then bump only resolver version. | Miss, restored call with new graph token, unchanged token on no-op, then new token with zero reparses. A grammar bump forces affected reparses. A legacy image requires rebuild. |
| H | Two roots at one HEAD, sibling present only in B. Hold a reader in A and terminate A's writer before rename. | A retains one call and its token, B remains ambiguous. A copied B image fails identity checks. A successful retry exposes only complete old or new pairs. |
| I | Prefix the client with `//😀` followed by CRLF, retaining the original LF lines. Inject a split emoji offset, then a parse error in separate refreshes. | Valid call moves to [68,71), line 3. Each invalid refresh preserves the valid snapshot. A strict read of changed malformed bytes reports stale, never a fresh old call. |
| J | Two same-line calls, limit one, then 101 sites. Send an old token with changed disk, then again after refresh. | First site and explicit truncation in the graph query. Existing MCP refuses 101 hits. Disk drift yields `STALE_INDEX`. After refresh the old token yields `STALE_CONTEXT`. No candidate lookup on either failure. |

For every published state compare sorted logical facts and query results
against both the independent labels and a clean rebuild. Normalize instance,
generation, unstable handles and timing only for parity. Assert token and
isolation behavior separately. Repeat with reversed enumeration and after
reopen. Apply [testing gates](TESTING.md) to the approved slices. Give
independent reviewers the same frozen revision and evidence separately.

Open decisions are whether to require a verified root for manual graph
databases, how to expose the new token and JSX distinction to existing
clients, and which explicit Go build profile to support first. Until resolved,
prefer scoped graph storage, unchanged probe behavior and conservative gaps.
