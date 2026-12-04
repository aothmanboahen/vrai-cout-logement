#!/usr/bin/env bash
# Raw files a GitHub runner cannot download, restored from this repo's data
# Releases (SHA-256 checked). Used by ci/docs (sample) and refresh (full IDF).
set -euo pipefail
here="$(dirname "$0")"

# The live IDFM feed only covers ~30 days and has no archive (D30, D61).
bash "$here/restore_from_release.sh" data-gtfs-idfm-2026-12-01 \
  IDFM-gtfs_2026-12-01.zip=gtfs/IDFM-gtfs.zip

# Insee blocks or throttles GitHub's servers; Licence Ouverte 2.0 (D66).
bash "$here/restore_from_release.sh" data-insee-2026-12 \
  v_commune_2026.csv=insee/v_commune_2026.csv \
  DS_FILOSOFI_CC_2023_CSV_FR.zip=insee/DS_FILOSOFI_CC_2023_CSV_FR.zip \
  DS_RP_TD_LOGEMENT_CARACT_PRINC_2023_CSV_FR.zip=insee/DS_RP_TD_LOGEMENT_CARACT_PRINC_2023_CSV_FR.zip \
  Filosofi2021_carreaux_200m_csv.zip=insee_grid/Filosofi2021_carreaux_200m_csv.zip
