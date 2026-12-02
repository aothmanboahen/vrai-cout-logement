-- The F/G range shown in the app must contain our estimate and stay within [0, 1].
select commune_code, property_type, fg_range_low, fg_share, fg_range_high
from {{ ref('mart_true_cost') }}
where fg_share is not null
  and not (0 <= fg_range_low and fg_range_low <= fg_share and fg_share <= fg_range_high and fg_range_high <= 1)
