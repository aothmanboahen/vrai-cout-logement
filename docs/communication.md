# Communication drafts

Drafts to adapt, not to paste as they are. Every number comes from the README and can be traced to the code; if a refresh changes a number, update it here too.

## CV bullet

**FR**

> **Le vrai coût d'un logement** (projet personnel, [app en ligne](https://vrai-cout-logement.streamlit.app/)) : pipeline de bout en bout sur 2,4 M de lignes de ventes immobilières (DVF) et d'autres données ouvertes (DPE, bâtiments, risques, Insee, transports), avec DuckDB, dbt (122 tests) et Dagster ; temps de trajet (r5py), modèle de prix LightGBM (erreur médiane 12,3 % contre 15,1 % pour la référence, testé sur 2025) et étude en doubles différences sur la ligne 14 avec placebos ; app Streamlit bilingue mise à jour automatiquement (GitHub Actions).

**EN**

> **Le vrai coût d'un logement** (personal project, [live app](https://vrai-cout-logement.streamlit.app/)): end-to-end pipeline on 2.4 M property-sale records (DVF) and other open data (energy labels, buildings, hazards, census, transit), with DuckDB, dbt (122 tests) and Dagster; transit travel times (r5py), a LightGBM price model (12.3% median error vs a 15.1% baseline, tested on 2025) and a difference-in-differences study of the Line 14 extension with placebo tests; bilingual Streamlit app refreshed automatically (GitHub Actions).

Short version, if the CV is tight: *Built a live app ranking Île-de-France communes by the true 10-year cost of a home, from 2.4 M public sales records (DuckDB, dbt, Dagster, LightGBM, Streamlit).*

## LinkedIn post (FR)

> Un appartement de 53 m² coûte environ 230 000 € à Bussy-Saint-Georges. Le même prix qu'à Fontainebleau.
>
> Sauf que depuis Fontainebleau, Châtelet est à 84 minutes au lieu de 46. Sur 10 ans, ça fait 2 850 heures de transport en plus. Et il y a beaucoup plus de passoires thermiques : environ 11 000 € de plus en énergie et en rénovation.
>
> Ce n'est pas un cas isolé. Sur les 13 118 paires de communes franciliennes où l'appartement coûte le même prix, un quart ont 30 minutes d'écart ou plus sur le trajet vers Châtelet.
>
> J'ai construit une app qui fait ce calcul pour vous : vous entrez votre salaire et votre lieu de travail, elle classe les communes d'Île-de-France par le vrai coût sur 10 ans (achat, trajets, énergie, rénovation), avec les risques d'inondation et d'argile en alerte.
>
> Deux autres choses que les données m'ont apprises :
> - Le prix médian d'un appartement en Île-de-France a bougé de +0,9 % en cinq ans. À composition fixe, il a baissé de 8,6 %. Paris pèse simplement plus lourd dans les ventes.
> - J'ai cherché si la ligne 14 avait fait monter les prix autour de ses nouvelles gares. Premier résultat : +2,3 %. Puis le test placebo a échoué : l'écart bougeait déjà avant l'ouverture. Conclusion honnête, pas d'effet démontrable.
>
> Derrière : 2,4 millions de lignes DVF, les DPE, les données Insee, les horaires de transport, DuckDB, dbt, Dagster, un modèle LightGBM et une mise à jour automatique à chaque nouvelle livraison DVF. Tout le code est public.
>
> L'app : https://vrai-cout-logement.streamlit.app/
> Le code : https://github.com/aothmanboahen/vrai-cout-logement
>
> Je cherche un poste de data scientist ou d'analytics engineer. Si vous avez un retour sur l'app, je suis preneur.

## 90-second interview pitch

Roughly 220 words each, about 90 seconds spoken. Learn the structure, not the words: the question, one finding, how it's built, what went wrong and what that taught me.

**FR**

> Mon projet s'appelle « Le vrai coût d'un logement ». Il part d'une question simple : deux appartements au même prix coûtent-ils la même chose à habiter ? En Île-de-France, non. Un 53 m² coûte environ 230 000 € à Bussy-Saint-Georges comme à Fontainebleau, mais depuis Fontainebleau on met 38 minutes de plus pour aller à Châtelet, soit 2 850 heures sur 10 ans, et l'énergie et la rénovation coûtent environ 11 000 € de plus.
>
> J'ai construit l'app qui fait ce calcul pour n'importe qui : salaire et lieu de travail en entrée, communes classées par coût réel sur 10 ans en sortie. Derrière, il y a 2,4 millions de lignes DVF et d'autres données publiques, chargées dans DuckDB, transformées avec dbt et 122 tests, orchestrées par Dagster, et republiées automatiquement par GitHub Actions à chaque nouvelle livraison.
>
> La partie dont je suis le plus fier, c'est la qualité des données. Dans DVF, le prix de la vente est répété sur chaque ligne : additionner naïvement donne onze fois le vrai total. Et sur la ligne 14, j'ai trouvé +2,3 % près des nouvelles gares, mais mon test placebo a échoué : j'ai donc conclu qu'il n'y avait pas d'effet démontrable, plutôt que de publier un faux résultat.
>
> L'app est en ligne, en français et en anglais, et tout le code est public.

**EN**

> My project is called "Le vrai coût d'un logement", the true cost of a home. It starts from a simple question: do two flats at the same price cost the same to live in? In the Paris region, they don't. A 53 square-metre flat costs about 230,000 euros in both Bussy-Saint-Georges and Fontainebleau. But from Fontainebleau, the trip to central Paris takes 38 minutes longer, which is 2,850 hours over ten years, and energy and renovation cost about 11,000 euros more.
>
> So I built an app that does this for anyone: you enter your salary and where you work, and it ranks every commune by its true ten-year cost. Behind it are 2.4 million property-sale records and other public data, loaded into DuckDB, transformed with dbt and 122 tests, orchestrated with Dagster, and republished by GitHub Actions whenever new data comes out.
>
> The part I'm proudest of is data quality. In the sales data, each sale's price is repeated on every row, so a naive sum is eleven times the real total. And when I studied the new Line 14 metro stations, I first found a 2.3% price rise. Then my placebo test failed, so I reported no demonstrable effect instead of a false result.
>
> The app is live in French and English, and all the code is public.
