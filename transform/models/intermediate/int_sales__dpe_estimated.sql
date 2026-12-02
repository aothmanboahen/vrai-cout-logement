-- DPE FIX, layer 3 (output): estimated energy class for each cleaned sale that
-- has no matched DPE, with the classifier's probability for that class and its
-- probability that the home is F or G. Labelled as an estimate downstream
-- (energy_source = 'estimated' in fct_sales).
select
    row_id                  as mutation_id,
    predicted_class         as energy_class,
    predicted_probability   as energy_class_probability,
    probability_f_or_g
from {{ ref('int_dpe__estimates') }}
where role = 'sale'
