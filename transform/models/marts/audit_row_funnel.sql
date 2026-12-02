-- Why rows drop from raw DVF to fct_sales, step by step. Each step's count and
-- what it removed; the explanation in one sentence:
-- "DVF has one row per lot or parcel, so we first collapse rows into sales,
-- keep only ordinary sales of exactly one flat or house, then remove
-- implausible surfaces and price-per-m2 outliers."
with raw_rows as (
    select count(*) as n from {{ source('raw', 'dvf_mutations') }}
),

all_transactions as (
    select count(distinct mutation_id) as n from {{ ref('stg_dvf__mutations') }}
),

ordinary_sales as (
    select count(*) as n from (
        select mutation_id from {{ ref('stg_dvf__mutations') }}
        group by mutation_id having bool_and(mutation_nature = 'Vente')
    )
),

residential as (
    select count(*) as n from {{ ref('int_sales__residential') }}
),

removed as (
    select removed_reason, count(*) as n from {{ ref('audit_sales__removed') }} group by 1
),

final as (
    select count(*) as n from {{ ref('fct_sales') }}
)

select 1 as step, 'raw DVF rows (lots and parcels), 8 IDF départements' as description, (select n from raw_rows) as rows_after_step
union all select 2, 'collapsed to transactions (one row per mutation_id)', (select n from all_transactions)
union all select 3, 'ordinary sales only (no VEFA, exchange, auction, expropriation, land)', (select n from ordinary_sales)
union all select 4, 'exactly one flat or house (outbuildings and land allowed, no commercial premises)', (select n from residential)
union all select 5, 'minus missing price or surface', (select n from residential) - coalesce((select n from removed where removed_reason = 'missing_price_or_surface'), 0)
union all select 6, 'minus surface outside 9-300 m2', (select n from residential)
    - coalesce((select sum(n) from removed where removed_reason in ('missing_price_or_surface', 'surface_out_of_range')), 0)
union all select 7, 'minus price/m2 outside 500-30,000 (non-market transfers)', (select n from residential)
    - coalesce((select sum(n) from removed where removed_reason <> 'price_per_m2_outlier'), 0)
union all select 8, 'minus price/m2 outside 1st-99th percentile (fct_sales)', (select n from final)
