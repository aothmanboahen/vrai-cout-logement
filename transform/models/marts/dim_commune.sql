-- One row per area of the project: the 1,265 IDF communes outside Paris plus
-- Paris's 20 arrondissements (1,285 rows). Identity, boundary, income and
-- climate-risk flags. commune_code is TEXT (5 chars, rule 7).
with cog as (
    select * from {{ ref('stg_insee__cog') }}
),

boundaries as (
    select * from {{ ref('int_commune__boundaries') }}
),

income as (
    select * from {{ ref('stg_insee__filosofi') }}
),

risks as (
    select * from {{ ref('int_commune__risks') }}
),

housing as (
    select commune_code, sum(main_residences) as main_residences
    from {{ ref('stg_insee__housing') }}
    group by commune_code
)

select
    c.commune_code,
    c.commune_name,
    c.area_type,
    c.department_code,
    b.population,
    h.main_residences,
    i.median_living_standard_eur,
    i.poverty_rate,
    ST_Area(ST_Transform(b.geom_wgs84, 'EPSG:4326', 'EPSG:2154')) / 1e6 as area_km2,
    ST_X(ST_Centroid(b.geom_wgs84))                                   as centroid_longitude,
    ST_Y(ST_Centroid(b.geom_wgs84))                                   as centroid_latitude,
    ST_AsText(b.geom_wgs84)                                           as boundary_wkt_wgs84,
    r.clay_high_building_share,
    r.clay_high_flag,
    r.river_flood_building_share,
    r.flood_zone_flag,
    r.flood_high_probability_flag
from cog as c
left join boundaries as b using (commune_code)
left join income as i using (commune_code)
left join risks as r using (commune_code)
left join housing as h using (commune_code)
