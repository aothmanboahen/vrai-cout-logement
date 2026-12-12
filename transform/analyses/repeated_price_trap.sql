-- The repeated-price trap (README, "Data quality").
-- DVF has one row per lot or parcel, and every row of a sale repeats the full
-- sale price (valeur_fonciere). Summing or averaging rows multiplies prices.
-- This query measures how often it happens and what a naive sum would claim.
--   dbt show --select repeated_price_trap --project-dir transform --profiles-dir transform

with sales as (
    select
        id_mutation,
        count(*)                                       as n_rows,
        count(distinct valeur_fonciere)                as n_distinct_prices,
        any_value({{ to_number('valeur_fonciere') }})  as price_eur
    from {{ source('raw', 'dvf_mutations') }}
    where nature_mutation = 'Vente'
    group by id_mutation
)

select
    count(*)                                         as sales,
    sum(n_rows)                                      as dvf_rows,
    sum((n_rows > 1)::int)                           as sales_on_several_rows,
    round(100 * avg((n_rows > 1)::double), 1)        as pct_sales_on_several_rows,
    sum((n_distinct_prices > 1)::int)                as sales_with_differing_prices,
    round(sum(price_eur * n_rows) / 1e9, 1)          as naive_sum_of_rows_bn_eur,
    round(sum(price_eur) / 1e9, 1)                   as true_total_bn_eur
from sales
