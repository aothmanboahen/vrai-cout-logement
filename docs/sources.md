# Data sources

Every source below was checked against the live publisher on **2026-12-01**: URL, format, columns, licence. Each source has its own download script, `ingestion/download_<source>.py`, which saves to `data/raw/<source>/`. `ingestion/load_raw.py` then rebuilds `data/dvf.duckdb`. `uv run pytest -m network` checks again that every URL is live and that the DPE columns we use still exist.

Each file's exact version is recorded at download time in `data/raw/_manifest.json`: URL, size, SHA-256, server `Last-Modified`, and download time (UTC).

| Dataset | Publisher | Version used | Licence | Raw table(s) |
|---|---|---|---|---|
| Geo-DVF (property sales) | Etalab / DGFiP | October 2026 delivery, Jul 2021 – Jun 2026 | Licence Ouverte 2.0 | `raw.dvf_mutations` |
| DPE logements existants (energy labels) | ADEME | API dataset `meg-83tjwtg8dyz4vv7h1dqe`, updated 2026-10-29 | Licence Ouverte 2.0 | `raw.dpe_logements` |
| BDNB (national building database) | CSTB | millésime 2026-02.b (2026-10-05) | Licence Ouverte 2.0 | `raw.bdnb_*` (9 tables) |
| Clay shrink-swell exposure | Géorisques (BRGM) | `ExpoArgile_Fxx_L93`, file dated 2021-06-16 | Licence Ouverte 2.0 (see open questions) | `raw.georisques_argiles` |
| Flood-prone areas (TRI) | Géorisques | Directive Inondation 2020 | Licence Ouverte 2.0 (see open questions) | `raw.georisques_tri` |
| Code officiel géographique | Insee | COG 2026 | Licence Ouverte 2.0 | `raw.insee_cog_communes` |
| Filosofi (income) | Insee | 2023 (`DS_FILOSOFI_CC`) | Licence Ouverte 2.0 | `raw.insee_filosofi`, `_metadata` |
| Census housing | Insee | RP 2023 (`DS_RP_TD_LOGEMENT_CARACT_PRINC`) | Licence Ouverte 2.0 | `raw.insee_rp_logement`, `_metadata` |
| Public-transport timetables (GTFS) | Île-de-France Mobilités | snapshot 2026-12-01 (feed 2026-11-28 → 2026-12-30) | Licence Mobilité | `raw.gtfs_*` (6 files) |
| Commune boundaries (added 2026-12-02) | IGN | ADMIN EXPRESS COG 2026, via WFS | Licence Ouverte 2.0 | `raw.admin_express_communes`, `raw.admin_express_arrondissements` |
| Street network | OpenStreetMap via Geofabrik | `ile-de-france-latest.osm.pbf` of 2026-11-30 | ODbL 1.0 | file only (used by r5py) |

## How the sources differ from the original brief

### Geo-DVF: national files, not per-département files
Since the 2026-10-20 delivery, Etalab publishes **one national CSV per year** on data.gouv.fr. The old `files.data.gouv.fr/geo-dvf/latest/csv/{year}/departements/{dep}.csv.gz` tree is labelled "[ARCHIVE] … suppression au 31/11/2026" (a date that does not exist). We download the national files (~75–110 MB gzipped each) and keep only the 8 IDF départements at load time.

- Coverage is a 5-year rolling window: **2021 S2, 2022–2025, 2026 S1**. Line 14 Sud opened in June 2024, which leaves about 3 years before and 2 years after for the study.
- Each half-yearly delivery reprocesses all 5 years, and `id_mutation` is not stable between deliveries. URLs are pinned to the October 2026 delivery so results stay reproducible.
- **Backup:** the 6 files are kept in a **private** repo (`vrai-cout-logement-data`, release `data-dvf-2026-10`, with SHA-256 checksums), because Etalab's next delivery will replace them and DVF must not be republished publicly. To restore, put the files in `data/raw/dvf/`.
- New in October 2026: `ancien_code_commune` / `ancien_id_parcelle` when a commune or parcel code changed.

### ADEME DPE: API only
ADEME no longer offers a bulk file for the post-July-2021 DPE dataset (`dataFiles` is empty in its metadata). We page through the data-fair API: CSV pages of 10,000 rows, filtered on `code_departement_ban`, following the `Link: rel=next` cursor. That is about 345 calls for IDF. Before pulling, the API announced **3,416,360 rows for IDF** (75: 869,129 · 77: 282,958 · 78: 347,061 · 91: 306,024 · 92: 506,005 · 93: 421,339 · 94: 410,135 · 95: 273,709). The pull fails if the row count we write differs from that total.

We request 39 of the 231 columns (list in `DPE_FIELDS`). This is a projection: values are not modified. Coordinates (`coordonnee_cartographique_*_ban`) are **Lambert-93 (EPSG:2154)**, not WGS-84. `id_rnb` (national building ID) links a DPE to BDNB buildings.

