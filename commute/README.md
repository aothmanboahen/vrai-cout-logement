# commute/

Phase 3: public-transport travel times from every Île-de-France area to 5 job hubs, with [r5py](https://r5py.readthedocs.io).

Run with `make commute`. It computes the matrix, then rebuilds `mart_commute` and everything that reads it.

## How a travel time is computed

| Piece | Choice | Why |
|---|---|---|
| Network | OpenStreetMap streets (Geofabrik IDF extract) + IDFM GTFS timetable | Door to door: walking to the stop, waiting, riding, transfers, walking from the station. |
| Origins | Each area's **population-weighted centre**, from the Insee 200 m grid (Filosofi 2021) | A commune's geometric centre can sit in a forest: Fontainebleau's is in the forest, its weighted centre in town (`int_commune__population_centre`). |
| Destinations | 5 hubs placed on their GTFS station ([`transform/seeds/job_hubs.csv`](../transform/seeds/job_hubs.csv)) | Châtelet, La Défense, Paris-Saclay (Moulon campus), Marne-la-Vallée (Cité Descartes, Noisy-Champs), Roissy-CDG. |
| Day | Tuesday **2026-12-08**, a normal week (no school holidays) | The IDFM feed only covers ~30 days; the snapshot is backed up in a GitHub release. |
| Departures | Every minute 07:30–08:59 (90 departures), **median** kept | One departure time is luck (you just missed the train); the median over the morning peak is what a commuter lives with. |
| Walking speed | **4.6 km/h** (r5py's default is 3.6) | Slowest group mean of comfortable walking speed in Bohannon (1997), *Age and Ageing* 26:15-19 (127.2 cm/s; group means 4.6-5.3 km/h). Chosen from the source, then tested: at 3.6 km/h long walks made our trips 9-15 min too slow (decision D54). |
| Limits | Walk + public transport, at most 4 hours | A longer median trip stays empty with `commute_status = 'over_max_time'`, shown as "> 4 h": 309 of 6,425 pairs, 106 small villages (rural Seine-et-Marne, far west Yvelines), 0.4% of the population. |

## Memory: why a one-day timetable

R5 keeps every trip of a GTFS feed in memory. The IDFM feed holds ~33 days (551,826 trips), which did not fit a 16 GB laptop. With an 11 GB Java heap Windows paged to disk and the run crawled for hours; with 6 GB Java ran out of memory. [`gtfs_day.py`](gtfs_day.py) keeps only the trips running on the reference day (144,988 for 2026-12-08). Those are the only trips a journey on that day can use, so results are unchanged. Unused files (shapes) are dropped too. Origins are routed in batches of 100, each saved, so a stopped run resumes.

Even so, building the network ran out of memory on the laptop with 6 and 7 GB: R5 precomputes the walk from each of ~35,000 stops to the streets around it, which does not shrink with the timetable. The December 2026 matrix was therefore computed in a GitHub Codespace (4 cores, 16 GB) with `uv run python -m commute.travel_times --max-memory 12G`, from inputs checked identical by SHA-256; it took ~7 min for the network and ~19 min for the 13 batches.

## Comparing timetables (new metro lines)

The GTFS date is a parameter. When the Grand Paris Express lines open, download a new IDFM snapshot and run:

```
uv run python -m commute.travel_times --gtfs data/raw/gtfs/IDFM-gtfs_<new>.zip --day <a normal Tuesday in that feed>
uv run dbt build --project-dir transform --profiles-dir transform --select mart_commute+ --vars '{commute_reference_day: "<that day>"}'
```

Each day writes its own `commute/output/travel_times_<day>.parquet`, so the before and after matrices sit side by side. The December 2026 snapshot has no Grand Paris Express line yet (lines 15–18 are absent), so Paris-Saclay is reached by RER B + bus.

## Validation against the IDFM journey planner

10 journeys, chosen to cover different situations (short metro trip, RER, Transilien, bus to the Saclay plateau, long rural line), checked by hand on the official planner for a departure at 08:15 on the reference day. See [`validation.py`](validation.py) and [`validation/journeys.csv`](validation/journeys.csv). Our figure is a median over 90 departures, including the wait at the first stop, so a difference of a few minutes is expected.

<!-- validation:start -->
**A. Engine check: leaving at 08:15** (r5py, one departure, against the planner's arrival time minus 08:15)

| # | From | To | Ours at 08:15 (min) | Planner from 08:15 (min) | Difference | OK | Before D54, walk 3.6 km/h |
|---|---|---|---:|---:|---:|---|---:|
| 1 | Paris 11e Arrondissement (75111), 29 Cité Industrielle 75011 Paris | Châtelet | 18 | 18 | +0 | ✅ | 21 (+3) |
| 2 | Saint-Denis (93066), 1 Allée du Professeur Frühling 93200 Saint-Denis | Roissy-CDG | 55 | 66 | -11 | ❌ | 61 (-5) |
| 3 | Argenteuil (95018), 30 Rue de Vauginard 95100 Argenteuil | La Défense | 53 | 51 | +2 | ✅ | 54 (+3) |
| 4 | Versailles (78646), 13 Chemin du Janicule 78000 Versailles | La Défense | 44 | 42 | +2 | ✅ | 57 (+15) |
| 5 | Massy (91377), 25 Place Victor Schoelcher 91300 Massy | Paris-Saclay (Moulon campus) | 45 | 63 | -18 | ❌ | 47 (-16) |
| 6 | Créteil (94028), 6 Rue Olof Palme 94000 Créteil | Châtelet | 43 | 39 | +4 | ✅ | 51 (+12) |
| 7 | Melun (77288), 16 Rue du President Despatys 77000 Melun | Châtelet | 72 | 77 | -5 | ✅ | 72 (-5) |
| 8 | Noisy-le-Grand (93051), 16 Avenue Victor Basch 93160 Noisy-le-Grand | Marne-la-Vallée (Cité Descartes) | 18 | 13 | +5 | ✅ | 22 (+9) |
| 9 | Cergy (95127), 68 Rue du Pampre d'Or 95800 Cergy | La Défense | 53 | 58 | -5 | ✅ | 61 (+3) |
| 10 | Provins (77379), 36 Rue Aristide Briand 77160 Provins | Châtelet | 132 | 130 | +2 | ✅ | 133 (+3) |

8/10 journeys within ±5 minutes; mean absolute difference 5.4 min.

**B. What the median adds** (our median over 90 departures 07:30-08:59, against the duration of the planner's first result, which starts when you leave to catch the right train)

| # | From | To | Our median (min) | Planner duration (min) | Gap |
|---|---|---|---:|---:|---:|
| 1 | Paris 11e Arrondissement (75111) | Châtelet | 19 | 16 | +3 |
| 2 | Saint-Denis (93066) | Roissy-CDG | 58 | 63 | -5 |
| 3 | Argenteuil (95018) | La Défense | 49 | 44 | +5 |
| 4 | Versailles (78646) | La Défense | 46 | 39 | +7 |
| 5 | Massy (91377) | Paris-Saclay (Moulon campus) | 44 | 43 | +1 |
| 6 | Créteil (94028) | Châtelet | 45 | 37 | +8 |
| 7 | Melun (77288) | Châtelet | 77 | 69 | +8 |
| 8 | Noisy-le-Grand (93051) | Marne-la-Vallée (Cité Descartes) | 18 | 11 | +7 |
| 9 | Cergy (95127) | La Défense | 52 | 49 | +3 |
| 10 | Provins (77379) | Châtelet | 140 | 108 | +32 |

Mean gap +6.9 min: the median includes waiting for the next service, so it is longer than the best case, most on infrequent lines.
<!-- validation:end -->

Notes on table A (lookups done on 2026-12-03 on Bonjour RATP, which uses the IDFM timetable data, because the IDFM website's search button did not work; rule fixed before looking: always the **first** result):

- Walking speed (D54): with r5py's default 3.6 km/h, journeys 4, 6 and 8 were 15, 12 and 9 min too slow at the same departure time; all three start with a long walk. A diagnostic run ([`validation/probe.csv`](validation/probe.csv)) re-timed the 10 journeys at 3.6, 4.0 and 4.8 km/h, and to the real platforms within 300 m of each hub: walking speed explained the gap, the hub point did not (2-5 min). The speed was then set from a published source (4.6 km/h, see the table above) and the whole matrix recomputed: 6/10 → 8/10.
- Journey 5 (−18): the planner's first result is a bus that leaves at 08:35. Its own second result (RER B + bus 4609) arrives at 09:01, 46 min after 08:15, against our 45. We kept the first-result rule rather than change it after seeing the numbers: changing it would also move journey 3 (from +2 to about +13).
- Journey 2 (−11): we are faster than the planner's first result. At 4.6 km/h the walk reaches an earlier RER B than the planner's first result uses; at 3.6 km/h it was −5. Not checked further.
- Journeys 7 and 8 started at a bus stop on the address's street rather than the address itself.
