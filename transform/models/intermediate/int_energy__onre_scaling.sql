-- Our Île-de-France F/G share vs the official ONRE figure, and the factor that
-- scales ours up (or down) to ONRE's level. One row.
-- Decision D44 (option C): the app shows a RANGE per area, from our own
-- estimate (low end) to the ONRE-scaled estimate (high end), because we know
-- our DPE-based shares are probably too low (selection of which homes get a
-- DPE) but do not know whether the error is the same in every area.
with communes as (
    select * from {{ ref('int_commune__energy') }}
),

raw_dpe as (
    select avg((energy_class in ('F', 'G'))::int) as raw_dpe_fg_share
    from {{ ref('int_dpe__unique') }}
    where dpe_scope in ('flat', 'house')
)

select
    {{ var('onre_idf_fg_share') }}                                                as onre_fg_share,
    (select raw_dpe_fg_share from raw_dpe)                                        as raw_dpe_fg_share,
    sum(fg_share_reweighted_unshrunk * main_residences) / sum(main_residences)    as reweighted_fg_share,
    sum(fg_share * main_residences) / sum(main_residences)                        as model_fg_share,
    {{ var('onre_idf_fg_share') }} / (sum(fg_share * main_residences) / sum(main_residences)) as onre_scaling_factor,
    sum(dpe_count)                                                                as dpe_count,
    count(*)                                                                      as communes
from communes
