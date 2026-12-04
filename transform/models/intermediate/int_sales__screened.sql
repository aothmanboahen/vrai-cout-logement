-- Every residential sale with the reason it is removed (NULL = kept).
-- Split into int_sales__cleaned (kept) and audit_sales__removed (removed), so
-- both come from one set of rules and always add up to int_sales__residential.
--
-- Rules, applied in this order (the first that fails is the reason):
--   1. missing_price_or_surface
--   2. surface_out_of_range       : outside [min_surface_m2, max_surface_m2]
--   3. price_per_m2_implausible   : outside [min_price_m2, max_price_m2] (500-30,000).
--      DVF holds non-market transfers (symbolic EUR 1 sales, family deals, life
--      annuities, bare ownership) that cannot be told apart; they are more than
--      1% of some groups, so the percentile rule alone kept EUR 63/m2 in Paris.
--   4. price_per_m2_outlier       : outside the 1st-99th percentile of price/m2
--      per département x year x property type, computed on sales passing 1-3
--      (houses and flats have very different price levels, so they get
--      separate bounds)
with sales as (
    select * from {{ ref('int_sales__residential') }}
),

pre_screened as (
    select
        *,
        case
            when price_eur is null or price_eur <= 0 or surface_m2 is null or surface_m2 <= 0
                then 'missing_price_or_surface'
            when surface_m2 < {{ var('min_surface_m2') }} or surface_m2 > {{ var('max_surface_m2') }}
                then 'surface_out_of_range'
            when price_per_m2 < {{ var('min_price_m2') }} or price_per_m2 > {{ var('max_price_m2') }}
                then 'price_per_m2_implausible'
        end as early_reason
    from sales
),

bounds as (
    select
        department_code,
        sale_year,
        property_type,
        quantile_cont(price_per_m2, {{ var('price_m2_lower_quantile') }}) as price_m2_lower_bound,
        quantile_cont(price_per_m2, {{ var('price_m2_upper_quantile') }}) as price_m2_upper_bound
    from pre_screened
    where early_reason is null
    group by all
)

select
    s.* exclude (early_reason),
    b.price_m2_lower_bound,
    b.price_m2_upper_bound,
    coalesce(
        s.early_reason,
        -- Rounded: a sale often sits exactly on a percentile bound, and the
        -- last floating-point digit of price/m2 vs the bound differed between
        -- Windows and Linux (2 sales in 94 removed on one, kept on the other).
        -- On the bound = kept (D67).
        case
            when round(s.price_per_m2, 6) < round(b.price_m2_lower_bound, 6)
              or round(s.price_per_m2, 6) > round(b.price_m2_upper_bound, 6)
                then 'price_per_m2_outlier'
        end
    ) as removed_reason
from pre_screened as s
left join bounds as b using (department_code, sale_year, property_type)
