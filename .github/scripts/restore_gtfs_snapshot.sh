#!/usr/bin/env bash
# Restore the IDFM GTFS snapshot (2026-12-01) from this repo's Release (D30).
# The live IDFM feed only covers the next ~30 days and is not archived, so a
# fresh runner cannot re-download the timetable the commute matrix was built
# on: download_gtfs.py then skips the restored file and checks the reference day.
# Needs GH_TOKEN (the workflow's github.token is enough for a public repo).
set -euo pipefail

TAG="data-gtfs-idfm-2026-12-01"
ASSET="IDFM-gtfs_2026-12-01.zip"
DEST="${VCL_DATA_DIR:-data}/raw/gtfs/IDFM-gtfs.zip"

if [[ -f "$DEST" ]]; then
  echo "GTFS snapshot already present: $DEST"
  exit 0
fi
workdir="$(mktemp -d)"
gh release download "$TAG" --pattern "$ASSET" --pattern SHA256SUMS.txt --dir "$workdir"
(cd "$workdir" && sha256sum --check SHA256SUMS.txt)
mkdir -p "$(dirname "$DEST")"
mv "$workdir/$ASSET" "$DEST"
echo "GTFS snapshot restored and verified: $DEST"
