-- Every residential sale is either kept (int_sales__cleaned) or removed with a
-- reason (audit_sales__removed): nothing silently lost, nothing counted twice.
with counts as (
    select
        (select count(*) from {{ ref('int_sales__residential') }}) as residential,
        (select count(*) from {{ ref('int_sales__cleaned') }})     as kept,
        (select count(*) from {{ ref('audit_sales__removed') }})   as removed,
        (select count(*) from {{ ref('fct_sales') }})              as fct
)
select * from counts
where residential <> kept + removed or kept <> fct
