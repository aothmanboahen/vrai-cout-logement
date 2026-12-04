-- mart_market_trends: the 8 départements add up to the IDF row of each
-- quarter, and the IDF rows add up to fct_sales. Returns rows on mismatch.
with trends as (
    select * from {{ ref('mart_market_trends') }}
),

by_quarter as (
    select
        property_type,
        quarter_start,
        sum(sales_count) filter (where area_level = 'department') as departments,
        sum(sales_count) filter (where area_level = 'region')     as region
    from trends
    group by all
)

select 'departments vs IDF' as check_name, property_type, quarter_start, departments, region
from by_quarter
where departments is distinct from region

union all

select 'IDF vs fct_sales', null, null,
       (select count(*) from {{ ref('fct_sales') }}),
       (select sum(sales_count) from trends where area_level = 'region')
where (select count(*) from {{ ref('fct_sales') }})
      <> (select sum(sales_count) from trends where area_level = 'region')
