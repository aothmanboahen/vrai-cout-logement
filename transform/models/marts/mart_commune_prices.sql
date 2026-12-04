-- Price per m2 of existing homes per area and property type, over the last
-- price_window_months of sales (ending at the latest sale in the data).
-- Areas with fewer than min_sales_for_median sales use the département median
-- instead, and say so in price_source. Medians, robust to remaining outliers.
-- Below that threshold the area's own quartiles and surface are NULL too: with
-- one or two sales they would give back individual sale prices and surfaces,
-- which this public table must never contain (DVF licence, D28/D65).
with sales as (
    select * from {{ ref('fct_sales') }}
    where sale_date > (select max(sale_date) from {{ ref('fct_sales') }})
                      - interval ({{ var('price_window_months') }}) month
),

communes as (
    select commune_code, department_code from {{ ref('dim_commune') }}
),

property_types as (
    select unnest(['flat', 'house']) as property_type
),

by_commune as (
    select
        commune_code,
        property_type,
        count(*)                                  as sales_count,
        median(price_per_m2)                      as median_price_m2,
        quantile_cont(price_per_m2, 0.25)         as p25_price_m2,
        quantile_cont(price_per_m2, 0.75)         as p75_price_m2,
        median(surface_m2)                        as median_surface_m2
    from sales
    group by all
),

by_department as (
    select department_code, property_type, median(price_per_m2) as department_median_price_m2
    from sales
    group by all
)

select
    c.commune_code,
    p.property_type,
    coalesce(b.sales_count, 0)                                            as sales_count,
    case when b.sales_count >= {{ var('min_sales_for_median') }}
         then b.median_price_m2 else d.department_median_price_m2 end     as median_price_m2,
    case when b.sales_count >= {{ var('min_sales_for_median') }}
         then 'commune' else 'department' end                             as price_source,
    case when b.sales_count >= {{ var('min_sales_for_median') }}
         then b.p25_price_m2 end                                          as p25_price_m2,
    case when b.sales_count >= {{ var('min_sales_for_median') }}
         then b.p75_price_m2 end                                          as p75_price_m2,
    case when b.sales_count >= {{ var('min_sales_for_median') }}
         then b.median_surface_m2 end                                     as median_surface_m2,
    d.department_median_price_m2,
    (select min(sale_date) from sales)                                    as window_start,
    (select max(sale_date) from sales)                                    as window_end
from communes as c
cross join property_types as p
left join by_commune as b using (commune_code, property_type)
left join by_department as d using (department_code, property_type)
