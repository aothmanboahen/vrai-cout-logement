-- All the ways a DVF sale or an ADEME DPE can be attached to a BDNB building,
-- in one long table: (building_id, link_type, link_key).
--   parcel : cadastral parcel id (14 chars, same format as DVF id_parcelle)
--   dpe    : DPE id, as matched by CSTB (address + geocoding)
--   rnb    : national building id (RNB), as carried by ADEME DPEs
select distinct
    batiment_groupe_id as building_id,
    'parcel'           as link_type,
    parcelle_id        as link_key
from {{ source('raw', 'bdnb_rel_batiment_groupe_parcelle') }}

union all

select distinct
    batiment_groupe_id,
    'dpe',
    identifiant_dpe
from {{ source('raw', 'bdnb_rel_batiment_groupe_dpe_logement') }}

union all

select distinct
    c.batiment_groupe_id,
    'rnb',
    r.rnb_id
from {{ source('raw', 'bdnb_rel_batiment_construction_rnb') }} as r
join {{ source('raw', 'bdnb_batiment_construction') }} as c using (batiment_construction_id)
where nullif(r.rnb_id, '') is not null
