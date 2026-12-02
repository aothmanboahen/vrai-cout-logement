-- Géorisques hazard polygons in one table, Lambert-93:
--   clay  : shrink-swell exposure, level low | medium | high
--   flood : TRI 2020 river overflow, scenario high | medium | low probability
-- The TRI "Métropole francilienne" is shipped in every département zip, so
-- identical polygons are deduplicated on their Géorisques uuid.
with clay as (
    select
        'clay' as hazard,
        case ALEA when 'Faible' then 'low' when 'Moyen' then 'medium' when 'Fort' then 'high' end as level,
        ST_GeomFromText(geometry_wkt) as geom_l93,
        _source_file as source_file
    from {{ source('raw', 'georisques_argiles') }}
),

flood as (
    select
        'flood' as hazard,
        case
            when _source_file like '%inondable_01_01for%' then 'high_probability'
            when _source_file like '%inondable_01_02moy%' then 'medium_probability'
            when _source_file like '%inondable_01_04fai%' then 'low_probability'
        end as level,
        ST_GeomFromText(geometry_wkt) as geom_l93,
        _source_file as source_file,
        row_number() over (
            partition by uuid  -- unique per polygon, identical across département zips
            order by _source_file
        ) as copy_number
    from {{ source('raw', 'georisques_tri') }}
)

select hazard, level, geom_l93, source_file from clay
union all
select hazard, level, geom_l93, source_file from flood where copy_number = 1
