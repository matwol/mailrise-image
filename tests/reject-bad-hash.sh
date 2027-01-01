#!/bin/sh
# Use a disposable context and require pip's specific hash failure.
set -eu
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cp -R Dockerfile patches requirements.txt requirements-build.lock "$tmp"
sed -E 's/sha256:[a-f0-9]{64}/sha256:0000000000000000000000000000000000000000000000000000000000000000/g' requirements.lock > "$tmp/requirements.lock"
if "${CONTAINER_ENGINE:-docker}" build --target build "$tmp" > "$tmp/log" 2>&1; then
    echo "Build accepted invalid hashes" >&2
    exit 1
fi
grep -i 'do not match the hashes' "$tmp/log" || { cat "$tmp/log" >&2; exit 1; }
