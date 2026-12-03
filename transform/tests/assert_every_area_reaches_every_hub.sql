-- Phase 3 "done when" (as amended by D51): every area has, for each of the
-- 5 hubs, either a time or the explicit status 'over_max_time'. Once
-- mart_commute has data, each area of dim_commune must appear with each hub.
-- (Before the first `make commute` the mart is empty and nothing is checked.)
with expected as (
    select d.commune_code, h.hub_id
    from {{ ref('dim_commune') }} as d
    cross join {{ ref('job_hubs') }} as h
),

actual as (
    select commune_code, hub_id
    from {{ ref('mart_commute') }}
    where travel_time_minutes is not null or commute_status = 'over_max_time'
)

select e.commune_code, e.hub_id
from expected as e
left join actual as a using (commune_code, hub_id)
where a.commune_code is null
  and (select count(*) from {{ ref('mart_commute') }}) > 0
