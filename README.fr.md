# Le vrai coût d'un logement

[![ci](https://github.com/aothmanboahen/vrai-cout-logement/actions/workflows/ci.yml/badge.svg)](https://github.com/aothmanboahen/vrai-cout-logement/actions/workflows/ci.yml)
[![dbt docs](https://img.shields.io/badge/dbt-docs-FF694B)](https://aothmanboahen.github.io/vrai-cout-logement/)
[![app](https://img.shields.io/badge/app-en%20ligne-2a6ebb)](https://vrai-cout-logement.streamlit.app/)

**Indiquez votre salaire et votre lieu de travail, et découvrez où vous pouvez vraiment acheter en Île-de-France, classé par le vrai coût d'un logement sur 10 ans, et non par son prix affiché.**

> Deux appartements au même prix. L'un est à 35 minutes de votre travail, l'autre à 70, et l'un cache 30 000 € de rénovation énergétique. Cette app montre le vrai prix.

**App en ligne :** https://vrai-cout-logement.streamlit.app/?lang=fr (en français et en anglais, fonctionne sur téléphone)

![Page 1 : on augmente le trajet maximum, la carte et les 10 communes les moins chères au vrai coût se mettent à jour](docs/page1_fr.gif)

🇬🇧 [Read in English](README.md)

> **Statut :** l'app est en ligne ; lancement public prévu le 26 février 2027. L'avancement et chaque choix de conception sont consignés dans [PROGRESS.md](PROGRESS.md) (en anglais).

## La question, et trois constats

**Où un acheteur peut-il vraiment se loger en Île-de-France, une fois comptés les trajets, les factures d'énergie et la rénovation, et pas seulement le prix ?**

Les données : tous les logements vendus dans les 8 départements de juillet 2021 à juin 2026 (626 791 ventes nettoyées, issues de DVF), les diagnostics énergétiques, les temps de trajet en transports en commun vers 5 pôles d'emploi, les risques d'inondation et d'argile. Ce qu'elles montrent :

**1. Même prix ne veut pas dire même coût.** Un appartement de 53 m² coûte environ 230 000 € à Bussy-Saint-Georges comme à Fontainebleau (0,5 % d'écart). Depuis Fontainebleau, Châtelet est à 84 minutes au lieu de 46 : 2 850 heures de transport en plus sur 10 ans. Et environ 17 % des logements y sont classés F ou G (estimation), contre 0,4 % à Bussy : énergie et rénovation coûtent environ 11 000 € de plus. Ce n'est pas un cas isolé. Sur les 13 118 paires de communes où l'appartement coûte le même prix à 5 % près, un quart ont 30 minutes d'écart ou plus sur le trajet vers Châtelet. ([notebook](notebooks/02_true_cost.ipynb))

**2. La médiane régionale cache une baisse de 8,6 %.** Le prix médian d'un appartement en Île-de-France a bougé de +0,9 % entre mi-2021 et mi-2026, alors que chaque département est sous son pic (de -3,1 % à -19,1 %). L'explication tient à la composition : Paris, de loin le plus cher, est passé de 27 % à 33 % des appartements vendus. À composition fixe, les prix ont baissé de 8,6 %. Le nombre de ventes a chuté de 52 % jusqu'à son point bas début 2024. ([notebook](notebooks/01_eda.ipynb))

**3. Le prolongement de la ligne 14 ne montre pas d'effet de l'ouverture que les données puissent démontrer.** Après juin 2024, les logements proches des 8 nouvelles gares se sont vendus 2,3 % plus cher au m² que ceux situés à 1,5-3 km (intervalle à 95 % : +0,2 % à +5,8 %). On dirait un résultat. Mais un placebo avec une fausse ouverture en juillet 2022 trouve déjà +3,7 % : l'écart se resserrait avant le premier métro. ([étude](study/README.md), en anglais)

## Ce que l'app compte

| Composante | Ce qu'elle couvre |
|---|---|
| Achat | Prix + frais d'acquisition (frais de notaire) |
| Trajets | Coût du passe Navigo, et temps de trajet affiché en **heures** (jamais converti en euros) |
| Énergie | Factures d'énergie selon la classe du logement (DPE) |
| Rénovation | Provision pour les logements mal classés (F/G), affichée sous forme de fourchette |
| Risques climatiques | Simples alertes (zone inondable, retrait-gonflement des argiles), sans montant en euros |

Chaque chiffre est une **estimation**, avec ses hypothèses visibles. Quatre pages : où acheter, le marché, estimer un bien (modèle de prix), l'effet métro (ligne 14) ; une cinquième, l'assistant IA, est construite mais pas activée.

**Périmètre :** Île-de-France uniquement (départements 75, 77, 78, 91, 92, 93, 94, 95), propriétaires occupants, appartements et maisons anciens.

## Architecture

![Architecture : données ouvertes, DuckDB, dbt, moteur de trajets, modèle de prix et étude ligne 14, Release GitHub, app Streamlit ; Dagster et GitHub Actions orchestrent le tout](docs/architecture.svg)

Des scripts Python idempotents téléchargent les données ouvertes et les chargent telles quelles dans DuckDB. dbt les nettoie et les relie (38 modèles, 122 tests, [documentation en ligne](https://aothmanboahen.github.io/vrai-cout-logement/)). r5py calcule les temps de trajet, LightGBM estime les prix, statsmodels mène l'étude ligne 14. Seuls des agrégats sortent du pipeline, en fichiers Parquet dans une Release GitHub, que l'app Streamlit lit. Dagster porte tout le graphe :

![Graphe d'assets Dagster](docs/dagster_asset_graph.png)

## Qualité des données

C'est là qu'est passé l'essentiel du travail. Les données publiques ont des défauts qu'on ne voit qu'en comptant.

**De 2,4 millions de lignes à 626 791 ventes.** DVF compte une ligne par lot ou parcelle : les 2 410 074 lignes brutes se regroupent d'abord en 993 175 transactions. Parmi elles, 647 508 sont des ventes ordinaires d'exactement un appartement ou une maison. On en retire encore 20 717 pour une surface invraisemblable (moins de 9 m² ou plus de 300 m²) ou un prix au m² hors des bornes fixes ou des 1er-99e centiles de leur département, année et type. Chaque étape est comptée dans `audit_row_funnel`.

**Le piège du prix répété.** Dans DVF, chaque ligne d'une vente répète le prix *total* de la vente. 63 % des ventes s'étalent sur plusieurs lignes (un appartement avec sa cave et sa place de parking, par exemple). En additionnant les lignes, les ventes des données totalisent 4 519 Md€ sur cinq ans. Le vrai total est de 411 Md€, onze fois moins. Ici, chaque prix est pris une seule fois par transaction ([analyse](transform/analyses/repeated_price_trap.sql)).

**Tests.** 122 tests dbt (clés, plages de valeurs, valeurs admises, rapprochements entre modèles) et 459 tests Python tournent en CI à chaque push, sur un vrai échantillon du pipeline. Avant toute publication d'une Release, un test de fumée charge chaque fichier et vérifie un nombre minimal de lignes.

**Temps de trajet vérifiés à la main.** 10 trajets comparés au calculateur d'Île-de-France Mobilités : 8 sur 10 à moins de 5 minutes près, écart moyen de 5,4 minutes. La vitesse de marche (4,6 km/h) vient d'une étude publiée, pas d'un réglage ([commute/README.md](commute/README.md), en anglais).

**Diagnostics énergétiques : 58,4 % rapprochés.** Chaque vente est rapprochée d'un DPE du même logement datant des 24 mois précédents : exactement pour 57,6 % des ventes, au niveau du bâtiment pour 0,8 %. Les 41,6 % restants reçoivent une classe estimée par un classifieur LightGBM (52,5 % de bonnes réponses exactes, 87,5 % à une classe près, contre 33,6 % en répondant toujours la classe la plus fréquente). Les ventes 2021 sont les moins rapprochées (8,7 %), car la méthode DPE actuelle n'existe que depuis juillet 2021.

**L'écart avec l'ONRE : -5,8 points.** Notre part de logements F/G en Île-de-France est de 11,6 %. L'Observatoire national de la rénovation énergétique (ONRE) en compte 17,4 % parmi les résidences principales au 1er janvier 2025. Repondérer selon le recensement ne change presque rien : les logements qui reçoivent un DPE sont en meilleur état que l'ensemble du parc. Les parts F/G par commune sont donc probablement **sous-estimées**, et la fourchette de rénovation prend le niveau de l'ONRE comme borne haute.

## Résultats

### Estimation de prix (page 3)

LightGBM sur le logarithme du prix au m², entraîné sur les ventes 2021-2024 et **testé sur toutes les ventes 2025** (jamais vues à l'entraînement), face à la référence évidente : le prix médian au m² de la commune l'année précédente.

| Zone | Ventes 2025 | Modèle : erreur médiane | Référence : erreur médiane | Ventes dans la fourchette 10-90 % |
|---|---:|---:|---:|---:|
| Île-de-France | 120,909 | 579 €/m² (12.3%) | 747 €/m² (15.1%) | 81.5% |
| 75 | 28,600 | 1,278 €/m² (13.3%) | 1,314 €/m² (13.4%) | 81.7% |
| 77 | 13,385 | 354 €/m² (11.8%) | 498 €/m² (15.9%) | 81.2% |
| 78 | 13,606 | 452 €/m² (11.9%) | 628 €/m² (16.0%) | 81.9% |
| 91 | 12,236 | 339 €/m² (11.1%) | 497 €/m² (15.8%) | 83.1% |
| 92 | 17,679 | 809 €/m² (12.6%) | 934 €/m² (14.1%) | 81.6% |
| 93 | 11,707 | 498 €/m² (12.9%) | 714 €/m² (17.6%) | 81.0% |
| 94 | 12,886 | 564 €/m² (12.1%) | 732 €/m² (15.3%) | 80.1% |
| 95 | 10,810 | 377 €/m² (11.5%) | 550 €/m² (16.4%) | 80.6% |

Le modèle bat la référence dans chaque département, mais **de justesse à Paris** : dans un arrondissement, ce qui fait le prix (étage, état, lumière) n'est pas dans DVF. La fourchette est calibrée sur les ventes 2024 (méthode conforme) ; sans ce calibrage, seules 75,5 % des ventes 2025 y tombaient. Données, méthode, valeur verte et limites : [ml/MODEL_CARD.md](ml/MODEL_CARD.md) (en anglais).

### Ligne 14 (page 4)

Doubles différences sur les ventes DVF : logements à moins de 800 m de l'une des 8 nouvelles gares contre logements à 1,5-3 km, avant (juillet 2021-juin 2023) et après l'ouverture, avec effets fixes commune et trimestre. Avec seulement 8 zones de gare, l'intervalle vient d'un bootstrap sauvage par grappes.

![Étude d'événement : écart de prix près/loin par semestre](docs/line14_event_study.png)

| Estimation | Effet sur le prix au m² | Intervalle à 95 % | Verdict |
|---|---:|---:|---|
| Principale : moins de 800 m contre 1,5-3 km | +2,3 % | +0,2 % à +5,8 % | |
| Placebo, fausse ouverture en juillet 2022 (devrait donner 0) | +3,7 % | +0,3 % à +12,1 % | échoue : l'écart bougeait déjà |
| Placebo, anneau 3-4 km contre 1,5-3 km (devrait donner 0) | -0,0 % | -3,7 % à +1,9 % | réussit |

L'étude ne trouve donc pas d'effet de l'ouverture qu'elle puisse démontrer. Elle ne mesure que l'ouverture : les gares étaient annoncées des années avant 2021. Méthode, variantes et limites : [study/README.md](study/README.md) (en anglais).

### Assistant IA (page 5, v1.1 : construit, pas activé)

*Mon conseiller logement* répond aux questions dans un chat, avec la situation de l'utilisateur demandée une fois par session. Le modèle peut appeler exactement 4 outils en lecture seule sur les tables publiées : trouver des options, comparer des communes, estimer un prix, expliquer les règles. Il doit répondre selon un schéma fixe : une fiche comparative (3 options avec détail des coûts, trajet, énergie, risques, fourchette de prix, points à vérifier avant d'acheter, sources) ou une réponse sur les règles.

- **Les réponses sur les règles viennent uniquement de pages officielles :** 28 fiches de service-public.gouv.fr (Licence Ouverte) en 571 passages, chacun cité avec ses dates de mise à jour et de consultation ; recherche vectorielle DuckDB sur des embeddings Voyage AI, mise à jour chaque mois. Le contenu de l'ANIL ne peut pas être reproduit sans autorisation écrite : l'ANIL n'apparaît qu'en lien.
- **Des garde-fous dans le code, pas seulement dans le prompt :** chaque nombre d'une réponse doit figurer dans un résultat d'outil de la même question (formats français et anglais), sinon le modèle a un seul nouvel essai, puis l'utilisateur voit les résultats bruts des outils ; un avertissement fixe « information, pas un conseil financier » ; « je ne sais pas » quand les outils ne renvoient rien ; le texte récupéré est traité comme des données ; clés dans les secrets Streamlit ; plafond quotidien.
- **Évaluation prête :** 30 questions avec les résultats attendus (15 comparaisons, 10 règles, 5 pièges, dont une instruction cachée dans un passage récupéré), lancée en CI avec coût et latence.

Il est désactivé : le faire tourner demande des clés d'API payantes (Claude, Voyage AI), et aucune n'est configurée. Sans elles, la page 5 l'indique, et l'évaluation comme la mise à jour mensuelle du corpus sont sautées. Il n'y a donc **pas encore de taux de réussite, de coût ni de latence mesurés**. Le code, les 536 tests hors ligne (avec un modèle simulé) et la conception sont dans [`assistant/`](assistant/).

## Hypothèses et limites

Chaque nombre supposé par le modèle de coût est une variable dbt, listée avec sa source dans [docs/assumptions.md](docs/assumptions.md) (en anglais) et dans le panneau « Comment est-ce calculé ? » de l'app. Les principales : 10 ans ; frais d'acquisition à 8 % du prix ; passe Navigo à 90,80 € par mois, dont la moitié payée par l'employeur ; 225 jours travaillés par an ; prix réglementés de l'énergie (électricité 0,194 €/kWh, gaz 0,169 €/kWh) ; rénovation à 200-450 € par m² pour les logements F/G ; prêt sur 25 ans à 3,57 %, mensualités plafonnées à 35 % des revenus.

Ce que les chiffres ne voient pas :

- **Des médianes de commune, pas des logements.** Chaque zone reçoit un logement de référence (appartement de 53 m², maison de 92 m²). Les zones de moins de 10 ventes prennent la médiane de leur département.
- **DVF n'a ni l'état, ni l'étage, ni la vue.** D'où un modèle de prix qui bat à peine la référence à Paris.
- **Les DPE sont un échantillon biaisé** (voir l'écart avec l'ONRE), et le prix de l'énergie de chauffage principale s'applique à toute l'énergie du logement.
- **Une seule grille horaire.** Les temps de trajet viennent d'un mardi ordinaire de décembre 2026, depuis le centre de population de chaque commune, et valent pour toutes les années.
- **Les alertes inondation n'existent que dans les territoires à risque important (TRI)** ; ailleurs, seules les données d'aléa par bâtiment sont utilisées.
- **Cinq ans de ventes** (juillet 2021-juin 2026) : DVF ne garde qu'une fenêtre glissante, le reste a disparu.

## Lancer le projet

**Prérequis :** [uv](https://docs.astral.sh/uv/), GNU make, Git. Java 21 est nécessaire pour le moteur de trajets (`make commute`).

```bash
git clone https://github.com/aothmanboahen/vrai-cout-logement.git
cd vrai-cout-logement
make help    # liste des commandes
make all     # pipeline complet : ingestion → transformation → trajets → modèle → étude
make app     # lance l'app en local
```

`uv` installe automatiquement la version de Python figée (3.12) et les dépendances verrouillées au premier `uv run`. Aucun environnement virtuel à créer à la main.

**Ce que coûte un `make all` complet** (mesuré sur un clone neuf, portable Windows, connexion domestique, 6-7 décembre 2026) : environ **15 heures** de bout en bout et **24 Go** de disque dans `data/`. Les téléchargements prennent environ 10 h 30, dont 6 h 30 pour les DPE : l'API de l'ADEME les envoie page par page et coupe parfois la connexion ; le téléchargement réessaie et reprend tout seul. Le calcul des trajets prend environ 2 h 15. Une relance saute les téléchargements déjà terminés.

**Pour utiliser l'app seulement, rien de tout cela n'est nécessaire :** `make app` lit les données publiées dans la dernière Release GitHub.

| Commande | Rôle |
|---|---|
| `make ingest` | Télécharge les jeux de données ouverts et les charge bruts dans DuckDB |
| `make transform` | Construit et teste les modèles dbt |
| `make commute` | Calcule les temps de trajet en transports vers 5 pôles d'emploi |
| `make orchestrate` | Ouvre l'interface Dagster : tout le pipeline en un seul graphe d'assets |
| `make train` | Entraîne et évalue le modèle de prix |
| `make study` | Lance l'étude sur la ligne 14 |
| `make app` | Lance l'app Streamlit (FR/EN) sur http://localhost:8501 |
| `make smoke` | Vérifie les données publiées : chaque fichier Parquet se charge avec au moins son nombre minimal de lignes |
| `make test` | Vérifie le code (ruff) et lance les tests (pytest) |

**Contribuer :** lancez une fois `uv run pre-commit install` pour que chaque commit soit vérifié (style du code, fichiers de données ou secrets ajoutés par erreur).

## Pipeline, CI et fraîcheur des données

- **CI** (`ci.yml`) : à chaque push, lint, puis le vrai pipeline (téléchargement, chargement, `dbt build`, tests) sur un petit échantillon (Val-de-Marne, ventes 2024), puis l'image Docker de l'app avec le test de fumée.
- **Mise à jour** (`refresh.yml`) : une fois par mois, on demande à data.gouv.fr si une nouvelle livraison DVF existe. Si oui, toute l'Île-de-France est reconstruite, le modèle de prix réentraîné, l'étude ligne 14 relancée, et les tables agrégées, le modèle et les résultats de l'étude sont publiés dans une Release GitHub. Les ventes individuelles ne sont jamais publiées.
- **Pourquoi pas tous les jours ?** DVF est publiée deux fois par an, en avril et en octobre ([DGFiP sur data.gouv.fr](https://www.data.gouv.fr/datasets/demandes-de-valeurs-foncieres/) : *mise à jour semestrielle*). Un run quotidien reconstruirait les mêmes données environ 180 fois par an pour rien. Une vérification mensuelle coûte un appel d'API et récupère une nouvelle livraison en moins d'un mois.

## Prochaines étapes

- **Activer l'assistant IA** (v1.1) : ajouter les clés d'API, construire le corpus des règles, lancer l'évaluation de 30 questions (seuil 27/30) et publier le taux de réussite, le coût et la latence.
- **Relancer l'étude ligne 14 au fil des données.** Chaque livraison DVF allonge la période « après », et les lignes 15 Sud, 16 et 17 ouvrent en 2027-2028 : la même méthode s'applique.
- **Mieux que des médianes de commune** : une estimation pour une adresse donnée en page 1, et les données d'état et d'étage qui manquent à DVF.
- **Un périmètre plus large** : le neuf (frais d'acquisition réduits), les locataires, d'autres métropoles.

## Organisation du dépôt

```
ingestion/      téléchargement et chargement des données ouvertes brutes dans DuckDB
transform/      projet dbt : staging / intermediate / marts / tests / analyses
commute/        moteur de temps de trajet en transports en commun (r5py)
orchestration/  assets Dagster
ml/             modèle de prix au m², évaluation, fiche modèle
study/          étude en doubles différences sur la ligne 14
assistant/      assistant IA : outils, corpus des règles, garde-fous, évaluation (v1.1)
app/            app Streamlit (FR/EN), test de fumée
notebooks/      les analyses derrière les constats ci-dessus
docs/           sources, hypothèses, architecture, captures
tests/          tests Python
```

Les données, fichiers DuckDB, modèles et secrets ne sont jamais versionnés : le produit, c'est le pipeline, pas les fichiers.

## Licence

[MIT](LICENSE). Chaque source de données conserve sa propre licence, listée jeu par jeu dans [docs/sources.md](docs/sources.md) (en anglais).
