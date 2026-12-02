-- One row per DPE (int_dpe__pool has one row per DPE x linked building, which
-- matching needs but which would count a DPE twice in shares and medians).
-- Every count, share and median of DPEs reads this model.
select distinct on (dpe_id) * exclude (building_id, building_link)
from {{ ref('int_dpe__pool') }}
order by dpe_id
