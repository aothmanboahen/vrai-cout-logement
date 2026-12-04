-- Price per m2 and sales volume per quarter, for each département and for the
-- whole of Île-de-France, flats and houses separately (app page 2, D69).
-- Published: a quarter with fewer than min_sales_for_median sales shows its
-- count but no price, so no individual sale can be read back (D65).
-- Quarters cover Jul 2021 - Jun 2026 (the DVF window); all are complete.
with sales as (
    select
        department_code,
        property_type,
        date_trunc('quarter', sale_date)::date as quarter_start,
        price_per_m2,
        surface_m2
    from {{ ref('fct_sales') }}
),

by_area as (
    -- grouping sets: one row per département, plus the IDF total
    select
        coalesce(department_code, 'IDF')                    as area_code,
        case when department_code is null then 'region' else 'department' end
                                                            as area_level,
        property_type,
        quarter_start,
        count(*)                                            as sales_count,
        median(price_per_m2)                                as median_price_m2,
        quantile_cont(price_per_m2, 0.25)                   as p25_price_m2,
        quantile_cont(price_per_m2, 0.75)                   as p75_price_m2,
        median(surface_m2)                                  as median_surface_m2
    from sales
    group by grouping sets (
        (department_code, property_type, quarter_start),
        (property_type, quarter_start)
    )
)

select
    area_code,
    area_level,
    property_type,
    quarter_start,
    sales_count,
    {% for col in ['median_price_m2', 'p25_price_m2', 'p75_price_m2', 'median_surface_m2'] %}
    case when sales_count >= {{ var('min_sales_for_median') }} then {{ col }} end as {{ col }}{{ "," if not loop.last }}
    {% endfor %}
from by_area
