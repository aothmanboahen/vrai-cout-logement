-- Commute ORIGIN of each area: its population-weighted centre, from the Insee
-- 200 m grid. Each inhabited cell is assigned to the area its centre falls in
-- (2026 boundaries), then the area's origin is the resident-weighted mean of
-- its cell centres, computed in Lambert-93 metres and returned in WGS-84.
-- Areas with no inhabited cell (none expected) fall back to a point inside
-- the polygon. The centre of a crescent-shaped commune can fall just outside
-- it: flagged, and r5py snaps every origin to the nearest street anyway.
with areas as (
    select commune_code, ST_Transform(geom_wgs84, 'EPSG:4326', 'EPSG:2154') as geom_l93
    from {{ ref('int_commune__boundaries') }}
),

cells as (
    select
        cell_id,
        residents,
        ST_Transform(ST_Point(centre_x_3035, centre_y_3035), 'EPSG:3035', 'EPSG:2154') as centre_l93
    from {{ ref('stg_insee__grid') }}
    where residents > 0
),

cells_in_areas as (
    select a.commune_code, c.residents, ST_X(c.centre_l93) as x, ST_Y(c.centre_l93) as y
    from cells as c
    join areas as a on ST_Contains(a.geom_l93, c.centre_l93)
),

weighted as (
    select
        commune_code,
        count(*)                              as cell_count,
        sum(residents)                        as cell_residents,
        sum(residents * x) / sum(residents)   as x_l93,
        sum(residents * y) / sum(residents)   as y_l93
    from cells_in_areas
    group by commune_code
),

origins as (
    select
        a.commune_code,
        coalesce(w.cell_count, 0)                                     as cell_count,
        coalesce(w.cell_residents, 0)                                 as cell_residents,
        case when w.commune_code is not null
             then ST_Point(w.x_l93, w.y_l93)
             else ST_PointOnSurface(a.geom_l93) end                   as origin_l93,
        case when w.commune_code is not null
             then 'population_weighted' else 'point_on_surface' end   as origin_method,
        a.geom_l93
    from areas as a
    left join weighted as w using (commune_code)
)

select
    commune_code,
    cell_count,
    cell_residents,
    origin_method,
    ST_X(ST_Transform(origin_l93, 'EPSG:2154', 'EPSG:4326'))   as origin_longitude,
    ST_Y(ST_Transform(origin_l93, 'EPSG:2154', 'EPSG:4326'))   as origin_latitude,
    ST_Contains(geom_l93, origin_l93)                          as origin_inside_area
from origins
