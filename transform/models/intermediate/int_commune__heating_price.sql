-- Expected energy price (EUR per kWh of final energy) per area and property
-- type, from the area's heating mix and one price per heating energy (dbt var
-- energy_price_eur_per_kwh, sources in docs/assumptions.md). Decision D45.
--
-- Heating mix = shares of main heating energies among the area's DPEs, shrunk
-- toward the département mix like the energy classes (same strength k), so
-- small samples do not swing the price.
-- Simplification: the main heating energy's price is applied to all of a
-- home's final energy (lighting and appliances are always electric in reality).
{% set prices = var('energy_price_eur_per_kwh') %}
with dpe as (
    select
        commune_code,
        department_code,
        dpe_scope as property_type,
        coalesce({{ heating_category('main_heating_energy') }}, 'other') as heating
    from {{ ref('int_dpe__unique') }}
    where dpe_scope in ('flat', 'house')
),

priced as (
    select
        *,
        case heating
            {% for energy, price in prices.items() if energy != 'other' %}
            when '{{ energy }}' then {{ price }}
            {% endfor %}
            else {{ prices['other'] }}
        end as price_eur_per_kwh
    from dpe
),

by_commune as (
    select commune_code, property_type, count(*) as n, avg(price_eur_per_kwh) as commune_price,
           avg((heating = 'electricity')::int) as commune_electric_share
    from priced
    group by all
),

by_department as (
    select department_code, property_type, avg(price_eur_per_kwh) as department_price,
           avg((heating = 'electricity')::int) as department_electric_share
    from priced
    group by all
),

grid as (
    select c.commune_code, c.department_code, t.property_type
    from {{ ref('stg_insee__cog') }} as c
    cross join (select unnest(['flat', 'house']) as property_type) as t
)

select
    g.commune_code,
    g.property_type,
    coalesce(b.n, 0)                                                          as dpe_count,
    (coalesce(b.n, 0) * coalesce(b.commune_price, 0) + {{ var('energy_shrinkage_strength') }} * d.department_price)
        / (coalesce(b.n, 0) + {{ var('energy_shrinkage_strength') }})          as expected_price_eur_per_kwh,
    (coalesce(b.n, 0) * coalesce(b.commune_electric_share, 0) + {{ var('energy_shrinkage_strength') }} * d.department_electric_share)
        / (coalesce(b.n, 0) + {{ var('energy_shrinkage_strength') }})          as electric_heating_share
from grid as g
join by_department as d using (department_code, property_type)
left join by_commune as b using (commune_code, property_type)
