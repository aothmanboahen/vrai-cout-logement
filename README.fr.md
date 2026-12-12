# Le vrai coût d'un logement

[![ci](https://github.com/aothmanboahen/vrai-cout-logement/actions/workflows/ci.yml/badge.svg)](https://github.com/aothmanboahen/vrai-cout-logement/actions/workflows/ci.yml)
[![dbt docs](https://img.shields.io/badge/dbt-docs-FF694B)](https://aothmanboahen.github.io/vrai-cout-logement/)

**Indiquez votre salaire et votre lieu de travail, et découvrez où vous pouvez vraiment acheter en Île-de-France, classé par le vrai coût d'un logement sur 10 ans, et non par son prix affiché.**

> Deux appartements au même prix. L'un est à 35 minutes de votre travail, l'autre à 70, et l'un cache 30 000 € de rénovation énergétique. Cette app montre le vrai prix.

**App en ligne :** https://vrai-cout-logement.streamlit.app/ (en français et en anglais, fonctionne sur téléphone)

🇬🇧 [Read in English](README.md)

> **Statut : en développement.** Lancement public prévu le 26 février 2027. L'avancement et les choix de conception sont consignés dans [PROGRESS.md](PROGRESS.md) (en anglais).

## Ce que fait l'app

Le **vrai coût sur 10 ans** d'un logement réunit :

| Composante | Ce qu'elle couvre |
|---|---|
| Achat | Prix + frais d'acquisition (frais de notaire) |
| Trajets | Coût du passe Navigo, et temps de trajet affiché en **heures** (jamais converti en euros) |
| Énergie | Factures d'énergie selon la classe du logement (DPE) |
| Rénovation | Provision pour les logements mal classés (F/G), affichée sous forme de fourchette |
| Risques climatiques | Simples alertes (zone inondable, retrait-gonflement des argiles), sans montant en euros |

Chaque chiffre est une **estimation**, avec ses hypothèses visibles et modifiables.

**Étude phare :** le prolongement de la ligne 14 en juin 2024 a-t-il fait monter les prix autour des nouvelles gares ? (doubles différences avec tests placebo.)

**Périmètre :** Île-de-France uniquement (départements 75, 77, 78, 91, 92, 93, 94, 95), propriétaires occupants, appartements et maisons.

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

| Commande | Rôle | Disponible à partir de |
|---|---|---|
| `make ingest` | Télécharge les 7 jeux de données ouverts et les charge bruts dans DuckDB | Phase 1 |
| `make transform` | Construit et teste les modèles dbt | Phase 2 |
| `make commute` | Calcule les temps de trajet en transports vers 5 pôles d'emploi | Phase 3 |
| `make orchestrate` | Ouvre l'interface Dagster : tout le pipeline en un seul graphe d'assets | Phase 4 |
| `make app` | Lance l'app Streamlit (FR/EN) sur http://localhost:8501 | Phase 5 |
| `make train` | Entraîne et évalue le modèle de prix | Phase 6 |
| `make study` | Lance l'étude sur la ligne 14 | Phase 7 |
| `make smoke` | Vérifie les données publiées : chaque fichier Parquet se charge avec au moins son nombre minimal de lignes | Phase 9 |
| `make test` | Vérifie le code (ruff) et lance les tests (pytest) | dès maintenant |

**Contribuer :** lancez une fois `uv run pre-commit install` pour que chaque commit soit vérifié (style du code, fichiers de données ou secrets ajoutés par erreur).

## Pipeline, CI et fraîcheur des données

Le pipeline est un seul graphe d'assets [Dagster](orchestration/README.md), des téléchargements jusqu'à l'export public, en passant par dbt et la matrice de trajets. La [documentation dbt](https://aothmanboahen.github.io/vrai-cout-logement/) décrit chaque modèle, colonne et test.

- **CI** (`ci.yml`) : à chaque push, lint puis le vrai pipeline (téléchargement, chargement, `dbt build`, tests) sur un petit échantillon : le Val-de-Marne et les ventes 2024.
- **Mise à jour** (`refresh.yml`) : une fois par mois, on demande à data.gouv.fr si une nouvelle livraison DVF existe. Si oui, toute l'Île-de-France est reconstruite, le modèle de prix réentraîné, l'étude ligne 14 relancée, et les tables agrégées (Parquet), le modèle et les résultats de l'étude sont publiés dans une Release GitHub. Les ventes individuelles ne sont jamais publiées.
- **Pourquoi pas tous les jours ?** DVF, la source principale, est publiée deux fois par an, en avril et en octobre ([DGFiP sur data.gouv.fr](https://www.data.gouv.fr/datasets/demandes-de-valeurs-foncieres/) : *mise à jour semestrielle*). Un run quotidien reconstruirait les mêmes données environ 180 fois par an pour rien. Une vérification mensuelle coûte un appel d'API et récupère une nouvelle livraison en moins d'un mois. Les autres sources sont des instantanés figés, mis à jour seulement quand on le décide.

## Estimation de prix : quelle précision ?

La page 3 estime le prix au m² d'un bien avec LightGBM, une fourchette qui vise 8 ventes sur 10 et une explication SHAP. Entraîné sur les ventes 2021-2024, **testé sur toutes les ventes 2025** (jamais vues à l'entraînement), face à la référence évidente : le prix médian au m² de la commune l'année précédente.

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

Erreur absolue médiane en €/m² (et en % du prix réel). Le modèle bat la référence partout, mais **de justesse à Paris** : dans un arrondissement, ce qui fait le prix (étage, état, lumière) n'est pas dans DVF. La fourchette est calibrée sur les ventes 2024 (méthode conforme) ; sans elle, seules 75,5 % des ventes y tombaient. Données, méthode, valeur verte et limites : [ml/MODEL_CARD.md](ml/MODEL_CARD.md) (en anglais).

## Ligne 14 : le métro a-t-il fait monter les prix ?

Le prolongement de la ligne 14 en juin 2024 a ajouté 8 gares, de Saint-Denis Pleyel à l'aéroport d'Orly. Doubles différences sur les ventes DVF : logements à moins de 800 m d'une nouvelle gare contre logements à 1,5-3 km, avant (juillet 2021-juin 2023) et après l'ouverture.

![Étude d'événement : écart de prix près/loin par semestre](docs/line14_event_study.png)

**Résultat :** après l'ouverture, les logements près d'une nouvelle gare se sont vendus **2,3 % plus cher au m²** que l'anneau lointain, par rapport à 2021-2023 (intervalle à 95 % : +0,2 % à +5,8 %, bootstrap sauvage par grappes sur 8 zones de gare). Mais un **placebo avec une fausse ouverture en juillet 2022 trouve déjà +3,7 %** : l'écart bougeait avant le premier métro. L'étude ne trouve donc **pas d'effet de l'ouverture qu'elle puisse démontrer**. Elle ne mesure que l'ouverture : les gares étaient annoncées des années avant 2021. Méthode, placebos, variantes et limites : [study/README.md](study/README.md) (en anglais).

## Organisation du dépôt

```
ingestion/      téléchargement et chargement des données ouvertes brutes dans DuckDB
transform/      projet dbt : staging / intermediate / marts / tests
commute/        moteur de temps de trajet en transports en commun (r5py)
orchestration/  assets Dagster
ml/             modèle de prix au m², évaluation, fiche modèle
study/          étude en doubles différences sur la ligne 14
app/            app Streamlit (FR/EN)
docs/           captures d'écran, schéma d'architecture
tests/          tests Python
```

Les données, fichiers DuckDB, modèles et secrets ne sont jamais versionnés : le produit, c'est le pipeline, pas les fichiers.

## Licence

[MIT](LICENSE). Chaque source de données conserve sa propre licence ; elles sont vérifiées et listées jeu par jeu en phase 1.
