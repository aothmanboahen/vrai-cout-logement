-- Official list of IDF communes (COG 2026). Paris appears as its 20
-- municipal arrondissements (ARM), the level at which DVF, the census and
-- Filosofi publish Paris; the Paris commune row (75056) is dropped.
with cog as (
    select * from {{ source('raw', 'insee_cog_communes') }}
)

select
    COM                                                   as commune_code,
    case TYPECOM when 'ARM' then 'arrondissement' else 'commune' end as area_type,
    coalesce(DEP, left(COM, 2))                           as department_code,
    LIBELLE                                               as commune_name
from cog
where (
        TYPECOM = 'COM'
        and DEP in ({{ idf_departements_sql() }})
        and COM <> '75056'
    )
    or (TYPECOM = 'ARM' and COM like '751%' and '75' in ({{ idf_departements_sql() }}))
