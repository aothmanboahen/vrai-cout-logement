-- Published tables (D58): below min_sales_for_median sales a cell must expose
-- nothing computed from its own sales, or one or two individual sale prices
-- and surfaces could be read back (D28, D65).
select 'mart_commune_prices' as model, commune_code as cell, property_type, sales_count
from {{ ref('mart_commune_prices') }}
where sales_count < {{ var('min_sales_for_median') }}
  and (
      price_source <> 'department'
      or p25_price_m2 is not null
      or p75_price_m2 is not null
      or median_surface_m2 is not null
  )

union all

select 'mart_market_trends', area_code || ' ' || quarter_start, property_type, sales_count
from {{ ref('mart_market_trends') }}
where sales_count < {{ var('min_sales_for_median') }}
  and (
      median_price_m2 is not null
      or p25_price_m2 is not null
      or p75_price_m2 is not null
      or median_surface_m2 is not null
  )
