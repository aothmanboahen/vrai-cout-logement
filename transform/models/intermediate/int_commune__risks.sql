-- Climate-risk FLAGS per area (no euro figure, by design):
--   clay  : share of the area's BDNB buildings on high clay shrink-swell
--           hazard; flagged when >= clay_high_flag_share
--   flood : does the area intersect a TRI flood-prone polygon (any scenario /
--           high probability)? plus the share of its buildings with a BDNB
--           river-flood hazard. TRI maps only cover designated TRI areas
--           (Métropole francilienne, Meaux): elsewhere only the BDNB share speaks.
with areas as (
    select commune_code, ST_Transform(geom_wgs84, 'EPSG:4326', 'EPSG:2154') as geom_l93
    from {{ ref('int_commune__boundaries') }}
),

buildings as (
    select
        commune_code,
        count(*)                                                   as building_count,
        avg((clay_hazard = 'fort')::int)                           as clay_high_building_share,
        avg((river_flood_hazard is not null)::int)                 as river_flood_building_share
    from {{ ref('stg_bdnb__buildings') }}
    group by commune_code
),

flood_zones as (
    select geom_l93, level from {{ ref('stg_georisques__risks') }} where hazard = 'flood'
),

flood_hits as (
    select
        a.commune_code,
        true                                                       as in_flood_zone,
        bool_or(f.level = 'high_probability')                      as in_high_probability_flood_zone
    from areas as a
    join flood_zones as f on ST_Intersects(a.geom_l93, f.geom_l93)
    group by a.commune_code
)

select
    a.commune_code,
    coalesce(b.building_count, 0)                                  as building_count,
    b.clay_high_building_share,
    coalesce(b.clay_high_building_share >= {{ var('clay_high_flag_share') }}, false) as clay_high_flag,
    b.river_flood_building_share,
    coalesce(h.in_flood_zone, false)                               as flood_zone_flag,
    coalesce(h.in_high_probability_flood_zone, false)              as flood_high_probability_flag
from areas as a
left join buildings as b using (commune_code)
left join flood_hits as h using (commune_code)
