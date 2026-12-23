#!/bin/sh
set -eu
bin=${1:-./vena}
root=$PWD
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

expect_output() {
    want=$1
    shift
    got=$("$@")
    [ "$got" = "$want" ] || {
        printf 'expected [%s], got [%s]\n' "$want" "$got" >&2
        exit 1
    }
}

expect_usage() {
    want=$1
    shift
    code=0
    "$@" >"$tmp/out" 2>"$tmp/err" || code=$?
    [ "$code" = "$want" ] && [ ! -s "$tmp/out" ] && [ -s "$tmp/err" ] || {
        printf 'expected exit %s, empty stdout and nonempty stderr; got exit %s\n' "$want" "$code" >&2
        exit 1
    }
}

# Module resolution must use the same absolute keys for mixed input spellings.
expect_output 'fixtures/web/App.tsx:4 App' \
    "$bin" callers ProjectForm fixtures/web/App.tsx "$root/fixtures/web/ProjectForm.tsx"
expect_output "$root/fixtures/web/App.tsx:4 App" \
    "$bin" callers ProjectForm "$root/fixtures/web/App.tsx" fixtures/web/ProjectForm.tsx

# The formatted evidence retains the display spelling of each input.
db=$tmp/mixed.db
expect_output 'parsed=2 reused=0 removed=0' \
    "$bin" index --db "$db" fixtures/web/App.tsx "$root/fixtures/web/ProjectForm.tsx"
expect_output 'fixtures/web/App.tsx:4 App' \
    "$bin" callers ProjectForm --db "$db"
expect_output 'parsed=0 reused=2 removed=0' \
    "$bin" index --db "$db" "$root/fixtures/web/App.tsx" fixtures/web/ProjectForm.tsx
expect_output "$root/fixtures/web/App.tsx:4 App" \
    "$bin" callers ProjectForm --db "$db"

# Aliases of one file are duplicates, not two definitions or two index rows.
expect_usage 2 "$bin" callers createProject fixtures/web/api.ts "$root/fixtures/web/api.ts"
expect_usage 2 "$bin" index --db "$tmp/duplicate.db" fixtures/web/api.ts "$root/fixtures/web/api.ts"

# Every malformed invocation is a diagnosed usage error.
expect_usage 2 "$bin" index --db "$tmp/no-files.db" --full
expect_usage 2 "$bin" callers createProject --db
expect_usage 2 "$bin" callers createProject --db "$tmp/mixed.db" extra

echo 'Path and CLI acceptance checks passed'
