-- ADEME DPE logements existants (2021 method), one row per DPE, typed.
-- Quirks handled here:
--   * two ADEME column names contain a space ("conso_5 usages_par_m2_ef",
--     "emission_ges_5_usages par_m2"): they must be quoted exactly;
--   * 419 Paris DPEs carry the commune code 75056 instead of their
--     arrondissement: rebuilt from the postcode (75013 -> 75113, 75116 kept);
--   * coordinates are Lambert-93 (EPSG:2154), not WGS-84.
with dpe as (
    select * from {{ source('raw', 'dpe_logements') }}
),

replaced as (
    -- A DPE replaced by a later one (correction) must not be counted twice.
    select distinct numero_dpe_remplace as dpe_id
    from dpe
    where nullif(numero_dpe_remplace, '') is not null
)

select
    dpe.numero_dpe                                            as dpe_id,
    try_cast(dpe.date_etablissement_dpe as date)              as dpe_date,
    dpe.etiquette_dpe                                         as energy_class,
    dpe.etiquette_ges                                         as ghg_class,
    {{ to_number('dpe."conso_5 usages_par_m2_ef"') }}         as final_energy_kwh_m2_year,
    {{ to_number('dpe.conso_5_usages_par_m2_ep') }}           as primary_energy_kwh_m2_year,
    {{ to_number('dpe.cout_total_5_usages') }}                as dpe_estimated_annual_cost_eur,
    case dpe.type_batiment
        when 'appartement' then 'flat'
        when 'maison' then 'house'
        when 'immeuble' then 'building'
    end                                                       as dpe_scope,
    {{ to_number('dpe.surface_habitable_logement') }}         as living_area_m2,
    try_cast(dpe.annee_construction as integer)               as construction_year,
    dpe.periode_construction                                  as dpe_construction_period,
    coalesce(
        {{ period_from_year('try_cast(dpe.annee_construction as integer)') }},
        case dpe.periode_construction
            when 'avant 1948' then 'before_1946'
            when '1948-1974' then '1946_1970'
            when '1975-1977' then '1971_1990'
            when '1978-1982' then '1971_1990'
            when '1983-1988' then '1971_1990'
            when '1989-2000' then '1991_2005'
            when '2001-2005' then '1991_2005'
            else '2006_and_later'
        end
    )                                                         as construction_period,
    dpe.type_energie_principale_chauffage                     as main_heating_energy,
    dpe.type_installation_chauffage                           as heating_installation,
    case
        when dpe.code_insee_ban = '75056' and dpe.code_postal_ban like '750%'
            then '751' || right(dpe.code_postal_ban, 2)
        else coalesce(m.commune_code, dpe.code_insee_ban)     -- old merged codes mapped
    end                                                       as commune_code,
    dpe.code_departement_ban                                  as department_code,
    dpe.adresse_ban                                           as address,
    regexp_extract(dpe.adresse_ban, '^(\d+)', 1)              as street_number,
    {{ to_number('dpe.coordonnee_cartographique_x_ban') }}    as x_l93,
    {{ to_number('dpe.coordonnee_cartographique_y_ban') }}    as y_l93,
    nullif(dpe.id_rnb, '')                                    as rnb_id,
    dpe.numero_dpe in (select dpe_id from replaced)           as is_replaced
from dpe
left join {{ ref('stg_insee__commune_mapping') }} as m on m.old_commune_code = dpe.code_insee_ban
