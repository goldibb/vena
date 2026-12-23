#!/bin/sh
set -eu
cd "$(dirname "$0")"
mkdir -p .work
cd .work
export BLOOD_DB="$PWD/.store"
blood="$HOME/.cache/vena-poc/bin/blood"
version=$("$blood" --version)
echo "$version"
case "$version" in "blood 0.0.19 "*) ;; *) exit 1 ;; esac
sh ../../../native/prepare.sh
cp ../oracle.blood.in oracle_tests.blood
cp ../package.blood.in package.blood
cp ../probe.blood.in probe.blood
cp ../bridge.c .
if [ "${1:-}" = "--missing-language" ]; then
    sed "/\.native\/blood\/src/d" ../package.blood.in > package.blood
    exec "$blood" test
fi
sh ../grammar.sh
"$blood" test
"$blood" check
"$blood" lint
"$blood" build probe.main -o ./probe
file ./probe
lipo -verify_arch arm64 ./probe
otool -L ./probe
./probe
