-- mart_commune_prices is published (D58): below min_sales_for_median sales an
-- area must expose nothing computed from its own sales, or one or two
-- individual sale prices and surfaces could be read back (D28, D65).
select commune_code, property_type, sales_count
from {{ ref('mart_commune_prices') }}
where sales_count < {{ var('min_sales_for_median') }}
  and (
      price_source <> 'department'
      or p25_price_m2 is not null
      or p75_price_m2 is not null
      or median_surface_m2 is not null
  )
