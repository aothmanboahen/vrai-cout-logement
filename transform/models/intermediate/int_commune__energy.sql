-- DPE FIX, layer 4: energy-class mix of each commune's HOUSING STOCK.
--
-- Layer 1 (reframing): DPEs are mandatory at every sale and rental, so the
-- DPE sample describes homes that change hands, close to our buyers' market,
-- not the whole stock. Its mix is skewed: e.g. more small rented flats.
-- To describe the stock, each commune's DPE mix is REWEIGHTED to the census
-- (main residences by property type x construction period, 10 strata):
--     share_c = sum over strata s of  w_s * p_c,s
-- with w_s the census share of stratum s in the commune and p_c,s the share
-- of class c among the commune's DPEs in that stratum. A stratum with no DPE
-- in the commune borrows the département's p_c,s.
--
-- Small samples: the effective sample size n_eff = 1 / sum(w_s^2 / n_s)
-- (Kish) measures how much information the reweighted share carries. Shares
-- are then shrunk toward the département value with strength k:
--     shrunk = (n_eff * commune + k * département) / (n_eff + k)
-- and an approximate interval is shrunk +/- z * sqrt(shrunk (1 - shrunk) / (n_eff + k)).
-- Every figure carries its DPE count. Estimates, labelled as such downstream.
with dpe as (
    select commune_code, department_code, dpe_scope as property_type, construction_period, energy_class
    from {{ ref('int_dpe__unique') }}
    where dpe_scope in ('flat', 'house')
      and construction_period is not null
      and commune_code in (select commune_code from {{ ref('stg_insee__cog') }})
),

census as (
    select
        h.commune_code,
        c.department_code,
        h.property_type,
        h.construction_period,
        h.main_residences,
        h.main_residences / sum(h.main_residences) over (partition by h.commune_code) as weight
    from {{ ref('stg_insee__housing') }} as h
    join {{ ref('stg_insee__cog') }} as c using (commune_code)
    where h.main_residences > 0
),

commune_strata as (
    select
        commune_code, property_type, construction_period,
        count(*)                                              as n,
        avg((energy_class = 'A')::int) as p_a, avg((energy_class = 'B')::int) as p_b,
        avg((energy_class = 'C')::int) as p_c, avg((energy_class = 'D')::int) as p_d,
        avg((energy_class = 'E')::int) as p_e, avg((energy_class = 'F')::int) as p_f,
        avg((energy_class = 'G')::int) as p_g
    from dpe
    group by all
),

department_strata as (
    select
        department_code, property_type, construction_period,
        avg((energy_class = 'A')::int) as p_a, avg((energy_class = 'B')::int) as p_b,
        avg((energy_class = 'C')::int) as p_c, avg((energy_class = 'D')::int) as p_d,
        avg((energy_class = 'E')::int) as p_e, avg((energy_class = 'F')::int) as p_f,
        avg((energy_class = 'G')::int) as p_g
    from dpe
    group by all
),

department_weights as (
    select
        department_code, property_type, construction_period,
        sum(main_residences) / sum(sum(main_residences)) over (partition by department_code) as weight
    from census
    group by department_code, property_type, construction_period
),

department_mix as (
    -- département-level reweighted mix: the shrinkage target
    select
        w.department_code,
        sum(w.weight * d.p_a) as dep_a, sum(w.weight * d.p_b) as dep_b, sum(w.weight * d.p_c) as dep_c,
        sum(w.weight * d.p_d) as dep_d, sum(w.weight * d.p_e) as dep_e, sum(w.weight * d.p_f) as dep_f,
        sum(w.weight * d.p_g) as dep_g
    from department_weights as w
    join department_strata as d using (department_code, property_type, construction_period)
    group by w.department_code
),

reweighted as (
    select
        c.commune_code,
        any_value(c.department_code)                                    as department_code,
        sum(c.main_residences)                                          as main_residences,
        coalesce(sum(s.n), 0)                                           as dpe_count,
        1 / nullif(sum(case when s.n > 0 then c.weight * c.weight / s.n end), 0) as n_eff,
        sum(case when s.n is null then c.weight else 0 end)             as weight_borrowed_from_department,
        sum(c.weight * coalesce(s.p_a, d.p_a)) as raw_a, sum(c.weight * coalesce(s.p_b, d.p_b)) as raw_b,
        sum(c.weight * coalesce(s.p_c, d.p_c)) as raw_c, sum(c.weight * coalesce(s.p_d, d.p_d)) as raw_d,
        sum(c.weight * coalesce(s.p_e, d.p_e)) as raw_e, sum(c.weight * coalesce(s.p_f, d.p_f)) as raw_f,
        sum(c.weight * coalesce(s.p_g, d.p_g)) as raw_g
    from census as c
    left join commune_strata as s using (commune_code, property_type, construction_period)
    left join department_strata as d using (department_code, property_type, construction_period)
    group by c.commune_code
),

shrunk as (
    select
        r.*,
        coalesce(r.n_eff, 0) as n_eff_or_zero,
        m.*  exclude (department_code)
    from reweighted as r
    join department_mix as m using (department_code)
),

final as (
    select
        commune_code,
        department_code,
        main_residences,
        dpe_count,
        n_eff_or_zero                                                    as effective_dpe_count,
        weight_borrowed_from_department,
        raw_f + raw_g                                                    as fg_share_reweighted_unshrunk,
        {% for c in ['a', 'b', 'c', 'd', 'e', 'f', 'g'] %}
        (n_eff_or_zero * raw_{{ c }} + {{ var('energy_shrinkage_strength') }} * dep_{{ c }})
            / (n_eff_or_zero + {{ var('energy_shrinkage_strength') }})   as share_{{ c }},
        {% endfor %}
        dep_f + dep_g                                                    as fg_share_department
    from shrunk
)

select
    *,
    share_f + share_g                                                    as fg_share,
    greatest(0, (share_f + share_g) - {{ var('energy_interval_z') }} * sqrt(
        (share_f + share_g) * (1 - (share_f + share_g)) / (effective_dpe_count + {{ var('energy_shrinkage_strength') }})
    ))                                                                   as fg_share_low,
    least(1, (share_f + share_g) + {{ var('energy_interval_z') }} * sqrt(
        (share_f + share_g) * (1 - (share_f + share_g)) / (effective_dpe_count + {{ var('energy_shrinkage_strength') }})
    ))                                                                   as fg_share_high
from final
