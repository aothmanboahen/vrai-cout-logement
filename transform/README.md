# transform/

The dbt project (`dbt-duckdb`): staging → intermediate → marts, with tests and docs. Rebuilds raw DVF rows into **one row per sale** (the repeated-price trap), matches energy ratings to sales, and builds the marts the app reads (`fct_sales`, `dim_commune`, `mart_commune_prices`, `mart_commute`, `mart_true_cost`).

Built in Phase 2. Run with `make transform`.
