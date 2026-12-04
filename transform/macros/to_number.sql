{#- Parse a raw VARCHAR number into DOUBLE.
    Accepts French decimal commas ("1234,5") as well as points; blanks and
    unparseable values become NULL instead of failing the build. -#}
{% macro to_number(column) -%}
    try_cast(replace(nullif(trim({{ column }}), ''), ',', '.') as double)
{%- endmacro %}

{#- Strip accents and upper-case, for comparing names across sources. -#}
{% macro normalise_text(column) -%}
    upper(strip_accents(trim({{ column }})))
{%- endmacro %}

{#- Harmonised construction period shared by the census and the DPE.
    The census uses 1919/1945/1970/1990/2005 boundaries, the DPE
    1948/1974/1988/2000/2005/2012: we keep the 5 periods both can express. -#}
{% macro period_from_year(year) -%}
    case
        when {{ year }} is null then null
        when {{ year }} < 1946 then 'before_1946'
        when {{ year }} <= 1970 then '1946_1970'
        when {{ year }} <= 1990 then '1971_1990'
        when {{ year }} <= 2005 then '1991_2005'
        else '2006_and_later'
    end
{%- endmacro %}

{#- The département codes of this run as a SQL list: '75','77',...
    All 8 IDF départements (var idf_departements), or the subset in the
    VCL_DEPARTEMENTS environment variable for a sample run, e.g. CI on 94
    (decision D57). The same variable scopes the Python ingestion. -#}
{% macro idf_departements_sql() -%}
    {%- set scope = env_var('VCL_DEPARTEMENTS', '') | trim -%}
    {%- set codes = var('idf_departements') -%}
    {%- if scope -%}
        {%- set codes = [] -%}
        {%- for code in scope.split(',') if code | trim -%}
            {%- if code | trim not in var('idf_departements') -%}
                {{ exceptions.raise_compiler_error("VCL_DEPARTEMENTS: " ~ code ~ " is not an Île-de-France département") }}
            {%- endif -%}
            {%- do codes.append(code | trim) -%}
        {%- endfor -%}
    {%- endif -%}
    {{ "'" ~ codes | join("','") ~ "'" }}
{%- endmacro %}

{#- Heating energy in common categories, from ADEME ("Gaz naturel",
    "Réseau de Chauffage urbain", ...) or BDNB ("gaz", "reseau de chaleur", ...)
    labels. Order matters: LPG labels must be tested before "gaz". -#}
{% macro heating_category(column) -%}
    case
        when {{ column }} is null then null
        when {{ normalise_text(column) }} similar to '.*(GPL|BUTANE|PROPANE).*' then 'lpg'
        when {{ normalise_text(column) }} like '%GAZ%' then 'gas'
        when {{ normalise_text(column) }} like '%ELECTRICIT%' then 'electricity'
        when {{ normalise_text(column) }} similar to '.*(RESEAU|URBAIN).*' then 'district_heating'
        when {{ normalise_text(column) }} like '%FIOUL%' then 'oil'
        when {{ normalise_text(column) }} like '%BOIS%' then 'wood'
        else 'other'
    end
{%- endmacro %}

{#- Map a DPE / BDNB construction-period label to the harmonised period. -#}
{% macro period_from_dpe_label(column) -%}
    case {{ column }}
        when 'avant 1948' then 'before_1946'
        when '1948-1974' then '1946_1970'
        when '1975-1977' then '1971_1990'
        when '1978-1982' then '1971_1990'
        when '1983-1988' then '1971_1990'
        when '1989-2000' then '1991_2005'
        when '2001-2005' then '1991_2005'
        when '2006-2012' then '2006_and_later'
        when '2013-2021' then '2006_and_later'
        when 'après 2021' then '2006_and_later'
    end
{%- endmacro %}

{#- One row per sale from DVF lines of the given natures (see int_sales__residential). -#}
{% macro one_row_per_sale(natures) -%}
with lines as (
    select * from {{ ref('stg_dvf__mutations') }}
),

per_sale as (
    select
        mutation_id,
        bool_and(mutation_nature in ({{ natures }}))                     as all_lines_in_scope,
        count(*) filter (where premises_type in ('flat', 'house'))        as dwelling_lines,
        count(*) filter (where premises_type = 'commercial')              as commercial_lines,
        count(*) filter (where premises_type = 'outbuilding')             as outbuilding_count,
        count(distinct parcel_id)                                         as parcel_count,
        count(distinct transaction_price_eur)                             as distinct_prices,
        max(transaction_price_eur)                                        as price_eur,         -- repeated on every line: taken ONCE
        min(mutation_date)                                                as sale_date
    from lines
    group by mutation_id
),

main_dwelling as (
    -- The single flat/house line carries the dwelling's surface, rooms and location.
    select * from lines
    where premises_type in ('flat', 'house')
    qualify count(*) over (partition by mutation_id) = 1
)

select
    s.mutation_id,
    s.sale_date,
    year(s.sale_date)                                         as sale_year,
    s.price_eur,
    d.premises_type                                           as property_type,
    d.built_surface_m2                                        as surface_m2,
    s.price_eur / nullif(d.built_surface_m2, 0)               as price_per_m2,
    d.main_rooms,
    s.outbuilding_count,
    s.parcel_count,
    d.land_surface_m2,
    d.commune_code,
    d.department_code,
    d.parcel_id,
    nullif(ltrim(d.street_number, '0'), '')                   as street_number,
    d.street_name,
    d.postcode,
    d.longitude,
    d.latitude
from per_sale as s
join main_dwelling as d using (mutation_id)
where s.all_lines_in_scope
  and s.dwelling_lines = 1
  and s.commercial_lines = 0
  and s.distinct_prices = 1
{%- endmacro %}
