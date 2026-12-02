-- BDNB building groups ("bâtiments") with their Géorisques hazards, one row
-- per building group. Footprints stay as Lambert-93 geometries for spatial joins.
with buildings as (
    select * from {{ source('raw', 'bdnb_batiment_groupe') }}
),

risks as (
    select * from {{ source('raw', 'bdnb_batiment_groupe_risques') }}
)

select
    b.batiment_groupe_id                                  as building_id,
    b.code_commune_insee                                  as commune_code,
    b.code_departement_insee                              as department_code,
    ST_GeomFromText(b.geom_groupe)                        as footprint_l93,
    {{ to_number('b.s_geom_groupe') }}                    as footprint_area_m2,
    b.contient_fictive_geom_groupe = '1'               as has_fictive_geometry,
    lower(r.alea_argile)                                  as clay_hazard,          -- faible | moyen | fort
    lower(r.alea_debordement)                             as river_flood_hazard,
    lower(r.alea_ruissellement)                           as runoff_flood_hazard,
    lower(r.alea_submersion_marine)                       as marine_flood_hazard
from buildings as b
left join risks as r using (batiment_groupe_id)
