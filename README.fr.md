# Le vrai coût d'un logement

[![ci](https://github.com/aothmanboahen/vrai-cout-logement/actions/workflows/ci.yml/badge.svg)](https://github.com/aothmanboahen/vrai-cout-logement/actions/workflows/ci.yml)
[![dbt docs](https://img.shields.io/badge/dbt-docs-FF694B)](https://aothmanboahen.github.io/vrai-cout-logement/)

**Indiquez votre salaire et votre lieu de travail, et découvrez où vous pouvez vraiment acheter en Île-de-France, classé par le vrai coût d'un logement sur 10 ans, et non par son prix affiché.**

> Deux appartements au même prix. L'un est à 35 minutes de votre travail, l'autre à 70, et l'un cache 30 000 € de rénovation énergétique. Cette app montre le vrai prix.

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
git clone https://github.com/<votre-identifiant>/vrai-cout-logement.git
cd vrai-cout-logement
make help    # liste des commandes
make all     # pipeline complet : ingestion → transformation → trajets → modèle → étude
make app     # lance l'app en local
```

`uv` installe automatiquement la version de Python figée (3.12) et les dépendances verrouillées au premier `uv run`. Aucun environnement virtuel à créer à la main.

| Commande | Rôle | Disponible à partir de |
|---|---|---|
| `make ingest` | Télécharge les 7 jeux de données ouverts et les charge bruts dans DuckDB | Phase 1 |
| `make transform` | Construit et teste les modèles dbt | Phase 2 |
| `make commute` | Calcule les temps de trajet en transports vers 5 pôles d'emploi | Phase 3 |
| `make orchestrate` | Ouvre l'interface Dagster : tout le pipeline en un seul graphe d'assets | Phase 4 |
| `make app` | Lance l'app Streamlit (FR/EN) sur http://localhost:8501 | Phase 5 |
| `make train` | Entraîne et évalue le modèle de prix | Phase 6 |
| `make study` | Lance l'étude sur la ligne 14 | Phase 7 |
| `make test` | Vérifie le code (ruff) et lance les tests (pytest) | dès maintenant |

Les étapes pas encore construites s'arrêtent avec une erreur qui indique leur phase : `make all` ne fait jamais croire que le pipeline a tourné.

**Contribuer :** lancez une fois `uv run pre-commit install` pour que chaque commit soit vérifié (style du code, fichiers de données ou secrets ajoutés par erreur).

## Pipeline, CI et fraîcheur des données

Le pipeline est un seul graphe d'assets [Dagster](orchestration/README.md), des téléchargements jusqu'à l'export public, en passant par dbt et la matrice de trajets. La [documentation dbt](https://aothmanboahen.github.io/vrai-cout-logement/) décrit chaque modèle, colonne et test.

- **CI** (`ci.yml`) : à chaque push, lint puis le vrai pipeline (téléchargement, chargement, `dbt build`, tests) sur un petit échantillon : le Val-de-Marne et les ventes 2024.
- **Mise à jour** (`refresh.yml`) : une fois par mois, on demande à data.gouv.fr si une nouvelle livraison DVF existe. Si oui, toute l'Île-de-France est reconstruite et les tables agrégées (Parquet) sont publiées dans une Release GitHub. Les ventes individuelles ne sont jamais publiées.
- **Pourquoi pas tous les jours ?** DVF, la source principale, est publiée deux fois par an, en avril et en octobre ([DGFiP sur data.gouv.fr](https://www.data.gouv.fr/datasets/demandes-de-valeurs-foncieres/) : *mise à jour semestrielle*). Un run quotidien reconstruirait les mêmes données environ 180 fois par an pour rien. Une vérification mensuelle coûte un appel d'API et récupère une nouvelle livraison en moins d'un mois. Les autres sources sont des instantanés figés, mis à jour seulement quand on le décide.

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
