-- A matched DPE must be dated on or before its sale (the buyer saw it).
-- Returns offending sales: the test passes when it returns no row.
select mutation_id, sale_date, dpe_date
from {{ ref('fct_sales') }}
where dpe_date > sale_date
