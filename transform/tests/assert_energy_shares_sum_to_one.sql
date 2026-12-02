-- The reweighted, shrunk class shares of each area must sum to 1.
select commune_code, share_a + share_b + share_c + share_d + share_e + share_f + share_g as total
from {{ ref('int_commune__energy') }}
where abs(share_a + share_b + share_c + share_d + share_e + share_f + share_g - 1) > 1e-9
