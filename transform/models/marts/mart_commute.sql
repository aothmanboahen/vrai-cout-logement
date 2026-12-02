-- Public-transport travel time from each area to each job hub, on the
-- reference day (Tue 2026-12-08). FILLED IN PHASE 3 (r5py); for now the table
-- exists with its final columns and no rows, so mart_true_cost and the app can
-- already be built against it.
select
    cast(null as varchar)  as commune_code,
    cast(null as varchar)  as hub_id,
    cast(null as varchar)  as hub_name,
    cast(null as double)   as travel_time_minutes,
    cast(null as date)     as reference_day
where false
