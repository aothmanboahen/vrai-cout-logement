"""French / English strings. French first: the app is for Île-de-France buyers.

Every visible string goes through t(key); a test checks both languages have
the same keys and the same {placeholders}.
"""

from typing import Any

import streamlit as st

LANGUAGES = {"fr": "Français", "en": "English"}

STRINGS: dict[str, dict[str, str]] = {
    # --- shell -----------------------------------------------------------------
    "app_title": {"fr": "Le vrai coût d'un logement", "en": "The true cost of a home"},
    "language": {"fr": "Langue", "en": "Language"},
    "page_where": {"fr": "Où puis-je vraiment acheter ?", "en": "Where can I really buy?"},
    "page_market": {"fr": "Le marché", "en": "The market"},
    "page_estimate": {"fr": "Estimer un bien", "en": "Estimate a home"},
    "page_metro": {"fr": "L'effet métro", "en": "The metro effect"},
    "data_source": {
        "fr": "Données : Release {release}, exportée le {exported}. {licence}",
        "en": "Data: Release {release}, exported on {exported}. {licence}",
    },
    "data_error": {
        "fr": "Impossible de charger les données depuis GitHub : {error}",
        "en": "Could not load the data from GitHub: {error}",
    },
    "estimate_badge": {
        "fr": "Estimations : chaque montant est une estimation, les fourchettes montrent l'incertitude.",
        "en": "Estimates: every amount is an estimate; ranges show the uncertainty.",
    },
    # --- page 1: inputs --------------------------------------------------------
    "where_intro": {
        "fr": "Deux appartements au même prix : l'un à 35 minutes de votre travail, l'autre à 70, "
        "et l'un demande 30 000 € de rénovation énergétique. Voici le vrai coût sur {years} ans.",
        "en": "Two flats at the same price: one 35 minutes from your job, the other 70, and one "
        "needs a €30,000 energy renovation. Here is the true cost over {years} years.",
    },
    "in_salary": {"fr": "Salaire net mensuel (€)", "en": "Net monthly salary (€)"},
    "in_salary_help": {
        "fr": "Après impôt à la source et cotisations, celui que les banques regardent.",
        "en": "After tax and contributions: the figure banks look at.",
    },
    "in_deposit": {"fr": "Apport (€)", "en": "Deposit (€)"},
    "in_rate": {"fr": "Taux du prêt (% par an)", "en": "Loan rate (% a year)"},
    "in_hub": {"fr": "Où travaillez-vous ?", "en": "Where do you work?"},
    "in_type": {"fr": "Type de logement", "en": "Type of home"},
    "flat": {"fr": "Appartement", "en": "Flat"},
    "house": {"fr": "Maison", "en": "House"},
    "in_surface": {"fr": "Surface (m²)", "en": "Size (m²)"},
    "in_commute": {
        "fr": "Trajet maximum (minutes, aller)",
        "en": "Maximum commute (minutes, one way)",
    },
    "budget_line": {
        "fr": "Vous pouvez emprunter environ **{loan}** sur {loan_years} ans ; avec l'apport, "
        "votre budget est de **{budget}** (frais de notaire compris). "
        "**{n}** communes sur {total} correspondent.",
        "en": "You can borrow about **{loan}** over {loan_years} years; with the deposit your "
        "budget is **{budget}** (buying costs included). **{n}** of {total} areas fit.",
    },
    "no_candidates": {
        "fr": "Aucune commune ne correspond : augmentez le budget, le trajet maximum, "
        "ou réduisez la surface.",
        "en": "No area fits: raise the budget or the maximum commute, or reduce the size.",
    },
    # --- page 1: map and top 10 -----------------------------------------------
    "map_title": {
        "fr": "Coût réel sur {years} ans, communes à votre portée",
        "en": "True {years}-year cost, areas within reach",
    },
    "map_caption": {
        "fr": "Plus c'est foncé, plus c'est cher. En gris : hors budget ou trajet trop long.",
        "en": "The darker, the more expensive. Grey: over budget or commute too long.",
    },
    "map_out": {"fr": "hors budget ou trop loin", "en": "over budget or too far"},
    "top_title": {
        "fr": "Les 10 communes les moins chères au vrai coût",
        "en": "The 10 cheapest areas at true cost",
    },
    "top_caption": {
        "fr": "La partie hachurée de la rénovation est l'incertitude : entre l'hypothèse basse "
        "et l'hypothèse haute.",
        "en": "The hatched part of renovation is the uncertainty: between the low and the "
        "high assumption.",
    },
    "c_purchase": {"fr": "Achat", "en": "Purchase"},
    "c_buying": {"fr": "Frais d'achat", "en": "Buying costs"},
    "c_commute": {"fr": "Transport", "en": "Commute"},
    "c_energy": {"fr": "Énergie", "en": "Energy"},
    "c_renovation": {"fr": "Rénovation (bas)", "en": "Renovation (low)"},
    "c_renovation_range": {"fr": "Rénovation (incertitude)", "en": "Renovation (uncertainty)"},
    "col_area": {"fr": "Commune", "en": "Area"},
    "col_total": {"fr": "Coût réel ({years} ans)", "en": "True cost ({years} years)"},
    "col_minutes": {"fr": "Trajet (min)", "en": "Commute (min)"},
    "col_hours": {"fr": "Heures de trajet ({years} ans)", "en": "Hours commuting ({years} years)"},
    "col_price_m2": {"fr": "Prix médian (€/m²)", "en": "Median price (€/m²)"},
    "col_price_source": {"fr": "Prix de", "en": "Price from"},
    "col_flags": {"fr": "Risques", "en": "Risks"},
    "src_commune": {"fr": "la commune", "en": "the area"},
    "src_department": {"fr": "le département (< 10 ventes)", "en": "the département (< 10 sales)"},
    "flag_clay": {"fr": "⚠ Argile (retrait-gonflement)", "en": "⚠ Clay (shrink-swell)"},
    "flag_flood": {"fr": "⚠ Zone inondable", "en": "⚠ Flood zone"},
    "flag_flood_high": {"fr": "⚠ Crue fréquente", "en": "⚠ Frequent flooding"},
    "flag_none": {"fr": "aucun signalé", "en": "none flagged"},
    "table_view": {"fr": "Voir le tableau", "en": "Show the table"},
    "hours_note": {
        "fr": "Le temps de trajet n'est pas converti en euros : il est affiché en heures.",
        "en": "Commute time is not turned into euros: it is shown in hours.",
    },
    # --- page 1: how it is calculated -------------------------------------------
    "how_title": {"fr": "Comment est-ce calculé ?", "en": "How is this calculated?"},
    "how_body": {
        "fr": """**Vrai coût sur {years} ans = achat + frais d'achat + transport + énergie + rénovation.**

- **Achat** : votre surface × prix médian au m² des ventes de la commune sur {window} mois (DVF). Moins de {min_sales} ventes : médiane du département.
- **Frais d'achat** : {buying} % du prix (ancien : droits de mutation, notaire).
- **Transport** : forfait Navigo à {navigo} €/mois, {navigo_months} mois payés par an, remboursé à {reimb} % par l'employeur. Même prix partout en Île-de-France.
- **Temps de trajet** : médiane des départs de 7 h 30 à 9 h un mardi normal ({day}), depuis le centre de population de la commune jusqu'au pôle choisi (r5py, horaires IDFM, marche à {walk} km/h). {days} jours travaillés par an, aller-retour. Affiché en heures, pas en euros.
- **Énergie** : consommation attendue au m² selon la répartition des étiquettes DPE de la commune, au prix de l'énergie de chauffage locale, sur {years} ans.
- **Rénovation** : part de logements F/G × {reno_low}-{reno_high} €/m². Fourchette : notre estimation basse et la même recalée sur le niveau officiel ONRE.
- **Budget** : mensualité maximale = {debt} % du salaire net, sur {loan_years} ans au taux choisi, plus l'apport. Les intérêts du prêt ne sont **pas** inclus dans le coût.
- **Risques climatiques** : signalés (argile, zone inondable), jamais chiffrés en euros.

Toutes les hypothèses et leurs sources : `docs/assumptions.md` et `transform/dbt_project.yml` du dépôt.""",
        "en": """**True {years}-year cost = purchase + buying costs + commute + energy + renovation.**

- **Purchase**: your size × the area's median price per m² over {window} months of sales (DVF). Under {min_sales} sales: the département median.
- **Buying costs**: {buying}% of the price (existing homes: transfer taxes, notary).
- **Commute**: Navigo pass at €{navigo}/month, {navigo_months} paid months a year, {reimb}% refunded by the employer. One price everywhere in Île-de-France.
- **Commute time**: median of departures from 7:30 to 9:00 on a normal Tuesday ({day}), from the area's population centre to your hub (r5py, IDFM timetables, walking at {walk} km/h). {days} working days a year, return trip. Shown in hours, not euros.
- **Energy**: expected use per m² from the area's mix of DPE energy classes, at the local heating energy price, over {years} years.
- **Renovation**: share of F/G homes × €{reno_low}-{reno_high}/m². Range: our low estimate and the same scaled to the official ONRE level.
- **Budget**: maximum monthly payment = {debt}% of net salary, over {loan_years} years at your rate, plus the deposit. Loan interest is **not** included in the cost.
- **Climate risks**: flagged (clay, flood zone), never turned into euros.

Every assumption and its source: `docs/assumptions.md` and `transform/dbt_project.yml` in the repository.""",
    },
    # --- page 2 ------------------------------------------------------------------
    "market_intro": {
        "fr": "Ventes de logements anciens en Île-de-France, juillet 2021 - juin 2026 (DVF), par trimestre.",
        "en": "Sales of existing homes in Île-de-France, July 2021 - June 2026 (DVF), per quarter.",
    },
    "findings_title": {"fr": "Trois constats", "en": "Three findings"},
    "finding_peak": {
        "fr": "**Les prix sont sous leur pic dans tous les départements**, appartements comme "
        "maisons : de -{low} % à -{high} % au m². La plupart des pics datent de 2022.",
        "en": "**Prices are below their peak in every département**, flats and houses alike: "
        "-{low}% to -{high}% per m². Most peaks were in 2022.",
    },
    "finding_volume": {
        "fr": "**Le nombre de ventes a été divisé par deux** : {first} au {first_q}, {low} au "
        "{low_q} (le creux), puis {last} au {last_q}.",
        "en": "**The number of sales halved**: {first} in {first_q}, {low} in {low_q} (the low), "
        "then {last} in {last_q}.",
    },
    "finding_mix": {
        "fr": "**La médiane d'Île-de-France cache la baisse** : {idf} % pour les appartements, "
        "mais {fixed} % à répartition fixe entre départements. Paris, le plus cher, pèse "
        "davantage dans les ventes ({paris_first} % → {paris_last} %).",
        "en": "**The Île-de-France median hides the fall**: {idf}% for flats, but {fixed}% at a "
        "fixed mix of départements. Paris, the dearest, weighs more in sales "
        "({paris_first}% → {paris_last}%).",
    },
    "findings_caption": {
        "fr": "Prix courants (non corrigés de l'inflation), médianes des logements vendus. "
        "Méthode : notebooks/01_eda.ipynb.",
        "en": "Nominal prices (not inflation-adjusted), medians of the homes sold. "
        "Method: notebooks/01_eda.ipynb.",
    },
    "chart_price_dept": {
        "fr": "Prix médian au m² par département",
        "en": "Median price per m² by département",
    },
    "chart_volume": {"fr": "Nombre de ventes par trimestre", "en": "Number of sales per quarter"},
    "chart_flat_house": {
        "fr": "Appartements et maisons : prix médian au m², Île-de-France",
        "en": "Flats and houses: median price per m², Île-de-France",
    },
    "axis_quarter": {"fr": "Trimestre", "en": "Quarter"},
    "axis_price_m2": {"fr": "€ / m²", "en": "€ / m²"},
    "axis_sales": {"fr": "Ventes", "en": "Sales"},
    "legend_dept": {"fr": "Département", "en": "Département"},
    # --- page 3: price estimate ----------------------------------------------
    "estimate_intro": {
        "fr": "Décrivez un bien : le modèle estime son prix à partir des ventes réelles (DVF) "
        "d'Île-de-France, donne une fourchette et explique ce qui le fait monter ou baisser.",
        "en": "Describe a home: the model estimates its price from real sales (DVF) in "
        "Île-de-France, gives a range and explains what pushes it up or down.",
    },
    "model_error": {
        "fr": "Impossible de charger le modèle de prix : {error}",
        "en": "Could not load the price model: {error}",
    },
    "in_commune": {"fr": "Commune (ou arrondissement)", "en": "Area (commune or arrondissement)"},
    "in_energy": {"fr": "Étiquette énergie (DPE)", "en": "Energy label (DPE)"},
    "in_energy_help": {
        "fr": "Vous ne la connaissez pas ? D est la plus courante parmi les ventes.",
        "en": "Don't know it? D is the most common among sales.",
    },
    "in_rooms": {"fr": "Pièces principales", "en": "Main rooms"},
    "estimate_result": {
        "fr": "Estimation au prix de {date} (dernières ventes connues)",
        "en": "Estimate at {date} prices (latest known sales)",
    },
    "estimate_price": {"fr": "Prix estimé", "en": "Estimated price"},
    "estimate_m2": {"fr": "Prix au m²", "en": "Price per m²"},
    "estimate_range": {
        "fr": "**Fourchette : {low} à {high}** ({low_m2} à {high_m2} par m²). Le modèle vise "
        "8 ventes sur 10 dans cette fourchette : un prix en dehors n'est pas impossible.",
        "en": "**Range: {low} to {high}** ({low_m2} to {high_m2} per m²). The model aims to "
        "put 8 sales out of 10 inside this range: a price outside it is not impossible.",
    },
    "estimate_accuracy": {
        "fr": "Testé sur les ventes de 2025 avec un modèle entraîné sur 2021-2024, en ne "
        "connaissant que la commune (comme ici) : erreur médiane {pct} %, et {coverage} % des "
        "ventes dans la fourchette.",
        "en": "Tested on 2025 sales with a model trained on 2021-2024, knowing only the area "
        "(as here): median error {pct}%, and {coverage}% of sales inside the range.",
    },
    "why_title": {"fr": "Pourquoi ce prix ?", "en": "Why this price?"},
    "why_caption": {
        "fr": "Point de départ : {start}/m², le prix moyen du modèle. Chaque barre montre de "
        "combien un facteur fait monter (+) ou baisser (−) le prix. Méthode : valeurs SHAP.",
        "en": "Starting point: {start}/m², the model's average price. Each bar shows how much "
        "a factor pushes the price up (+) or down (−). Method: SHAP values.",
    },
    "axis_effect": {
        "fr": "Effet sur le prix (départ : {start}/m²)",
        "en": "Effect on the price (start: {start}/m²)",
    },
    "why_factor": {"fr": "Facteur", "en": "Factor"},
    "why_effect": {"fr": "Effet (%)", "en": "Effect (%)"},
    "grp_location": {"fr": "Emplacement", "en": "Location"},
    "grp_local_prices": {
        "fr": "Prix de la commune l'an dernier",
        "en": "Area's prices last year",
    },
    "grp_income": {"fr": "Niveau de vie de la commune", "en": "Area's living standard"},
    "grp_surface": {"fr": "Surface", "en": "Size"},
    "grp_rooms": {"fr": "Nombre de pièces", "en": "Number of rooms"},
    "grp_type": {"fr": "Appartement ou maison", "en": "Flat or house"},
    "grp_energy": {"fr": "Étiquette énergie", "en": "Energy label"},
    "grp_date": {"fr": "Date", "en": "Date"},
    "estimate_limits_title": {"fr": "Limites de l'estimation", "en": "Limits of the estimate"},
    "estimate_limits": {
        "fr": "- DVF ne dit rien de l'état du bien, de l'étage, de la vue, du parking ni des "
        "travaux : deux biens identiques ici peuvent valoir très différemment.\n"
        "- Le bien est placé au centre de population de la commune, pas à son adresse.\n"
        "- Prix nominaux, à la date des dernières ventes connues ; ce n'est pas une expertise.\n"
        "- Méthode, erreurs et limites détaillées : `ml/MODEL_CARD.md`.",
        "en": "- DVF says nothing about condition, floor, view, parking or works: two homes "
        "identical here can be worth very different amounts.\n"
        "- The home is placed at the area's population centre, not at its address.\n"
        "- Nominal prices, at the date of the latest known sales; this is not a valuation.\n"
        "- Method, errors and limits in detail: `ml/MODEL_CARD.md`.",
    },
    # --- page 4: the Line 14 study ----------------------------------------------
    "metro_intro": {
        "fr": "Le prolongement de la ligne 14 a ouvert le 24 juin 2024 : 8 nouvelles gares, de "
        "Saint-Denis Pleyel à l'aéroport d'Orly. Les prix ont-ils monté autour de ces gares ? "
        "On compare les ventes réelles (DVF) à moins de 800 m d'une nouvelle gare avec celles "
        "situées à 1,5-3 km, avant (juillet 2021-juin 2023) et après l'ouverture (à partir de "
        "juillet 2024).",
        "en": "The Line 14 extension opened on 24 June 2024: 8 new stations, from Saint-Denis "
        "Pleyel to Orly airport. Did prices rise around them? We compare real sales (DVF) within "
        "800 m of a new station with sales 1.5-3 km away, before (July 2021-June 2023) and after "
        "the opening (from July 2024).",
    },
    "study_error": {
        "fr": "Impossible de charger les résultats de l'étude : {error}",
        "en": "Could not load the study results: {error}",
    },
    "interval": {"fr": "{low} à {high}", "en": "{low} to {high}"},
    "finding_effect": {
        "fr": "**Résultat : les prix ont monté près des nouvelles gares.** Après l'ouverture, "
        "les logements à moins de 800 m d'une nouvelle gare se sont vendus {effect} plus cher "
        "au m² que ceux situés à 1,5-3 km, par rapport à 2021-2023 (intervalle à 95 % : "
        "{interval}). Les deux tests placebo ne trouvent rien, ce qui soutient ce résultat.",
        "en": "**Finding: prices rose near the new stations.** After the opening, homes within "
        "800 m of a new station sold for {effect} more per m² than homes 1.5-3 km away, "
        "compared with 2021-2023 (95% interval: {interval}). Both placebo tests find nothing, "
        "which supports this result.",
    },
    "finding_pretrend": {
        "fr": "**Résultat : pas d'effet de l'ouverture que l'on puisse démontrer.** Après "
        "l'ouverture, les logements à moins de 800 m d'une nouvelle gare se sont vendus "
        "{effect} au m² par rapport à ceux situés à 1,5-3 km, comparé à 2021-2023 (intervalle "
        "à 95 % : {interval}). Mais un écart du même ordre ({placebo}) apparaît déjà entre "
        "2021-2022 et 2022-2023, avant le premier métro : on ne peut pas l'attribuer à "
        "l'ouverture.",
        "en": "**Finding: no opening effect we can demonstrate.** After the opening, homes "
        "within 800 m of a new station sold for {effect} per m² relative to homes 1.5-3 km away, "
        "compared with 2021-2023 (95% interval: {interval}). But a gap of the same order "
        "({placebo}) already appears between 2021-2022 and 2022-2023, before the first train "
        "ran: it cannot be put down to the opening.",
    },
    "finding_ring": {
        "fr": "**Résultat : pas d'effet de l'ouverture que l'on puisse démontrer.** Après "
        "l'ouverture, les logements à moins de 800 m d'une nouvelle gare se sont vendus "
        "{effect} au m² par rapport à ceux situés à 1,5-3 km (intervalle à 95 % : {interval}). "
        "Mais le placebo trouve aussi un écart à 3-4 km ({ring}), où le métro ne devrait rien "
        "changer : on ne peut pas attribuer l'écart à l'ouverture.",
        "en": "**Finding: no opening effect we can demonstrate.** After the opening, homes "
        "within 800 m of a new station sold for {effect} per m² relative to homes 1.5-3 km away "
        "(95% interval: {interval}). But the placebo also finds a gap 3-4 km away ({ring}), "
        "where the metro should change nothing: the gap cannot be put down to the opening.",
    },
    "finding_null": {
        "fr": "**Résultat : pas d'effet mesurable.** Après l'ouverture, l'écart de prix au m² "
        "entre les logements à moins de 800 m d'une nouvelle gare et ceux à 1,5-3 km a bougé de "
        "{effect} par rapport à 2021-2023, mais l'intervalle à 95 % ({interval}) contient "
        "zéro : l'absence d'effet est compatible avec les données.",
        "en": "**Finding: no measurable effect.** After the opening, the price-per-m² gap "
        "between homes within 800 m of a new station and homes 1.5-3 km away moved by {effect} "
        "compared with 2021-2023, but the 95% interval ({interval}) contains zero: no effect "
        "at all is consistent with the data.",
    },
    "finding_limit": {
        "fr": "Ce que l'étude mesure : l'effet de l'**ouverture** seulement. Les gares étaient "
        "annoncées des années avant 2021 ; une hausse liée à l'annonce ou aux travaux est déjà "
        "dans les prix « avant ».",
        "en": "What the study measures: the effect of the **opening** only. The stations were "
        "announced years before 2021; any rise due to the announcement or the works is already "
        'in the "before" prices.',
    },
    "metric_effect": {"fr": "Écart après l'ouverture", "en": "Gap after the opening"},
    "metric_interval": {"fr": "Intervalle à 95 %", "en": "95% interval"},
    "metric_sales": {"fr": "Ventes comparées", "en": "Sales compared"},
    "event_title": {
        "fr": "L'écart de prix, semestre par semestre",
        "en": "The price gap, half-year by half-year",
    },
    "event_caption": {
        "fr": "Chaque point : de combien les prix au m² à moins de 800 m d'une nouvelle gare "
        "s'écartent de ceux à 1,5-3 km, par rapport au 1er semestre 2023 (point à 0). Le trait "
        "vertical est l'intervalle à 95 %. Ouverture : 24 juin 2024 (Villejuif - Gustave "
        "Roussy : 18 janvier 2025). Avant l'ouverture, les points devraient rester autour de "
        "0 ; s'ils bougent déjà, un écart après n'est pas forcément dû au métro.",
        "en": "Each point: how far prices per m² within 800 m of a new station move away from "
        "those 1.5-3 km away, relative to the first half of 2023 (the point at 0). The vertical "
        "line is the 95% interval. Opening: 24 June 2024 (Villejuif - Gustave Roussy: 18 "
        "January 2025). Before the opening the points should stay around 0; if they already "
        "move, a gap afterwards is not necessarily due to the metro.",
    },
    "chart_gap": {"fr": "Entre-deux (exclu)", "en": "In between (left out)"},
    "chart_near_sales": {"fr": "Ventes à moins de 800 m", "en": "Sales within 800 m"},
    "axis_gap_near_far": {"fr": "Écart près / loin", "en": "Near vs far gap"},
    "axis_half_year": {"fr": "Semestre", "en": "Half-year"},
    "ring_near": {
        "fr": "À moins de 800 m d'une nouvelle gare",
        "en": "Within 800 m of a new station",
    },
    "ring_far": {"fr": "À 1,5-3 km", "en": "1.5-3 km away"},
    "trend_title": {"fr": "Les prix bruts", "en": "The raw prices"},
    "trend_caption": {
        "fr": "Prix médian au m² de toutes les ventes de chaque groupe (appartements et "
        "maisons, sans ajustement). Les deux groupes n'ont pas le même niveau de prix : la "
        "méthode compare leur évolution, pas leur niveau.",
        "en": "Median price per m² of all sales in each group (flats and houses, unadjusted). "
        "The two groups do not have the same price level: the method compares how they move, "
        "not their level.",
    },
    "checks_title": {"fr": "Tests de solidité", "en": "Robustness checks"},
    "checks_caption": {
        "fr": "Placebos : une fausse ouverture en juillet 2022, et un anneau à 3-4 km où le "
        "métro ne devrait rien changer ; ils devraient trouver 0 (zéro dans l'intervalle). "
        "Variantes : sans Saint-Denis Pleyel (village olympique voisin), effets fixes zone de "
        "gare × trimestre, et en gardant les logements déjà proches de la ligne 14.",
        "en": "Placebos: a fake opening in July 2022, and a ring 3-4 km away where the metro "
        "should change nothing; they should find 0 (zero inside the interval). Variants: "
        "without Saint-Denis Pleyel (next to the Olympic village), station area × quarter "
        "fixed effects, and keeping homes already near Line 14.",
    },
    "row_main": {
        "fr": "Principal : < 800 m vs 1,5-3 km, après vs avant",
        "en": "Main: < 800 m vs 1.5-3 km, after vs before",
    },
    "row_fake_opening": {
        "fr": "Placebo : fausse ouverture en juillet 2022",
        "en": "Placebo: fake opening in July 2022",
    },
    "row_fake_ring": {
        "fr": "Placebo : anneau 3-4 km vs 1,5-3 km",
        "en": "Placebo: 3-4 km ring vs 1.5-3 km",
    },
    "row_without_pleyel": {"fr": "Sans Saint-Denis Pleyel", "en": "Without Saint-Denis Pleyel"},
    "row_station_quarter": {
        "fr": "Effets fixes zone de gare × trimestre",
        "en": "Station area × quarter fixed effects",
    },
    "row_keep_served": {
        "fr": "En gardant les logements déjà près de la ligne 14",
        "en": "Keeping homes already near Line 14",
    },
    "col_estimate": {"fr": "Estimation", "en": "Estimate"},
    "col_effect": {"fr": "Effet", "en": "Effect"},
    "col_interval": {"fr": "Intervalle à 95 %", "en": "95% interval"},
    "col_zero_inside": {"fr": "Zéro dans l'intervalle ?", "en": "Zero inside the interval?"},
    "col_sales": {"fr": "Ventes", "en": "Sales"},
    "yes": {"fr": "Oui", "en": "Yes"},
    "no": {"fr": "Non", "en": "No"},
    "under_10": {"fr": "moins de 10", "en": "under 10"},
    "stations_title": {"fr": "Les 8 nouvelles gares", "en": "The 8 new stations"},
    "col_station": {"fr": "Gare", "en": "Station"},
    "col_opened": {"fr": "Ouverture", "en": "Opened"},
    "col_near_before": {"fr": "< 800 m, avant", "en": "< 800 m, before"},
    "col_near_after": {"fr": "< 800 m, après", "en": "< 800 m, after"},
    "col_far_before": {"fr": "1,5-3 km, avant", "en": "1.5-3 km, before"},
    "col_far_after": {"fr": "1,5-3 km, après", "en": "1.5-3 km, after"},
    "study_method_title": {"fr": "Méthode", "en": "Method"},
    "study_method": {
        "fr": "- **Différence de différences** : log(prix/m²) ~ près × après + surface + pièces "
        "+ type + effets fixes commune + effets fixes trimestre. L'effet est l'écart près/loin "
        "après l'ouverture, moins le même écart avant.\n"
        "- **Gares** : positions du GTFS d'Île-de-France Mobilités ; dates d'ouverture des "
        "communiqués RATP / SGP / IDFM. Distances en Lambert-93 (EPSG:2154). Chaque vente est "
        "rattachée à la nouvelle gare la plus proche.\n"
        "- **Près** : à moins de 800 m d'une nouvelle gare et à plus de 800 m d'une ancienne "
        "gare de la ligne 14 (ces logements avaient déjà la ligne). **Loin** : 1,5-3 km. "
        "800 m-1,5 km exclus.\n"
        "- **Villejuif - Gustave Roussy** a ouvert le 18 janvier 2025 : pour elle, « après » "
        "commence en juillet 2025.\n"
        "- **Intervalle à 95 %** : bootstrap sauvage par grappes (zones de gare, poids de "
        "Webb), car avec 8 zones de gare les erreurs-types classiques sont trop étroites.\n"
        "- Code et détails : `study/README.md`.",
        "en": "- **Difference-in-differences**: log(price/m²) ~ near × after + size + rooms + "
        "type + commune fixed effects + quarter fixed effects. The effect is the near/far gap "
        "after the opening, minus the same gap before.\n"
        "- **Stations**: positions from the Île-de-France Mobilités GTFS; opening dates from "
        "the RATP / SGP / IDFM press releases. Distances in Lambert-93 (EPSG:2154). Each sale "
        "is assigned to the nearest new station.\n"
        "- **Near**: within 800 m of a new station and more than 800 m from an older Line 14 "
        "station (those homes already had the line). **Far**: 1.5-3 km. 800 m-1.5 km left "
        "out.\n"
        '- **Villejuif - Gustave Roussy** opened on 18 January 2025: for it, "after" starts '
        "in July 2025.\n"
        "- **95% interval**: wild cluster bootstrap (station areas, Webb weights), because with "
        "8 station areas the usual standard errors are too narrow.\n"
        "- Code and details: `study/README.md`.",
    },
    "study_limits_title": {"fr": "Limites", "en": "Limits"},
    "study_limits": {
        "fr": "- **Effet de l'ouverture seulement** : les gares étaient annoncées des années "
        "avant 2021 ; une hausse due à l'annonce ou aux travaux est déjà dans les prix "
        "« avant ».\n"
        "- **Peu de zones** : 8 zones de gare (aucune vente près de l'aéroport d'Orly, très "
        "peu près de Thiais - Orly) : l'incertitude est large.\n"
        "- **Autres changements au même moment** : Jeux olympiques 2024 et village olympique "
        "près de Saint-Denis Pleyel (test sans Pleyel) ; les lignes 15, 16 et 17 ouvriront "
        "après la fin de nos données.\n"
        "- DVF ne dit rien de l'état ni de l'étage : si les biens vendus près des gares ont "
        "changé de nature, l'écart le reflète en partie.\n"
        "- Ventes jusqu'en juin 2026 : deux ans après l'ouverture au plus.",
        "en": "- **Opening effect only**: the stations were announced years before 2021; any "
        'rise due to the announcement or the works is already in the "before" prices.\n'
        "- **Few areas**: 8 station areas (no sales near Orly airport, very few near Thiais - "
        "Orly): the uncertainty is wide.\n"
        "- **Other changes at the same time**: the 2024 Olympics and the Olympic village near "
        "Saint-Denis Pleyel (checked without Pleyel); lines 15, 16 and 17 open after our data "
        "ends.\n"
        "- DVF says nothing about condition or floor: if the homes sold near the stations "
        "changed in kind, the gap partly reflects it.\n"
        "- Sales up to June 2026: at most two years after the opening.",
    },
    # --- page 5: Mon conseiller logement (Phase 8) ---
    "page_assistant": {"fr": "Mon conseiller logement", "en": "My housing adviser"},
    "assistant_intro": {
        "fr": "Posez une question sur où acheter, sur une commune ou sur les règles de "
        "l'achat. Les réponses viennent des données de l'app et des pages officielles de "
        "service-public.gouv.fr ; chaque chiffre est vérifié contre ces sources.",
        "en": "Ask where to buy, about a commune, or about the rules of buying. Answers come "
        "from the app's data and official service-public.gouv.fr pages; every number is "
        "checked against these sources.",
    },
    "assistant_unavailable": {
        "fr": "L'assistant n'est pas disponible pour le moment ({reason}).",
        "en": "The assistant is not available right now ({reason}).",
    },
    "profile_title": {"fr": "Votre situation", "en": "Your situation"},
    "profile_save": {"fr": "Enregistrer pour cette session", "en": "Save for this session"},
    "profile_edit": {"fr": "Modifier", "en": "Edit"},
    "profile_summary": {
        "fr": "Votre situation : {salary} net par mois, {surface} m², trajet maximum "
        "{minutes} min (gardée pour cette session seulement)",
        "en": "Your situation: {salary} net a month, {surface} m², max commute {minutes} min "
        "(kept for this session only)",
    },
    "ask_placeholder": {
        "fr": "Ex. : où acheter près de La Défense ? Bussy ou Fontainebleau ? Qu'est-ce que le "
        "PTZ ?",
        "en": "E.g.: where to buy near La Défense? Bussy or Fontainebleau? What is the PTZ?",
    },
    "assistant_working": {"fr": "Recherche dans les données…", "en": "Looking in the data…"},
    "cap_session": {
        "fr": "Limite de questions atteinte pour cette session.",
        "en": "Question limit reached for this session.",
    },
    "cap_day": {
        "fr": "Limite de questions atteinte pour aujourd'hui, revenez demain.",
        "en": "Today's question limit is reached; come back tomorrow.",
    },
    "opt_total": {"fr": "Vrai coût sur 10 ans", "en": "True 10-year cost"},
    "opt_commute": {"fr": "Trajet (aller)", "en": "Commute (one way)"},
    "opt_range": {"fr": "Prix estimé (fourchette)", "en": "Estimated price (range)"},
    "opt_breakdown": {
        "fr": "Achat {purchase} · frais {buying} · passe Navigo {transit} · énergie {energy} · "
        "rénovation {reno_low} à {reno_high}",
        "en": "Purchase {purchase} · buying costs {buying} · Navigo pass {transit} · energy "
        "{energy} · renovation {reno_low} to {reno_high}",
    },
    "opt_energy": {
        "fr": "Logements F/G estimés : {fg} % · consommation attendue {kwh} kWh/m²/an",
        "en": "Estimated F/G homes: {fg}% · expected use {kwh} kWh/m²/year",
    },
    "risk_flood": {"fr": "Zone inondable", "en": "Flood zone"},
    "risk_flood_high": {"fr": "Crue fréquente", "en": "Frequent flooding"},
    "risk_clay": {"fr": "Argiles (retrait-gonflement)", "en": "Clay (shrink-swell)"},
    "risk_none": {"fr": "aucun risque signalé", "en": "no risk flagged"},
    "what_to_check": {"fr": "À vérifier avant d'acheter", "en": "What to check before buying"},
    "sources_title": {"fr": "Sources", "en": "Sources"},
    "citations_title": {"fr": "Sources officielles", "en": "Official sources"},
    "cited_dates": {
        "fr": "page mise à jour le {updated}, consultée le {fetched}",
        "en": "page updated {updated}, fetched {fetched}",
    },
    "raw_intro": {
        "fr": "Je n'ai pas pu rédiger une réponse vérifiée. Voici les résultats bruts des "
        "outils, tels quels.",
        "en": "I couldn't write a checked answer. Here are the tools' raw results, as they are.",
    },
    "raw_title": {"fr": "Résultats bruts", "en": "Raw results"},
    "answer_meta": {
        "fr": "{seconds} s · {tools} appel(s) d'outil",
        "en": "{seconds} s · {tools} tool call(s)",
    },
}


def lang() -> str:
    """The current language code (French by default)."""
    return st.session_state.get("lang", "fr")


def t(key: str, **values: Any) -> str:
    """The string for key in the current language, with {placeholders} filled."""
    text = STRINGS[key][lang()]
    return text.format(**values) if values else text


def eur(amount: float) -> str:
    """An amount in euros, rounded to the hundred, in the current language's style."""
    rounded = round(amount, -2)
    if lang() == "fr":
        return f"{rounded:,.0f} €".replace(",", " ")
    return f"€{rounded:,.0f}"


def pct(value: float, decimals: int = 1, sign: bool = True) -> str:
    """A percentage in the current language's style: +2,3 % (fr) or +2.3% (en)."""
    text = f"{value:+.{decimals}f}" if sign else f"{value:.{decimals}f}"
    if lang() == "fr":
        return text.replace(".", ",").replace("-", "−") + " %"
    return text.replace("-", "−") + "%"


def count(n: int) -> str:
    """A whole number with the current language's thousands separator: 35 053 / 35,053."""
    return f"{n:,}".replace(",", " ") if lang() == "fr" else f"{n:,}"
