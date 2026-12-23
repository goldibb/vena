#!/bin/sh
set -eu
bin=${1:-./vena}
root=fixtures/go
actual=$("$bin" callers CreateProject "$root/service.go" "$root/handler.go")
expected='fixtures/go/handler.go:6 HandleCreate
fixtures/go/handler.go:9 Retry'
[ "$actual" = "$expected" ] || { echo "unexpected: $actual"; exit 1; }
[ "$("$bin" callers CreateProject "$root/handler.go" "$root/service.go")" = "$expected" ]
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
expect_failure() {
    want=$1
    shift
    code=0
    "$bin" callers CreateProject "$@" >"$tmp/out" 2>"$tmp/err" || code=$?
    [ "$code" = "$want" ] && [ ! -s "$tmp/out" ] && [ -s "$tmp/err" ] || {
        echo "expected exit $want, got $code" >&2
        exit 1
    }
}
cp "$root"/*.go "$tmp/"
root=$tmp
sed 's/CreateProject/Renamed/' "$root/service.go" > "$tmp/renamed.go"
expect_failure 3 "$tmp/renamed.go" "$root/handler.go"
[ -z "$("$bin" callers Renamed "$tmp/renamed.go" "$root/handler.go")" ]
expect_failure 2 "$root/service.go" "$root/service.go"
cp "$root/service.go" "$tmp/duplicate.go"
expect_failure 3 "$root/service.go" "$tmp/duplicate.go"
printf 'package other\n' > "$tmp/mixed.go"
expect_failure 1 "$root/service.go" "$tmp/mixed.go"
cat > "$tmp/commented.go" <<'GO'
package /* note */ p
func CreateProject() {}
GO
cat > "$tmp/plain.go" <<'GO'
package p
func Caller() { CreateProject() }
GO
[ "$("$bin" callers CreateProject "$tmp/commented.go" "$tmp/plain.go")" = "$tmp/plain.go:2 Caller" ]
cat > "$tmp/commented-a.go" <<'GO'
package /* same */ alpha
func CreateProject() {}
GO
cat > "$tmp/commented-b.go" <<'GO'
package /* same */ beta
func Beta() { CreateProject() }
GO
expect_failure 1 "$tmp/commented-a.go" "$tmp/commented-b.go"
printf 'package projects\nfunc Incomplete(\n' > "$tmp/bad.go"
expect_failure 1 "$root/service.go" "$tmp/bad.go"
expect_failure 1 "$tmp/missing.go"
cat > "$tmp/extra.go" <<'GO'
package projects
func Example() {
    service.CreateProject()
    _ = func() { CreateProject() }
    _ = "🚀"; CreateProject()
}
GO
[ "$("$bin" callers CreateProject "$root/service.go" "$tmp/extra.go")" = "$tmp/extra.go:5 Example" ]
cat > "$tmp/shadow.go" <<'GO'
package projects
func Shadow(CreateProject func()) { CreateProject() }
func Actual() { CreateProject() }
GO
[ "$("$bin" callers CreateProject "$root/service.go" "$tmp/shadow.go")" = "$tmp/shadow.go:3 Actual" ]
echo 'Go callers acceptance checks passed'
