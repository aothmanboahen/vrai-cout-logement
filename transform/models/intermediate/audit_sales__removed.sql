-- Audit table: every residential sale removed by int_sales__screened, with its
-- removed_reason and the values that triggered it.
select
    mutation_id,
    removed_reason,
    sale_date,
    department_code,
    commune_code,
    property_type,
    price_eur,
    surface_m2,
    price_per_m2,
    price_m2_lower_bound,
    price_m2_upper_bound
from {{ ref('int_sales__screened') }}
where removed_reason is not null
