-- THE TRUE 10-YEAR COST of buying a typical home, per area and property type.
-- Every assumption is a dbt var (docs/assumptions.md), exposed in the app later.
-- All money in EUR, horizon = horizon_years. Estimates, labelled as such.
--
--   purchase      = reference surface x area median price/m2, + buying costs (%)
--   commute money = horizon x yearly transit pass x (1 - employer reimbursement)
--                   (the Navigo pass has one price for all zones)
--   commute time  = HOURS, never euros, to the nearest hub in time; NULL with
--                   commute_status 'over_max_time' when no hub is within 4 h (D51)
--   energy        = surface x expected kWh/m2/year x expected EUR/kWh x horizon:
--                   kWh mixes the IDF median use of each class with the area's
--                   reweighted class shares; EUR/kWh mixes one price per heating
--                   energy with the area's heating mix (int_commune__heating_price)
--   renovation    = surface x F/G share x renovation cost/m2, a LOW-HIGH range
--                   (estimate). The F/G range spans our DPE-based estimate and the
--                   same estimate scaled to the official ONRE level (decision D44,
--                   option C): ours is probably too low, ONRE's regional level may
--                   not hold in every area, so we show both ends.
--   climate risk  = FLAGS only, no euro figure
--   affordability = can a buyer on gross_salary_eur_year borrow enough?
--                   monthly capacity = net salary x max debt ratio,
--                   max loan = annuity present value over loan_years at loan_rate
-- Reference surface: the IDF median surface of the property type in fct_sales,
-- so every area is compared on the same home; the app will let the user change it.
with prices as (
    select * from {{ ref('mart_commune_prices') }}
),

reference_surface as (
    select property_type, median(surface_m2) as reference_surface_m2
    from {{ ref('fct_sales') }}
    group by property_type
),

energy as (
    select * from {{ ref('int_commune__energy') }}
),

kwh as (
    select * from {{ ref('int_energy__class_consumption') }}
),

scaling as (
    select onre_scaling_factor from {{ ref('int_energy__onre_scaling') }}
),

heating_price as (
    select * from {{ ref('int_commune__heating_price') }}
),

kwh_wide as (
    select
        property_type,
        {% for c in ['A', 'B', 'C', 'D', 'E', 'F', 'G'] %}
        max(median_final_kwh_m2_year) filter (where energy_class = '{{ c }}') as kwh_{{ c | lower }}{{ "," if not loop.last }}
        {% endfor %}
    from kwh
    group by property_type
),

commune as (
    select * from {{ ref('dim_commune') }}
),

commute as (
    select
        commune_code,
        min(travel_time_minutes) as best_hub_minutes,
        case when min(travel_time_minutes) is null then 'over_max_time' else 'ok' end
                                 as commute_status
    from {{ ref('mart_commute') }}
    group by commune_code
),

base as (
    select
        p.commune_code,
        p.property_type,
        r.reference_surface_m2,
        p.median_price_m2,
        p.price_source,
        p.sales_count,
        e.fg_share,
        e.fg_share_low,
        e.fg_share_high,
        least(1, e.fg_share * s.onre_scaling_factor)                         as fg_share_onre_scaled,
        least(e.fg_share_low, least(1, e.fg_share_low * s.onre_scaling_factor))   as fg_range_low,
        greatest(e.fg_share_high, least(1, e.fg_share_high * s.onre_scaling_factor)) as fg_range_high,
        e.dpe_count,
        h.expected_price_eur_per_kwh,
        h.electric_heating_share,
        {% for c in ['a', 'b', 'c', 'd', 'e', 'f', 'g'] %}
        e.share_{{ c }} * k.kwh_{{ c }}{{ " +" if not loop.last }}
        {% endfor %}                                                         as expected_kwh_m2_year,
        c.clay_high_flag,
        c.flood_zone_flag,
        c.flood_high_probability_flag,
        m.best_hub_minutes,
        m.commute_status
    from prices as p
    join reference_surface as r using (property_type)
    left join energy as e using (commune_code)
    left join kwh_wide as k using (property_type)
    left join commune as c using (commune_code)
    left join commute as m using (commune_code)
    left join heating_price as h using (commune_code, property_type)
    cross join scaling as s
),

costs as (
    select
        *,
        reference_surface_m2 * median_price_m2                                       as purchase_price_eur,
        reference_surface_m2 * median_price_m2 * {{ var('buying_costs_share_existing') }} as buying_costs_eur,
        -- ::double: constant-only arithmetic is DECIMAL in DuckDB, read as Decimal from Parquet
        ({{ var('horizon_years') }} * {{ var('navigo_monthly_eur') }} * {{ var('navigo_paid_months_per_year') }}
            * (1 - {{ var('employer_transit_reimbursement_share') }}))::double        as commute_money_eur,
        -- 2 one-way trips per working day
        case when best_hub_minutes is not null
             then {{ var('horizon_years') }} * {{ var('commute_days_per_year') }} * 2 * best_hub_minutes / 60
        end                                                                          as commute_time_hours,
        reference_surface_m2 * expected_kwh_m2_year * expected_price_eur_per_kwh
            * {{ var('horizon_years') }}                                             as energy_cost_eur,
        reference_surface_m2 * fg_range_low * {{ var('renovation_cost_eur_m2_low') }} as renovation_provision_low_eur,
        reference_surface_m2 * fg_range_high * {{ var('renovation_cost_eur_m2_high') }} as renovation_provision_high_eur
    from base
),

affordability as (
    select
        ({{ var('net_salary_eur_month') }} * {{ var('max_debt_ratio') }})::double    as max_monthly_payment_eur,
        {{ var('net_salary_eur_month') }} * {{ var('max_debt_ratio') }}
            * (1 - pow(1 + {{ var('loan_rate_annual') }} / 12, -12 * {{ var('loan_years') }}))
            / ({{ var('loan_rate_annual') }} / 12)                                    as max_loan_eur
)

select
    c.commune_code,
    c.property_type,
    c.reference_surface_m2,
    c.median_price_m2,
    c.price_source,
    c.sales_count,
    c.purchase_price_eur,
    c.buying_costs_eur,
    c.commute_money_eur,
    c.commute_time_hours,
    c.commute_status,
    c.expected_kwh_m2_year,
    c.expected_price_eur_per_kwh,
    c.electric_heating_share,
    c.energy_cost_eur,
    c.fg_share,
    c.fg_share_low,
    c.fg_share_high,
    c.fg_share_onre_scaled,
    c.fg_range_low,
    c.fg_range_high,
    c.dpe_count,
    c.renovation_provision_low_eur,
    c.renovation_provision_high_eur,
    c.purchase_price_eur + c.buying_costs_eur + c.commute_money_eur + c.energy_cost_eur
        + c.renovation_provision_low_eur                                              as true_cost_low_eur,
    c.purchase_price_eur + c.buying_costs_eur + c.commute_money_eur + c.energy_cost_eur
        + c.renovation_provision_high_eur                                             as true_cost_high_eur,
    c.clay_high_flag,
    c.flood_zone_flag,
    c.flood_high_probability_flag,
    a.max_monthly_payment_eur,
    a.max_loan_eur,
    c.purchase_price_eur + c.buying_costs_eur <= a.max_loan_eur                       as is_affordable_without_deposit,
    true                                                                              as is_estimate
from costs as c
cross join affordability as a
