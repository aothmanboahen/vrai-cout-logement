-- Held-out quality of the energy-class estimator (layer 3), from DPEs never
-- seen in training:
--   accuracy             : predicted class = true class
--   within_one_accuracy  : off by at most one class (e.g. E predicted for D)
--   fg_precision/recall  : on the question that matters for renovation, "F or G?"
--   majority_baseline    : accuracy of always predicting the most common class
with holdout as (
    select
        true_class,
        predicted_class,
        abs(ascii(true_class) - ascii(predicted_class)) as class_distance
    from {{ ref('int_dpe__estimates') }}
    where role = 'holdout'
),

majority as (
    select count(*) as n from holdout group by true_class order by n desc limit 1
)

select
    count(*)                                                                as holdout_rows,
    avg((true_class = predicted_class)::int)                                as accuracy,
    avg((class_distance <= 1)::int)                                         as within_one_accuracy,
    sum((predicted_class in ('F', 'G') and true_class in ('F', 'G'))::int)
        / nullif(sum((predicted_class in ('F', 'G'))::int), 0)              as fg_precision,
    sum((predicted_class in ('F', 'G') and true_class in ('F', 'G'))::int)
        / nullif(sum((true_class in ('F', 'G'))::int), 0)                   as fg_recall,
    (select n from majority) / count(*)                                     as majority_baseline
from holdout
