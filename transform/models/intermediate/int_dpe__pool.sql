-- The DPEs a sale can be matched to, each with the BDNB building(s) it belongs to.
--
-- * Only 2021-method DPEs (decision D32): the ADEME dataset "logements
--   existants depuis juillet 2021" contains only those; the 2012-method DPEs
--   use different class thresholds and are not comparable.
-- * DPEs replaced by a later correction are dropped (not counted twice).
-- * Building link, by priority: CSTB's DPE -> building link (BDNB), else the
--   RNB national building id carried by the DPE. A DPE without either keeps a
--   NULL building_id: it can still be matched by address + distance.
with dpe as (
    select * from {{ ref('stg_ademe__dpe') }}
    where not is_replaced
      and energy_class in ('A', 'B', 'C', 'D', 'E', 'F', 'G')
      and dpe_date is not null
),

links as (
    select * from {{ ref('stg_bdnb__building_links') }}
),

via_dpe as (
    select l.link_key as dpe_id, l.building_id, 'bdnb_dpe_link' as building_link
    from links as l
    where l.link_type = 'dpe'
),

via_rnb as (
    select d.dpe_id, l.building_id, 'rnb_id' as building_link
    from dpe as d
    join links as l on l.link_type = 'rnb' and l.link_key = d.rnb_id
    where d.dpe_id not in (select dpe_id from via_dpe)
),

building_of_dpe as (
    select * from via_dpe
    union all
    select * from via_rnb
)

select
    d.*,
    b.building_id,
    coalesce(b.building_link, 'none') as building_link
from dpe as d
left join building_of_dpe as b using (dpe_id)
