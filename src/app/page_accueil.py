"""Page d'accueil (T1) : présente le projet (problématique, objectifs, périmètre, public, données, pipeline, choix techniques, limites, perspectives, glossaire).

Les chiffres (commandes, clients, période…) sont calculés depuis les données ; le texte décrit le projet tel qu'il est construit dans ce dépôt.
"""
import pandas as pd

from src.app import formats as fm
from src.app import glossaire, socle

PROBLEMATIQUE = ("Une place de marché en ligne génère des milliers de commandes par mois, mais ses décideurs voient rarement l'ensemble : combien vend-on, à qui, où perd-on du temps "
                 "à livrer, et ce retard coûte-t-il de la satisfaction ? **Comment transformer les données transactionnelles d'Olist en indicateurs fiables et en analyses qui "
                 "aident chacun (manager, logisticien, analyste) à décider ?**")

OBJECTIFS = ["Fiabiliser les données : clés, relations et cohérence des 9 tables, chargées dans une base MySQL et contrôlées.",
             "Mesurer l'activité (chiffre d'affaires, panier, clients, satisfaction) avec contexte : variation, tendance, décomposition.",
             "Mesurer la performance logistique (délais, retards, étapes) et démontrer son lien avec la note des clients.",
             "Comprendre les clients (segmentation RFM, rétention) et ce qui s'achète ensemble (règles d'association).",
             "Fournir une prévision validée par rétro-test et un test statistique, avec leurs limites.",
             "Évaluer l'effet d'une promotion (Black Friday) par une méthode de différence de différences."]

PUBLIC = [("Manager", "Pilote l'activité : où est le chiffre d'affaires, comment il évolue, quelles catégories et quels États agir en priorité."),
          ("Logisticien", "Suit la livraison : respect des délais, étapes lentes, vendeurs et trajets à risque, effet sur la satisfaction."),
          ("Analyste", "Explore les clients et les paniers, vérifie les hypothèses (prévision, test statistique, promotion).")]

CHOIX = pd.DataFrame([
    ("Python et pandas", "Manipuler 100 000 commandes et leurs jointures avec du code testable et reproductible."),
    ("MySQL", "Base relationnelle avec clés primaires, clés étrangères et index : garantit l'intégrité des relations entre tables."),
    ("Streamlit", "Tableau de bord web en Python pur : le même langage pour le calcul et l'affichage, filtres interactifs."),
    ("Logique séparée de l'affichage", "Le contenu des pages est calculé dans src/app/ sans Streamlit : on peut le tester sans lancer le serveur."),
    ("Apriori écrit à la main", "Contrôler précisément les définitions (support, confiance, lift, IC bootstrap) et les expliquer."),
    ("Rétro-test pour la prévision", "L'historique est court : on choisit le modèle sur son erreur réelle, pas sur sa sophistication."),
    ("Tests automatisés", "Chaque KPI est comparé à un calcul indépendant (pandas direct, SQL) sur un petit jeu de données contrôlé."),
], columns=["choix", "justification"])

LIMITES = ["Données historiques (2016-2018) : les résultats décrivent le passé de cette place de marché, pas son état actuel.",
           "Historique court (une vingtaine de mois complets) : pas de saisonnalité estimable, prévision à court terme seulement.",
           "Très peu de paniers à plusieurs catégories (moins de 1 %) : les règles d'association reposent sur quelques dizaines de commandes.",
           "Le lien retard / note est une association observée, pas une cause démontrée.",
           "Les mois de début et de fin de l'extraction sont incomplets : ils sont repérés automatiquement et exclus des tendances.",
           "Aucune donnée de coût ni de marge : le tableau de bord mesure le chiffre d'affaires, pas la rentabilité."]

PERSPECTIVES = ["Alimenter le tableau de bord en continu depuis MySQL au lieu des CSV nettoyés.",
                "Ajouter une carte du Brésil (coordonnées de la table geolocation) pour les retards et les délais.",
                "Estimer une prévision saisonnière quand plus de deux années d'historique seront disponibles.",
                "Tester par expérience (A/B) les actions de réachat proposées pour les segments de clients.",
                "Ajouter les coûts logistiques pour passer du chiffre d'affaires à la marge."]


