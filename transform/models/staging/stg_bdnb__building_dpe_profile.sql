-- BDNB "representative DPE" of each building group: its construction period
-- and main heating energy, harmonised with the ADEME DPE categories. Used as
-- features to estimate the energy class of sales without a matched DPE.
select
    batiment_groupe_id                                                        as building_id,
    coalesce(
        {{ period_from_year('try_cast(annee_construction_dpe as integer)') }},
        {{ period_from_dpe_label('periode_construction_dpe') }}
    )                                                                         as construction_period,
    {{ heating_category('type_energie_chauffage') }}                          as heating_category
from {{ source('raw', 'bdnb_batiment_groupe_dpe_representatif_logement') }}
