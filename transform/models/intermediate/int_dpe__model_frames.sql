-- Input frames for the energy-class estimator (int_dpe__estimates), with the
-- SAME feature columns for training and for prediction:
--   frame = 'train'   : 2021-method DPEs of flats and houses (label known)
--   frame = 'predict' : cleaned sales with no matched DPE (label unknown)
-- Features: property type, living area, construction period, heating energy,
-- commune, département. For sales, period and heating come from the BDNB
-- representative DPE of a building on the sale's parcel, and may be missing.
with pool as (
    select * from {{ ref('int_dpe__unique') }}
    where dpe_scope in ('flat', 'house')
),

unmatched as (
    select s.*
    from {{ ref('int_sales__cleaned') }} as s
    join {{ ref('int_sales__dpe_matched') }} as m using (mutation_id)
    where m.match_type = 'none'
),

parcel_profile as (
    -- one profile per parcel: the most common non-null values among its buildings
    select
        l.link_key as parcel_id,
        mode(p.construction_period) as construction_period,
        mode(p.heating_category)    as heating_category
    from {{ ref('stg_bdnb__building_links') }} as l
    join {{ ref('stg_bdnb__building_dpe_profile') }} as p using (building_id)
    where l.link_type = 'parcel'
    group by l.link_key
)

select
    'train'                               as frame,
    dpe_id                                as row_id,
    energy_class,
    dpe_scope                             as property_type,
    living_area_m2                        as surface_m2,
    construction_period,
    {{ heating_category('main_heating_energy') }} as heating_category,
    commune_code,
    department_code
from pool

union all

select
    'predict',
    u.mutation_id,
    null,
    u.property_type,
    u.surface_m2,
    pp.construction_period,
    pp.heating_category,
    u.commune_code,
    u.department_code
from unmatched as u
left join parcel_profile as pp using (parcel_id)