def page_accueil(t, **_filtres):
    c, cl_, s, p = t["_commandes"], t["customers"], t["sellers"], t["products"]
    debut_data, fin_data = c["order_purchase_timestamp"].min(), c["order_purchase_timestamp"].max()
    kpis = [("Commandes", fm.nombre(len(c)), "toutes les commandes de la base (tous statuts)"),
            ("Clients uniques", fm.nombre(cl_["customer_unique_id"].nunique()), "customer_unique_id"),
            ("Vendeurs", fm.nombre(len(s)), "table sellers"),
            ("Produits", fm.nombre(len(p)), "table products"),
            ("Période de la base", f"{debut_data:%m/%Y} à {fin_data:%m/%Y}", f"commandes du {debut_data:%d/%m/%Y} au {fin_data:%d/%m/%Y} ; analyse sur {socle.DEBUT} à {socle.FIN}")]
    blocs = [
        {"section": "Projet", "titre": "Problématique", "texte": PROBLEMATIQUE, "ouvert": True},
        {"section": "Projet", "titre": "Objectifs", "texte": "\n".join(f"{i}. {o}" for i, o in enumerate(OBJECTIFS, 1)), "ouvert": True},
        {"section": "Projet", "titre": "Périmètre et public cible", "texte": (
            f"**Périmètre** : {fm.nombre(len(c))} commandes passées entre {debut_data:%m/%Y} et {fin_data:%m/%Y} (analyse du {socle.DEBUT} au {socle.FIN}, mois complets), "
            "9 tables : clients, commandes, articles, paiements, avis, produits, vendeurs, traduction des catégories, géolocalisation.\n\n**Trois profils** :\n" + "\n".join(f"- **{n}** : {d}" for n, d in PUBLIC)), "ouvert": True},
        {"section": "Projet", "titre": "Source des données", "texte": ("Jeu de données public **Olist Brazilian E-Commerce** (place de marché brésilienne), 2016 à 2018, environ 100 000 commandes. "
                                  "Les données sont anonymisées : les clients et les vendeurs sont identifiés par des codes. Les fichiers utilisés ici sont les CSV nettoyés (dossier data/processed)."), "ouvert": False},
        {"section": "Données et méthode", "titre": "Choix techniques et justification", "texte": "\n".join(f"- **{r['choix']}** : {r['justification']}" for _, r in CHOIX.iterrows()), "ouvert": False},
        {"section": "Limites et perspectives", "titre": "Limites du projet", "texte": "\n".join(f"- {x}" for x in LIMITES), "ouvert": True},
        {"section": "Limites et perspectives", "titre": "Perspectives", "texte": "\n".join(f"- {x}" for x in PERSPECTIVES), "ouvert": False},
        {"section": "Navigation", "titre": "Où trouver quoi", "texte": ("- **Manager** : chiffre d'affaires, panier, clients, paiement, vendeurs, satisfaction, constats et recommandations.\n"
                                    "- **Logisticien** : délais, retards, géographie, lien avec la note, vendeurs et catégories à surveiller, commandes anormales.\n"
                                    "- **Analyste** : paniers d'achat, segmentation RFM, rétention, prévision, test statistique, effet de la promotion.\n"
                                    "- **Qualité** : volumétrie, valeurs manquantes, doublons, incohérences, traitements, mois incomplets.\n"
                                    "Les filtres de la barre latérale (période, État, catégorie, paiement, statut) sont partagés entre les pages."), "ouvert": True},
    ]
    g = [{"section": "Données et méthode", "titre": "Schéma des données : tables et relations", "type": "schema_donnees", "df": pd.DataFrame({"tables": [9]}), "x_label": "", "y_label": "", "unite": "",
          "lecture": "Chaque commande (orders) est reliée à un client, à ses articles, à ses paiements et à son avis ; les articles sont reliés à un produit et à un vendeur. Les flèches vont de la table « enfant » vers la table « parent » (clé étrangère).",
          "definition": "Relations réelles du schéma MySQL (sql/schema.sql)."},
         {"section": "Données et méthode", "titre": "Schéma du pipeline : de la donnée à l'écran", "type": "schema_pipeline", "df": pd.DataFrame({"étapes": [5]}), "x_label": "", "y_label": "", "unite": "",
          "lecture": "Les données brutes sont nettoyées, chargées dans MySQL, jointes et agrégées par des modules testés, puis affichées par Streamlit.",
          "definition": "Ingestion, nettoyage, modélisation, calcul, affichage."}]
    return {"kpis": kpis, "kpi_extras": {}, "kpi_themes": [("Le jeu de données", kpis)], "comparaison": "", "graphiques": g, "tables": [("Glossaire des indicateurs", glossaire.tableau(), "Glossaire")],
            "avertissements": [], "constats": [], "recommandations": [], "blocs": blocs, "exports": [], "sections": ["Projet", "Données et méthode", "Limites et perspectives", "Navigation", "Glossaire"],
            "resume_filtres": "Cette page ne dépend d'aucun filtre.", "vide": False}
