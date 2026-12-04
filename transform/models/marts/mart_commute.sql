-- depends_on: {{ ref('job_hubs') }}
-- depends_on: {{ source('commute', 'travel_times') }}
-- Public-transport travel time from each area to each job hub: the MEDIAN over
-- departures every minute 07:30-09:00 on the reference day (r5py, Phase 3).
-- Reads the Parquet written by `make commute` for var('commute_reference_day')
-- (the GTFS date is a parameter, so a later timetable, e.g. with new metro
-- lines, can be compared with this one). Before the first `make commute` the
-- file does not exist: the model then builds empty, with its final columns.
-- A NULL time means the median trip is longer than the run's max time (4 h):
-- no practical public-transport commute. It is kept, not invented (D51).
{% set path = env_var('VCL_COMMUTE_OUTPUT_DIR', var('commute_output_dir')) ~ '/travel_times_' ~ var('commute_reference_day') ~ '.parquet' %}
{% set file_exists = false %}
{% if execute %}
    {% set found = run_query("select count(*) from glob('" ~ path ~ "')") %}
    {% set file_exists = found.columns[0].values()[0] > 0 %}
{% endif %}

{% if file_exists %}
select
    t.commune_code,
    t.hub_id,
    h.hub_name,
    t.travel_time_minutes,
    case when t.travel_time_minutes is null then 'over_max_time' else 'ok' end
                                    as commute_status,
    cast(t.reference_day as date)   as reference_day
from {{ source('commute', 'travel_times') }} as t
join {{ ref('job_hubs') }} as h using (hub_id)
where left(t.commune_code, 2) in ({{ idf_departements_sql() }})  -- run scope (CI sample: D57)
{% else %}
select
    cast(null as varchar)  as commune_code,
    cast(null as varchar)  as hub_id,
    cast(null as varchar)  as hub_name,
    cast(null as double)   as travel_time_minutes,
    cast(null as varchar)  as commute_status,
    cast(null as date)     as reference_day
where false
{% endif %}
