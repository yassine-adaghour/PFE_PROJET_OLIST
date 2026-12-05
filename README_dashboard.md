# Tableau de bord Olist BI (Personne 2)

Cinq pages : **Accueil** (projet, données, méthode, glossaire), **Manager**, **Logisticien**, **Analyste**, **Qualité des données**.

## Lancer
```
pip install -r requirements_mohammed.txt
# CSV nettoyés dans data/processed/ (olist_<table>_clean.csv)
streamlit run app/main.py
python -m unittest discover -s tests        # tests (aussi lisibles par pytest)
```

## Organisation
- `src/app/` : tout le calcul, sans Streamlit (donc testable) : `socle` (filtres, mois incomplets, comparaison avec la période précédente),
  `page_manager`, `page_logisticien`, `page_analyste` (Apriori, RFM, cohortes, prévision, test), `page_accueil`, `page_qualite`,
  `clients`, `prevision`, `glossaire`, `formats`. `donnees_app.py` assemble (`charger`, `construire_page`, `PROFILS`, `PAGES`).
- `app/` : affichage seulement : `main.py`, `composants.py` (KPI, filtres, blocs), `graphiques.py` (figures).
- Contrat d'une page : voir l'en-tête de `src/app/donnees_app.py`.

## Règles
- Aucun chiffre en dur : tout est calculé depuis les données filtrées. Mois incomplets détectés automatiquement (`socle.etat_des_mois`),
  tracés en pointillé et exclus des variations, moyennes mobiles et croissances.
- Variation = période effective (mois complets) comparée à la période juste avant, de même durée ; `n/a` si elle n'existe pas dans les données.
- Constats et recommandations : générés par des fonctions pures testées, et masqués si l'échantillon est trop petit.
- Filtres communs (période, État, catégorie, paiement, statut) partagés entre pages via `st.session_state`, bouton « Réinitialiser ».
- Définitions de chaque KPI : page Accueil (glossaire) et infobulles.

## Limites connues
Historique court (19 mois complets) : pas de saisonnalité estimable. Paniers multi-catégories rares (0,76 %). 30 % des « clients récurrents »
ont leur 2e commande le même jour (commandes scindées).

## Design (v2.0)

Style « SaaS dashboard » : barre latérale navy avec menu groupé (Navigation, Analyses, Outils) et pilule bleue sur la page active, en-tête (titre, sous-titre, nombre de commandes, icônes), barre de filtres en pilules, bouton **Exporter** (ZIP des tableaux de la page), cartes KPI (icône, variation ▲/▼, mini-courbe), carte « hero » bleue pour le CA (Manager), bandeau bleu (Logisticien, Qualité), carte sombre « Points clés » et « Recommandations », barres de progression (complétude des données), classement sombre des 3 premiers vendeurs, tableaux avec badges de statut, graphiques lissés (aire dégradée, barres arrondies, donut, bulles par État, carte sombre pour le retard mensuel, heatmaps indigo).

| Fichier | Rôle |
|---|---|
| `src/app/theme.py` | palette et CSS global (une seule feuille, les pages ne dupliquent pas de CSS) |
| `src/app/composants_html.py` | briques HTML pures : `carte_kpi`, `carte_hero`, `bandeau_kpi`, `carte_alerte`, `barre_progression`, `badge_delta`, `tableau_style`, `classement_sombre`... (échappement `html.escape`, une seule ligne) |
| `app/composants.py` | navigation, en-tête, filtres, `elements_page` (pure, mise en cache) et `afficher_page` (Streamlit) |
| `app/graphiques.py` | figures matplotlib à fond transparent, intégrées dans les cartes en PNG (base64) |
| `app/main.py` | assemble : CSS, navigation par boutons (`st.session_state["page"]`), filtres, cache `st.cache_data` |

Choix à connaître : les graphiques sont des **images matplotlib** (pas de survol : la valeur utile est écrite sur le graphique et dans la phrase « Lecture ») ; le CSS cible des éléments internes de Streamlit (`data-testid`) qui peuvent changer d'une version à l'autre : en cas de rendu différent, seul `theme.py` est à ajuster ; la navigation native `pages/` est absente (une seule navigation). `python app/captures_statiques.py` produit des captures de contrôle (rendu HTML, pas le vrai serveur).
