#!/bin/sh
set -eu
unset GIT_INDEX_FILE GIT_DIR GIT_WORK_TREE GIT_COMMON_DIR GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES
pin=53868306130cb4039580b2d12bf9d57684f93ab8
if [ ! -d .native/blood ]; then
    git clone -q --no-checkout https://github.com/anomalyco/tree-sitter-blood.git .native/blood
    git -C .native/blood checkout -q --detach "$pin"
fi
cd .native/blood
test "$(git rev-parse HEAD)" = "$pin"
changes=$(git status --porcelain)
test -z "$changes"
# Grammar and scanner digests from Blood v0.0.19 editors/tree-sitter.
shasum -a 256 -c <<'SUMS'
bab0fbf1c46e19cad5e2f18588ee0cd6071f73b98b110fb43ad7cbdcbf41ba1a  grammar.js
5a9f8a20f6c41bb36380d03a175ca1c5d92e6e1a74e4da47ddfd1d2a3eb5c054  src/scanner.c
c334a62616b50f25513569ee4f4c17a46d62a5b19cec4b4b37934076c1586382  src/parser.c
SUMS
