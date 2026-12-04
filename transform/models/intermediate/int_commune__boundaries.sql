-- One polygon per area of the project grain: the 1,265 IDF communes outside
-- Paris (ADMIN EXPRESS communes) plus Paris's 20 arrondissements (ADMIN
-- EXPRESS arrondissements). WGS-84, as delivered by IGN's WFS.
-- Kept to the run's départements (all of IDF, or a CI sample: D57).
select * from (
select
    code_insee                         as commune_code,
    ST_GeomFromText(geometry_wkt)      as geom_wgs84,
    try_cast(population as integer)    as population
from {{ source('raw', 'admin_express_communes') }}
where code_insee <> '75056'

union all

select
    code_insee,
    ST_GeomFromText(geometry_wkt),
    try_cast(population as integer)
from {{ source('raw', 'admin_express_arrondissements') }}
) as areas
where left(commune_code, 2) in ({{ idf_departements_sql() }})
