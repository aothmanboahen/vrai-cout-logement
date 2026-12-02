-- One row per OFF-PLAN sale (VEFA: "Vente en l'état futur d'achèvement").
-- Kept apart from existing homes (decision D33): new builds have different
-- prices, ~2-3% buying costs instead of ~8%, and no DPE before the sale.
-- Not used in fct_sales or commune price medians. Same one-row-per-sale rules
-- as int_sales__residential.
{{ one_row_per_sale("'Vente en l''état futur d''achèvement'") }}
