#!/usr/bin/env bash
# Restore raw files from one of this repo's data Releases, checking SHA-256.
#
# Usage: restore_from_release.sh <tag> <asset>=<path under data/raw> ...
#
# Used where a source cannot be downloaded from a GitHub runner:
# - data-gtfs-idfm-2026-12-01: the live IDFM feed only covers ~30 days, no archive (D30, D61);
# - data-insee-2026-12: Insee blocks or throttles GitHub's servers (D66).
# Files already present (e.g. from the Actions cache) are kept; the download
# scripts then skip them. Needs GH_TOKEN (github.token is enough here).
set -euo pipefail

tag="$1"
shift
raw="${VCL_DATA_DIR:-data}/raw"
workdir="$(mktemp -d)"
gh release download "$tag" --pattern SHA256SUMS.txt --dir "$workdir"

for pair in "$@"; do
  asset="${pair%%=*}"
  dest="$raw/${pair#*=}"
  if [[ -f "$dest" ]]; then
    echo "already present: $dest"
    continue
  fi
  gh release download "$tag" --pattern "$asset" --dir "$workdir"
  # checksum lines are "<sha>  <name>" or "<sha> *<name>"
  expected="$(awk -v a="$asset" '{n = $2; sub(/^\*/, "", n)} n == a {print $1}' "$workdir/SHA256SUMS.txt")"
  actual="$(sha256sum "$workdir/$asset" | cut -d' ' -f1)"
  if [[ -z "$expected" || "$expected" != "$actual" ]]; then
    echo "::error::$tag/$asset: SHA-256 mismatch (expected '${expected}', got $actual)"
    exit 1
  fi
  mkdir -p "$(dirname "$dest")"
  mv "$workdir/$asset" "$dest"
  echo "restored and verified: $dest"
done
