#!/bin/sh
set -eu
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export REAL_GIT=$(command -v git)
cat > "$tmp/git" <<'STUB'
#!/bin/sh
set -eu
if [ "$3" = status ] && [ "${FAIL_STATUS:-}" = yes ]; then exit 128; fi
if [ -n "${GIT_INDEX_FILE:-}" ]; then exit 129; fi
exec "$REAL_GIT" "$@"
STUB
chmod +x "$tmp/git"
export PATH="$tmp:$PATH"
if FAIL_STATUS=yes sh native/prepare.sh; then
    echo 'accepted failed git status' >&2
    exit 1
fi
GIT_INDEX_FILE="$tmp/not-a-child-index" sh native/prepare.sh
echo 'Dependency preparation checks passed'
