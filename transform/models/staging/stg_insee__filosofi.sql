-- Filosofi 2023 per IDF commune / Paris arrondissement, one row per area.
-- MED_SL is the median disposable income PER CONSUMPTION UNIT ("niveau de
-- vie"), not per household (decision D20). Confidential values are NULL.
with filosofi as (
    select * from {{ source('raw', 'insee_filosofi') }}
    where GEO_OBJECT in ('COM', 'ARM')
      and left(GEO, 2) in ({{ idf_departements_sql() }})
      and GEO <> '75056'  -- Paris is kept as its 20 arrondissements
)

select
    GEO                                                               as commune_code,
    max({{ to_number('OBS_VALUE') }}) filter (where FILOSOFI_MEASURE = 'MED_SL') as median_living_standard_eur,
    max({{ to_number('OBS_VALUE') }}) filter (where FILOSOFI_MEASURE = 'PR_MD60') / 100 as poverty_rate,
    bool_or(CONF_STATUS = 'C')                                        as has_confidential_values,
    2023                                                              as reference_year
from filosofi
group by GEO
