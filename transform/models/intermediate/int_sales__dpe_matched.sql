-- DPE FIX, layer 2: link each cleaned sale to a DPE of its own dwelling or building.
--
-- Candidates: 2021-method DPEs dated BEFORE the sale (on or before the sale
-- date, at most dpe_lookback_months earlier), found by two routes:
--   parcel      : sale parcel -> BDNB building(s) on that parcel -> their DPEs
--   address_20m : fallback, same commune + same house number + DPE address
--                 point within dpe_fallback_radius_m of the sale point
--                 (DVF and ADEME spell street names differently, AV vs Avenue,
--                 so the house number is the reliable address key)
-- Quality of a candidate:
--   exact    : flat sale <-> flat DPE with living area within +/- tolerance m2,
--              or house sale <-> house DPE
--   building : flat sale <-> whole-building DPE ("immeuble")
-- Winner: exact before building, parcel route before fallback, then the DPE
-- closest in time to the sale. Sales without a candidate get match_type 'none'
-- and are estimated in int_sales__dpe_estimated (layer 3).
with sales as (
    select
        *,
        ST_Transform(ST_Point(longitude, latitude), 'EPSG:4326', 'EPSG:2154') as point_l93
    from {{ ref('int_sales__cleaned') }}
),

pool as (
    select * from {{ ref('int_dpe__pool') }}
    where dpe_scope in ('flat', 'house', 'building')
),

parcel_buildings as (
    select link_key as parcel_id, building_id
    from {{ ref('stg_bdnb__building_links') }}
    where link_type = 'parcel'
),

candidates_parcel as (
    select s.mutation_id, p.dpe_id, 'parcel' as match_route
    from sales as s
    join parcel_buildings as pb using (parcel_id)
    join pool as p on p.building_id = pb.building_id
    where p.dpe_date <= s.sale_date
      and p.dpe_date >= s.sale_date - interval ({{ var('dpe_lookback_months') }}) month
),

candidates_address as (
    select s.mutation_id, p.dpe_id, 'address_20m' as match_route
    from sales as s
    join pool as p
      on p.commune_code = s.commune_code
     and p.street_number = s.street_number
    where p.dpe_date <= s.sale_date
      and p.dpe_date >= s.sale_date - interval ({{ var('dpe_lookback_months') }}) month
      and s.point_l93 is not null
      and p.x_l93 is not null
      and ST_Distance(s.point_l93, ST_Point(p.x_l93, p.y_l93)) <= {{ var('dpe_fallback_radius_m') }}
),

candidates as (
    select distinct * from candidates_parcel
    union
    select distinct * from candidates_address
),

scored as (
    select
        s.mutation_id,
        c.match_route,
        p.dpe_id,
        p.dpe_date,
        p.energy_class,
        p.final_energy_kwh_m2_year,
        p.living_area_m2 as dpe_living_area_m2,
        case
            when s.property_type = 'flat' and p.dpe_scope = 'flat'
                 and abs(p.living_area_m2 - s.surface_m2) <= {{ var('dpe_flat_surface_tolerance_m2') }}
                then 'exact'
            when s.property_type = 'house' and p.dpe_scope = 'house'
                then 'exact'
            when s.property_type = 'flat' and p.dpe_scope = 'building'
                then 'building'
        end as match_type,
        date_diff('day', p.dpe_date, s.sale_date) as days_before_sale
    from candidates as c
    join sales as s using (mutation_id)
    join pool as p using (dpe_id)
),

best as (
    select *
    from scored
    where match_type is not null
    qualify row_number() over (
        partition by mutation_id
        order by
            case match_type when 'exact' then 1 else 2 end,
            case match_route when 'parcel' then 1 else 2 end,
            days_before_sale,
            dpe_id
    ) = 1
)

select
    s.mutation_id,
    coalesce(b.match_type, 'none')  as match_type,
    b.match_route,
    b.dpe_id,
    b.dpe_date,
    b.days_before_sale,
    b.energy_class,
    b.final_energy_kwh_m2_year,
    b.dpe_living_area_m2
from sales as s
left join best as b using (mutation_id)
