-- Residential sales kept after screening (surface 9-300 m2, price/m2 within
-- 500-30,000 and within the 1st-99th percentile per département x year x type).
-- Removed sales and their reason are in audit_sales__removed.
select * exclude (removed_reason)
from {{ ref('int_sales__screened') }}
where removed_reason is null
