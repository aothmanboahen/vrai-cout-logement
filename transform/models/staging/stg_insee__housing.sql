-- Census 2023: main residences per IDF area x dwelling type x harmonised
-- construction period. Used to reweight DPE samples to the real housing stock.
-- Counts are Insee weighted estimates (hence decimals). The cumulative bucket
-- Y_LT2021 ("before 2021") and totals are excluded so periods sum to the total.
with census as (
    select * from {{ source('raw', 'insee_rp_logement') }}
    where GEO_OBJECT in ('COM', 'ARM')
      and left(GEO, 2) in ({{ idf_departements_sql() }})
      and GEO <> '75056'  -- Paris is kept as its 20 arrondissements: counting both doubles Paris
      and OCS = 'DW_MAIN'
      and NOC = '_T' and NOR = '_T' and TSH = '_T' and LIFT = '_T' and L_STAY = '_T'
      and TDW in ('1', '2')
      and BUILD_END in ('Y_LT1919', 'Y1919T1945', 'Y1946T1970', 'Y1971T1990', 'Y1991T2005', 'Y2006TAAAA')
)

select
    GEO                                                   as commune_code,
    case TDW when '1' then 'house' when '2' then 'flat' end as property_type,
    case BUILD_END
        when 'Y_LT1919' then 'before_1946'
        when 'Y1919T1945' then 'before_1946'
        when 'Y1946T1970' then '1946_1970'
        when 'Y1971T1990' then '1971_1990'
        when 'Y1991T2005' then '1991_2005'
        when 'Y2006TAAAA' then '2006_and_later'
    end                                                   as construction_period,
    sum({{ to_number('OBS_VALUE') }})                     as main_residences
from census
group by all
