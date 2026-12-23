#!/bin/sh
set -eu
unset GIT_INDEX_FILE GIT_DIR GIT_WORK_TREE GIT_COMMON_DIR GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES
mkdir -p .native
fetch() {
    dest=.native/$1
    if [ ! -d "$dest" ]; then
        git clone --quiet --depth 1 --branch "$2" "https://github.com/tree-sitter/$1.git" "$dest"
    fi
    head=$(git -C "$dest" rev-parse HEAD)
    changes=$(git -C "$dest" status --porcelain)
    [ "$head" = "$3" ] && [ -z "$changes" ] || {
        echo "Unexpected source revision or changes in $dest" >&2
        exit 1
    }
}
fetch tree-sitter v0.25.10 da6fe9beb4f7f67beb75914ca8e0d48ae48d6406
fetch tree-sitter-go v0.25.0 1547678a9da59885853f5f5cc8a99cc203fa2e2c
fetch tree-sitter-typescript v0.23.2 f975a621f4e7f532fe322e13c4f79495e0a7b2e7
