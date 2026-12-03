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
| Limits | Walk + public transport, at most 4 hours | Default r5py walking speed (3.6 km/h). A longer median trip stays empty with `commute_status = 'over_max_time'`, shown as "> 4 h": 435 of 6,425 pairs, 133 small villages (rural Seine-et-Marne, far west Yvelines), 0.5% of the population. |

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
*Pending: the planner lookups have not been done yet.*
<!-- validation:end -->
