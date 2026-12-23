#!/bin/sh
set -eu
bin=${1:-./vena}
root=fixtures/web
expected='fixtures/web/ProjectForm.tsx:4 ProjectForm
fixtures/web/api.ts:5 createDemo'
check() {
    want=$1
    shift
    got=$("$bin" callers "$@")
    [ "$got" = "$want" ] || { printf 'Expected [%s], got [%s]\n' "$want" "$got" >&2; exit 1; }
}
check "$expected" createProject "$root"/*.ts "$root"/*.tsx
check "$expected" createProject "$root/ProjectForm.tsx" "$root/api.ts"
check "$root/App.tsx:4 App" ProjectForm "$root"/*.tsx
check "$expected" createProject fixtures/go/*.go "$root"/*.ts "$root"/*.tsx
check 'fixtures/go/handler.go:6 HandleCreate
fixtures/go/handler.go:9 Retry' CreateProject fixtures/go/*.go "$root"/*.ts "$root"/*.tsx
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir "$tmp/ui"
echo 'export function save() {}' > "$tmp/api.ts"
echo 'export const other = 1;' > "$tmp/other.ts"
cat > "$tmp/ui/client.tsx" <<'TSX'
export function Submit() {
  // run()
  const text = "run()";
  return <button onClick={() => run()}>{text}</button>;
}
import { save as run } from "../api";
TSX
check "$tmp/ui/client.tsx:4 Submit" save "$tmp/api.ts" "$tmp/ui/client.tsx"
for clause in 'import { save as run } from "./other";' 'import type { save as run } from "./api";' 'import { type save as run } from "./api";' 'import { save as run } from "api";'; do
    printf '%s\nfunction Wrong() { run(); service.save(); }\n' "$clause" > "$tmp/wrong.ts"
    check '' save "$tmp/api.ts" "$tmp/wrong.ts" "$tmp/other.ts"
done
echo 'function save() {}' > "$tmp/api.ts"
check '' save "$tmp/api.ts" "$tmp/ui/client.tsx"
expect_error() {
    code=0
    "$bin" callers save "$@" >"$tmp/out" 2>"$tmp/err" || code=$?
    [ "$code" = 1 ] && [ ! -s "$tmp/out" ] && [ -s "$tmp/err" ] || exit 1
}
echo 'export const Bad = () => <div>' > "$tmp/bad.tsx"
expect_error "$tmp/api.ts" "$tmp/bad.tsx"
echo 'export const Good = () => <div />;' > "$tmp/jsx.ts"
expect_error "$tmp/api.ts" "$tmp/jsx.ts"
echo 'export function save() {}' > "$tmp/api.ts"
cat > "$tmp/shadow.ts" <<'TS'
import { save } from "./api";
function Hidden(save: () => void) { save(); }
function Actual() { save(); }
TS
check "$tmp/shadow.ts:3 Actual" save "$tmp/api.ts" "$tmp/shadow.ts"
echo 'export function save() {}' > "$tmp/api.ts"
cat > "$tmp/nested.ts" <<'TS'
declare module "foo" {
  import { save } from "./api";
}
export function Wrong() { save(); }
TS
check '' save "$tmp/api.ts" "$tmp/nested.ts"
cat > "$tmp/method.ts" <<'TS'
import { save } from "./api";
export function Outer() {
  class C {
    method(save: () => void) { save(); }
  }
}
TS
check '' save "$tmp/api.ts" "$tmp/method.ts"
cat > "$tmp/nestedfn.ts" <<'TS'
import { save } from "./api";
export function Outer() {
  function save() { save(); }
}
TS
check '' save "$tmp/api.ts" "$tmp/nestedfn.ts"
cat > "$tmp/rest.ts" <<'TS'
import { save } from "./api";
function Hidden(...save: string[]) { save(); }
const g = (...save: string[]) => save();
function Actual() { save(); }
TS
check "$tmp/rest.ts:4 Actual" save "$tmp/api.ts" "$tmp/rest.ts"
cat > "$tmp/keepscope.ts" <<'TS'
import { save } from "./api";
export function Outer() {
  function helper() {}
  save();
}
TS
check "$tmp/keepscope.ts:4 Outer" save "$tmp/api.ts" "$tmp/keepscope.ts"
echo 'Web callers acceptance checks passed'
