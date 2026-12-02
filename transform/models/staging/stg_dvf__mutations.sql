-- One row per DVF line (a lot or parcel of a transaction), typed and renamed
-- to snake_case English. No row is removed here: aggregation to one row per
-- sale happens in int_sales__residential.
select
    id_mutation                                         as mutation_id,
    try_cast(date_mutation as date)                     as mutation_date,
    nature_mutation                                     as mutation_nature,
    {{ to_number('valeur_fonciere') }}                  as transaction_price_eur,  -- repeated on every line of the sale
    try_cast(numero_disposition as integer)             as disposition_number,
    adresse_numero                                      as street_number,
    adresse_suffixe                                     as street_number_suffix,
    adresse_nom_voie                                    as street_name,
    code_postal                                         as postcode,
    coalesce(m.commune_code, d.code_commune)            as commune_code,   -- old merged codes mapped to today's commune
    nom_commune                                         as commune_name,
    code_departement                                    as department_code,
    id_parcelle                                         as parcel_id,
    try_cast(nombre_lots as integer)                    as lot_count,
    case type_local
        when 'Appartement' then 'flat'
        when 'Maison' then 'house'
        when 'Dépendance' then 'outbuilding'
        when 'Local industriel. commercial ou assimilé' then 'commercial'
    end                                                 as premises_type,
    {{ to_number('surface_reelle_bati') }}              as built_surface_m2,
    try_cast(nombre_pieces_principales as integer)      as main_rooms,
    {{ to_number('surface_terrain') }}                  as land_surface_m2,
    {{ to_number('longitude') }}                        as longitude,
    {{ to_number('latitude') }}                         as latitude,
    _source_file                                        as source_file
from {{ source('raw', 'dvf_mutations') }} as d
left join {{ ref('stg_insee__commune_mapping') }} as m on m.old_commune_code = d.code_commune
