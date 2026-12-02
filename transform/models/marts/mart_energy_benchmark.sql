-- Île-de-France share of F/G homes: our estimate vs the official ONRE figure.
--   onre_fg_share        : SDES/ONRE, main residences, 1 January 2025 (17.4%)
--   raw_dpe_fg_share     : plain share among 2021-method DPEs (sales and rentals)
--   reweighted_fg_share  : DPE mix reweighted to the census stock, before shrinkage
--   model_fg_share       : the shrunk commune shares used in the app, weighted by
--                          main residences
-- The gap is in percentage points (pp). Both sides are estimates; ONRE uses its
-- own model on DPEs up to its reference date, ours runs Jul 2021 - Nov 2026.
with communes as (
    select * from {{ ref('int_commune__energy') }}
),

raw_dpe as (
    select avg((energy_class in ('F', 'G'))::int) as raw_dpe_fg_share
    from {{ ref('int_dpe__unique') }}
    where dpe_scope in ('flat', 'house')
)

select
    'Île-de-France'                                                         as area,
    {{ var('onre_idf_fg_share') }}                                          as onre_fg_share,
    (select raw_dpe_fg_share from raw_dpe)                                  as raw_dpe_fg_share,
    sum(fg_share_reweighted_unshrunk * main_residences) / sum(main_residences) as reweighted_fg_share,
    sum(fg_share * main_residences) / sum(main_residences)                  as model_fg_share,
    100 * (sum(fg_share * main_residences) / sum(main_residences) - {{ var('onre_idf_fg_share') }}) as gap_vs_onre_pp,
    sum(dpe_count)                                                          as dpe_count,
    count(*)                                                                as communes
from communes
