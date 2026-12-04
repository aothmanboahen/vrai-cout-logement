# Assumptions of the cost model

Every number the model assumes is a dbt var in [`transform/dbt_project.yml`](../transform/dbt_project.yml). The app will expose the cost and affordability ones (Phase 5). Values were checked on **2026-12-02**. "Secondary" means the figure was read in a publication that cites the official source, not in the source itself.

To change one for a run: `dbt build --vars '{loan_rate_annual: 0.04}'`.

## Cleaning and matching

| Var | Default | Why |
|---|---|---|
| `min_surface_m2` / `max_surface_m2` | 9 / 300 | Brief. 9 m² is the legal minimum for a dwelling. |
| `min_price_m2` / `max_price_m2` | 500 / 30,000 €/m² | Brief test bounds. DVF holds non-market transfers (symbolic sales, family deals, life annuities) that cannot be identified; without these bounds, Paris flats kept €63/m². |
| `price_m2_lower_quantile` / `upper` | 0.01 / 0.99 | Brief, per département × year × **property type** (deviation, see PROGRESS D34). |
| `dpe_lookback_months` | 24 | Brief. |
| `dpe_flat_surface_tolerance_m2` | 2 | Brief. |
| `dpe_fallback_radius_m` | 20 | Brief. |
| `dpe_model_training_rows` / `test_share` / `seed` | 600,000 / 0.2 / 42 | Speed and reproducibility; accuracy is stable at this size. |
| `energy_shrinkage_strength` | 30 | Pseudo-count: an area with 30 effective DPEs is weighted half itself, half its département. A modelling choice, not a sourced figure. |
| `energy_interval_z` | 1.96 | ~95% normal interval (approximate). |

## Commute engine

Not a dbt var: these are arguments of `python -m commute.travel_times` (see [`commute/README.md`](../commute/README.md)). Checked on **2026-12-04**.

| Argument | Default | Source | Confidence |
|---|---|---|---|
| `--walking-speed` | 4.6 km/h | Bohannon RW (1997), "Comfortable and maximum walking speed of adults aged 20-79 years", *Age and Ageing* 26(1):15-19, doi:10.1093/ageing/26.1.15: mean comfortable speed 127.2-146.2 cm/s across age-sex groups; we take the slowest group (127.2 cm/s = 4.58 km/h). Values read in the abstract. r5py's default (3.6 km/h) is below every group. | High for the range; the choice of the slowest group is ours (conservative). |
| `--max-hours` | 4 | Ours: beyond 4 h one way there is no practical commute (D51). | — |
| `--start` / `--end` | 07:30 / 09:00 | Brief: every minute in the morning peak, median kept. | — |

## True 10-year cost

| Var | Default | Source | Confidence |
|---|---|---|---|
| `horizon_years` | 10 | Brief | — |
| `buying_costs_share_existing` | 0.08 | IDF transfer tax 6.3185% since April 2025 + notary fees; guides give 7–9% ([ry-immobilier](https://ry-immobilier.fr/actualite/frais-notaire-idf-2026/), [hagnere-patrimoine](https://www.hagnere-patrimoine.fr/guides-patrimoine/investissement-immobilier/frais-de-notaire-2026)) | Secondary |
| `navigo_monthly_eur` | 90.80 | [IDFM 2026 tariffs](https://www.iledefrance-mobilites.fr/en/tarifs-titre-de-transport-en-commun-2026), from 1 Jan 2026 | Official |
| `navigo_paid_months_per_year` | 11 | IDFM: the annual pass is 11 monthly payments for 12 months | Official |
| `employer_transit_reimbursement_share` | 0.50 | Employers must reimburse at least half of the pass (labour code, stated by IDFM) | Official |
| `commute_days_per_year` | 225 | 365 − 104 weekend days − 25 days statutory leave − 11 public holidays | Derived |
| `energy_price_eur_per_kwh.electricity` | 0.1940 | Regulated tariff (TRVE), base option, 1 Feb 2026 ([CRE](https://www.cre.fr/consommateurs/comprendre-les-tarifs-reglementes-de-vente-delectricite-trve.html)) | Official |
| `energy_price_eur_per_kwh.gas` | 0.1690 | CRE benchmark price (prix repère), heating use, December 2026 ([CRE](https://www.cre.fr/consommateurs/prix-reperes-et-references/prix-repere-de-vente-de-gaz-naturel-a-destination-des-clients-residentiels.html)); per kWh, subscription excluded | Official |
| `energy_price_eur_per_kwh.oil` | 0.1624 | €1.6236/litre, ministry (DGEC) weekly survey of 20 Nov 2026 ([datesetdroits](https://www.datesetdroits.fr/logement-energie/prix-fioul-domestique/)), ÷ 10 kWh per litre | Official price, secondary citation |
| `energy_price_eur_per_kwh.district_heating` | 0.110 | Average price per network in 2023 ([UNPI study, June 2025](https://www.unpi.org/files/Etude_UNPI_-_RCU_-_juin_2025.pdf)); no 2025 national figure published | Secondary, dated |
| `energy_price_eur_per_kwh.wood` | 0.093 | Pellets, [7monÉnergie barometer](https://7monenergie.fr/barometre-prix-energies/), August 2026 | Secondary |
| `energy_price_eur_per_kwh.lpg` | 0.175 | Propane, same barometer | Secondary |
| `energy_price_eur_per_kwh.other` | 0.1940 | Unknown or rare energies: electricity price | Assumption |

Each area's price per kWh mixes these prices with its heating mix, measured on its DPEs and shrunk toward the département (`int_commune__heating_price`). Simplification: the main heating energy's price is applied to all of a home's energy (lighting and appliances are electric in reality).
| `renovation_cost_eur_m2_low` / `high` | 200 / 450 €/m² | ADEME's observed range of energy-renovation costs, via [Pretto](https://www.pretto.fr/proprietaire/valorisation-immobiliere/travaux-renovation-energetique/). Cross-check: Anah's major renovations averaged €59,474 per home in 2025 | Secondary |
| `clay_high_flag_share` | 0.5 | Flag an area when at least half its buildings are on high clay hazard. A modelling choice. | — |
| kWh/m²/year per class | measured | Median final energy per class and property type on IDF 2021-method DPEs (`int_energy__class_consumption`) | Our data |

## Affordability

| Var | Default | Source | Confidence |
|---|---|---|---|
| `gross_salary_eur_year` | 40,000 | Brief (reference profile) | — |
| `net_salary_eur_month` | 2,600 | Brief: €40k gross ≈ €2,600 net/month | Brief |
| `max_debt_ratio` | 0.35 | Brief (HCSF lending rule) | Brief |
| `loan_years` | 25 | Brief | — |
| `loan_rate_annual` | 0.0357 | Average 25-year rate, October 2026, Observatoire Crédit Logement/CSA, via [toutsurmesfinances](https://www.toutsurmesfinances.com/argent/a/taux-de-credit-immobilier-taux-immobilier-et-historique); November not yet published | Secondary |

## Benchmark

| Var | Default | Source | Confidence |
|---|---|---|---|
| `onre_idf_fg_share` (also sets the high end of the F/G range, D44) | 0.174 | SDES/ONRE, *Le parc de logements par classe de performance énergétique au 1er janvier 2025*, F/G share of IDF main residences, as cited by the State's regional office [DRIEAT](https://www.drieat.ile-de-france.developpement-durable.gouv.fr/chiffres-du-batiment-francilien-bilan-du-4e-a13456.html?lang=fr) | Official, cited |
