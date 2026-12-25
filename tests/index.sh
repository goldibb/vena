#!/bin/sh
set -eu
bin=${1:-./vena}
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cp fixtures/go/*.go fixtures/web/* "$tmp/"
db=$tmp/cache.db
refresh() { "$bin" index --db "$db" "$tmp"/*.go "$tmp"/*.ts "$tmp"/*.tsx; }
query() { "$bin" callers "$1" --db "$db"; }
expect() { [ "$1" = "$2" ] || { echo "expected [$1], got [$2]" >&2; exit 1; }; }
expect 'parsed=5 reused=0 removed=0' "$(refresh)"
expect 'parsed=0 reused=5 removed=0' "$(refresh)"
mv "$tmp/handler.go" "$tmp/hidden"
expect "$tmp/handler.go:6 HandleCreate
$tmp/handler.go:9 Retry" "$(query CreateProject)"
mv "$tmp/hidden" "$tmp/handler.go"
expect "$tmp/ProjectForm.tsx:4 ProjectForm
$tmp/api.ts:5 createDemo" "$(query createProject)"
expect "$tmp/App.tsx:4 App" "$(query ProjectForm)"

# Compare every persisted logical row, including stale or unresolved sites.
# file_id is an internal surrogate that a refresh hands out as max + 1, so
# the callers tables compare by the path it names, display included.
snapshot() {
    sqlite3 -readonly "$1" <<'SQL'
.bail on
.mode quote
PRAGMA integrity_check;
SELECT path, display, digest, pkg FROM vena_files ORDER BY path;
SELECT f.path, d.visibility, d.name FROM vena_defs d JOIN vena_files f ON f.file_id = d.file_id ORDER BY f.path, d.name, d.visibility;
SELECT f.path, c.name, c.spec, f.display, c.line_no, c.owner FROM vena_calls c JOIN vena_files f ON f.file_id = c.file_id ORDER BY f.path, c.name, c.spec, f.display, c.line_no, c.owner;
SQL
}
parity() {
    rm -f "$tmp/full.db"
    "$bin" index --db "$tmp/full.db" --full "$tmp"/*.go "$tmp"/*.ts "$tmp"/*.tsx >/dev/null
    snapshot "$db" > "$tmp/inc"
    snapshot "$tmp/full.db" > "$tmp/full"
    expect "'ok'" "$(head -1 "$tmp/inc")"
    diff -u "$tmp/full" "$tmp/inc"
    for name in CreateProject RenameProject createProject ProjectForm App; do
        a=0
        b=0
        query "$name" >"$tmp/cached" 2>"$tmp/cache-log" || a=$?
        "$bin" callers "$name" "$tmp"/*.go "$tmp"/*.ts "$tmp"/*.tsx >"$tmp/direct" 2>"$tmp/direct-log" || b=$?
        expect "$a" "$b"
        [ "$a" = 0 ] || [ "$a" = 3 ]
        diff -u "$tmp/direct" "$tmp/cached"
    done
}
missing() {
    code=0
    query "$1" >"$tmp/out" 2>"$tmp/err" || code=$?
    expect 3 "$code"
    [ ! -s "$tmp/out" ]
}
parity
# Same size and modification time, new definition. Caller is untouched.
cp -p "$tmp/service.go" "$tmp/before"
sed 's/CreateProject/RenameProject/g' "$tmp/before" > "$tmp/service.go"
touch -r "$tmp/before" "$tmp/service.go"
expect 'parsed=1 reused=4 removed=0' "$(refresh)"
missing CreateProject
expect '' "$(query RenameProject)"
parity
cp "$tmp/before" "$tmp/service.go"
expect 'parsed=1 reused=4 removed=0' "$(refresh)"
expect "$tmp/handler.go:6 HandleCreate
$tmp/handler.go:9 Retry" "$(query CreateProject)"
# Unchanged TSX caller loses its target when the TS export becomes private.
sed 's/^export function/function/' fixtures/web/api.ts > "$tmp/api.ts"
expect 'parsed=1 reused=4 removed=0' "$(refresh)"
expect "$tmp/api.ts:5 createDemo" "$(query createProject)"
parity
rm "$tmp/ProjectForm.tsx"
expect 'parsed=0 reused=4 removed=1' "$(refresh)"
missing ProjectForm
parity
cp fixtures/web/ProjectForm.tsx "$tmp/"
expect 'parsed=1 reused=4 removed=0' "$(refresh)"
expect "$tmp/App.tsx:4 App" "$(query ProjectForm)"
# Roll back changes in an earlier file if the last parse fails.
snapshot "$db" > "$tmp/old"
echo 'package projects' > "$tmp/handler.go"
echo 'const Broken = <' > "$tmp/z.tsx"
if refresh >"$tmp/out" 2>"$tmp/err"; then exit 1; fi
grep -q 'z.tsx' "$tmp/err"
snapshot "$db" > "$tmp/after"
diff -u "$tmp/old" "$tmp/after"
rm "$tmp/z.tsx"
expect 'parsed=1 reused=4 removed=0' "$(refresh)"
expect '' "$(query CreateProject)"
parity
# Changing input spelling must never retain two copies of a file.
"$bin" index --db "$tmp/alias.db" "$tmp/service.go" >/dev/null
"$bin" index --db "$tmp/alias.db" "$tmp/./service.go" >/dev/null
expect 1 "$(sqlite3 -readonly "$tmp/alias.db" 'SELECT count(*) FROM vena_defs')"
# Refuse an unrelated database, even if it has similar table names.
sqlite3 "$tmp/unrelated.db" 'CREATE TABLE notes(body TEXT);'
if "$bin" index --db "$tmp/unrelated.db" "$tmp/service.go" >"$tmp/out" 2>"$tmp/err"; then exit 1; fi
expect notes "$(sqlite3 -readonly "$tmp/unrelated.db" 'SELECT name FROM sqlite_master')"
echo 'Persistent index acceptance checks passed'