### BDNB: per-département zips, which also contain DPE and risk tables
`https://open-data.s3.fr-par.scw.cloud/bdnb_millesime_2026-02-b/millesime_2026-02-b_dep{NN}/open_data_millesime_2026-02-b_dep{NN}_csv.zip` (275 MB for Paris). The France export is 40 GB, which we don't need. Each zip has ~60 tables; we keep 9. Two of them overlap other sources, and we keep both sides on purpose (decision D16):
- `dpe_logement`: BDNB's compilation of DPEs (2012 and 2021 methods), linked to buildings. We use it to cross-check ADEME.
- `batiment_groupe_risques`: per-building Géorisques hazards (`alea_argile`, `alea_debordement`, `alea_ruissellement`, `alea_submersion_marine`, `alea_radon`, `alea_sismique`).

### Géorisques
- **Clay**: the national zip contains the **exposure** map `ExpoArgile_Fxx_L93` (823 MB shapefile). We read only the features that intersect an IDF bounding box (`IDF_BBOX_L93` in `ingestion/config.py`); exact clipping to communes happens later in dbt.
- **Floods**: `tri_2020_sig_di_{NN}.zip` is numbered by **département** (`di_11` is Aude/Narbonne, not Île-de-France). The IDF zips contain TRI *Métropole francilienne* (all 8 départements) and TRI *Meaux* (77), with identical copies across départements. TRI maps **only cover designated TRI areas**. Elsewhere, the BDNB per-building `alea_debordement` is the only flood signal. We load the `inondable` layers: `01_01for` (high probability), `01_02moy` (medium), `01_04fai` (low / extreme).

### Insee: Melodi files (no API key)
Insee's Melodi catalogue (`https://api.insee.fr/melodi/catalog/all`) serves whole datasets as zips (`<name>_data.csv` + `<name>_metadata.csv`). Geography codes look like `2026-COM-77001` and `2026-ARM-75115`. **1,286 IDF communes and Paris arrondissements** appear in both Filosofi and the census table.
- **Filosofi 2023**: the brief's "median disposable income" is Insee's `MED_SL`, the median **disposable income per consumption unit** ("niveau de vie"), not per household. Labelled that way everywhere. Small communes can be confidential (`CONF_STATUS = C`).
- **Census 2023**: dwellings by type (`TDW`: house / flat) × construction period (`BUILD_END`) × occupancy, per commune and arrondissement.
- The Melodi file server is slow and sometimes ends a transfer early **without an error** (2026-12-01: 32 MB of 168 MB). The downloader checks the size against `Content-Length`, resumes with HTTP `Range`, and validates zips before accepting a file.

- **Mirror for GitHub Actions** (D66): Insee blocks or throttles downloads from GitHub's servers (the 200 m grid came back as a non-zip page; the census zip took 30 min and 12 resumes). The four Insee files are mirrored unmodified, with SHA-256 checksums and attribution, in the Release [`data-insee-2026-12`](https://github.com/aothmanboahen/vrai-cout-logement/releases/tag/data-insee-2026-12); CI and refresh restore them from there. Everywhere else they are downloaded from Insee.

### IDFM GTFS: only the next 30 days, so we keep a snapshot
`https://eu.ftp.opendatasoft.com/stif/GTFS/IDFM-gtfs.zip` is refreshed 3 times a day and covers about 30 days ahead. Old feeds are not archived. Our snapshot was downloaded **2026-12-01 21:36 UTC** (SHA-256 `325fc776…`) and covers 2026-11-28 → 2026-12-30.

**Backup:** the snapshot is attached, with its licence and checksum, to the release [`data-gtfs-idfm-2026-12-01`](https://github.com/aothmanboahen/vrai-cout-logement/releases/tag/data-gtfs-idfm-2026-12-01). To restore it, download `IDFM-gtfs_2026-12-01.zip` and save it as `data/raw/gtfs/IDFM-gtfs.zip`.

The **reference day** for commute times is **Tuesday 2026-12-08**, a normal week before the Zone C Christmas holidays (from 2026-12-19). Check from the snapshot: 144,988 trips on 8 Dec vs 144,498 on 15 Dec (normal) and 126,456 on 22 Dec (holidays, −13%).

### OpenStreetMap
Geofabrik moved the extract to `/europe/france/ile-de-france/ile-de-france-latest.osm.pbf` (341 MB). The old path redirects there.

### IGN ADMIN EXPRESS (added 2026-12-02)
None of the brief's sources gives commune boundaries. IGN's file downloads are `.7z` archives, so we query its WFS service (`https://data.geopf.fr/wfs/ows`, layers `ADMINEXPRESS-COG.2026:commune` and `…:arrondissement_municipal`). It returns GeoJSON in WGS-84, filtered server-side: **1,266 IDF communes** (Paris as one commune, 75056) and Paris's **20 arrondissements**. The layer name pins the 2026 edition, matching COG 2026. WFS answers have no `Content-Length`, so completeness is checked on the content: the JSON must parse and `numberReturned` must equal `numberMatched`.

## Redistribution (checked 2026-12-02)
- **IDFM GTFS**: *Licence Mobilités* (version of 03.02.2021), art. 3.1 e, allows distribution to the public. Art. 5.3: include the licence or its URI and keep its notices. Art. 5.2: the reuse must be compatible with the local mobility strategy.
- **DVF**: Licence Ouverte 2.0, but DGFiP states the files contain personal data. Reuse must not allow re-identification of persons (art. R112 A-3 LPF) **nor indexing of the data by external search engines**. We do not republish raw DVF; public outputs are aggregated.
