-- One row per cleaned sale of an existing home in Île-de-France, with its
-- energy class and where that class comes from:
--   energy_source = 'dpe_exact'    : the dwelling's own DPE, before the sale
--                   'dpe_building' : the building's DPE (flats)
--                   'estimated'    : LightGBM estimate (an ESTIMATE, with its
--                                    probability and P(F or G))
-- For aggregate F/G counts on estimated sales, sum probability_f_or_g rather
-- than counting predicted F/G classes (the top class under-predicts F/G).
with sales as (
    select * from {{ ref('int_sales__cleaned') }}
),

matched as (
    select * from {{ ref('int_sales__dpe_matched') }}
),

estimated as (
    select * from {{ ref('int_sales__dpe_estimated') }}
)

select
    s.mutation_id,
    s.sale_date,
    s.sale_year,
    s.commune_code,
    s.department_code,
    s.property_type,
    s.surface_m2,
    s.main_rooms,
    s.outbuilding_count,
    s.land_surface_m2,
    s.price_eur,
    s.price_per_m2,
    coalesce(m.energy_class, e.energy_class)                              as energy_class,
    case m.match_type
        when 'exact' then 'dpe_exact'
        when 'building' then 'dpe_building'
        else 'estimated'
    end                                                                   as energy_source,
    case when m.match_type = 'none' then e.energy_class_probability end   as energy_class_probability,
    case
        when m.match_type <> 'none' then (m.energy_class in ('F', 'G'))::double
        else e.probability_f_or_g
    end                                                                   as probability_f_or_g,
    m.match_route                                                         as dpe_match_route,
    m.dpe_id,
    m.dpe_date,
    m.days_before_sale                                                    as dpe_days_before_sale,
    s.longitude,
    s.latitude
from sales as s
join matched as m using (mutation_id)
left join estimated as e using (mutation_id)
