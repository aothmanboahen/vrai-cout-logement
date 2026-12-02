-- Île-de-France share of F/G homes: our estimate vs the official ONRE figure.
--   onre_fg_share        : SDES/ONRE, main residences, 1 January 2025 (17.4%)
--   raw_dpe_fg_share     : plain share among 2021-method DPEs (sales and rentals)
--   reweighted_fg_share  : DPE mix reweighted to the census stock, before shrinkage
--   model_fg_share       : the shrunk area shares, weighted by main residences
--   onre_scaling_factor  : ONRE / model, used for the high end of the app's range
-- The gap is in percentage points (pp). Both sides are estimates; ONRE uses its
-- own model on DPEs up to its reference date, ours runs Jul 2021 - Nov 2026.
select
    'Île-de-France'                              as area,
    onre_fg_share,
    raw_dpe_fg_share,
    reweighted_fg_share,
    model_fg_share,
    100 * (model_fg_share - onre_fg_share)       as gap_vs_onre_pp,
    onre_scaling_factor,
    dpe_count,
    communes
from {{ ref('int_energy__onre_scaling') }}
