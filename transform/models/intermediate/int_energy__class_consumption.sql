-- Typical final energy use (kWh per m2 per year, 5 uses) for each energy class
-- and property type, measured on IDF 2021-method DPEs (median, robust to
-- outliers). Used by mart_true_cost instead of a hand-made table.
select
    energy_class,
    dpe_scope                                         as property_type,
    count(*)                                          as dpe_count,
    median(final_energy_kwh_m2_year)                  as median_final_kwh_m2_year,
    quantile_cont(final_energy_kwh_m2_year, 0.25)     as p25_final_kwh_m2_year,
    quantile_cont(final_energy_kwh_m2_year, 0.75)     as p75_final_kwh_m2_year
from {{ ref('int_dpe__unique') }}
where dpe_scope in ('flat', 'house')
  and final_energy_kwh_m2_year > 0
group by all
