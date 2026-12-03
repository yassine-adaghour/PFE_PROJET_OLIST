
"""Lecture des CSV nettoyés et jointures (Personne 2, semaine 2).

- lire_table / lire_toutes : lecture des CSV avec conversion des dates.
- commandes_enrichies : une ligne par commande.
- lignes_articles : une ligne par article avec catégorie en anglais.
- controle_jointures : vérification de la cohérence des jointures.
"""

import pandas as pd
from src.etl import config
from mlxtend.frequent_patterns import association_rules
from mlxtend.frequent_patterns import apriori

def lire_table(table, dossier=None):
    """Lit le CSV nettoyé d'une table avec conversion des dates."""
    return pd.read_csv(
        config.chemin_csv(table, dossier),
        parse_dates=config.COLONNES_DATES.get(table, [])
    )


def lire_toutes(dossier=None):
    """Lit toutes les tables et retourne un dictionnaire."""
    return {
        table: lire_table(table, dossier)
        for table in config.TABLES
    }


def avis_unique(reviews):
    """Conserve le dernier avis de chaque commande."""
    r = reviews.sort_values(
        ["review_answer_timestamp", "review_id"]
    ).drop_duplicates("order_id", keep="last")

    return r[["order_id", "review_score"]]


def lignes_articles(t):
    """
    Retourne une ligne par article vendu avec :
    commande, client, produit, catégorie anglaise et vendeur.
    """

    # Correction : le nom de la clé est category_translation
    tr = t["category_translation"]

    # Traduction des catégories en anglais
    produits = t["products"][
        ["product_id", "product_category_name"]
    ].merge(
        tr,
        on="product_category_name",
        how="left"
    )

    # Si la traduction est absente, conserver le nom original
    produits["categorie"] = (
        produits["product_category_name_english"]
        .fillna(produits["product_category_name"])
        .replace({"inconnu": "unknown"})
    )

    # Jointure commandes et clients
    commandes = t["orders"].merge(
        t["customers"][
            ["customer_id", "customer_unique_id", "customer_state"]
        ],
        on="customer_id",
        how="left"
    )

    # Jointure articles et commandes
    x = t["order_items"].merge(
        commandes,
        on="order_id",
        how="left"
    )

    # Jointure avec les produits et les catégories
    x = x.merge(
        produits[["product_id", "categorie"]],
        on="product_id",
        how="left"
    )

    # Jointure avec les vendeurs
    x = x.merge(
        t["sellers"][["seller_id", "seller_state"]],
        on="seller_id",
        how="left"
    )

    return x


def commandes_enrichies(t):
    """
    Retourne une ligne par commande avec :
    client, nombre d'articles, chiffre d'affaires,
    transport, paiements et note.
    """

    # Commandes et clients
    c = t["orders"].merge(
        t["customers"][
            ["customer_id", "customer_unique_id", "customer_state"]
        ],
        on="customer_id",
        how="left"
    )

    # Agrégation des articles
    art = (
        t["order_items"]
        .groupby("order_id")
        .agg(
            nb_articles=("order_item_id", "size"),
            ca_articles=("price", "sum"),
            transport=("freight_value", "sum")
        )
        .reset_index()
    )

    # Agrégation des paiements
    pay = (
        t["order_payments"]
        .groupby("order_id")
        .agg(
            nb_paiements=("payment_sequential", "size"),
            valeur_payee=("payment_value", "sum")
        )
        .reset_index()
    )

    # Jointures finales
    c = (
        c.merge(art, on="order_id", how="left")
        .merge(pay, on="order_id", how="left")
        .merge(
            avis_unique(t["order_reviews"]),
            on="order_id",
            how="left"
        )
    )

    # Remplacer les valeurs manquantes par zéro
    for col in (
        "nb_articles",
        "ca_articles",
        "transport",
        "nb_paiements",
        "valeur_payee"
    ):
        c[col] = c[col].fillna(0)

    return c


def controle_jointures(t):
    """
    Vérifie la cohérence des jointures :
    nombre de lignes, sommes et valeurs manquantes.
    """

    la = lignes_articles(t)
    ce = commandes_enrichies(t)

    cas = [
        (
            "lignes_articles : une ligne par article",
            len(t["order_items"]),
            len(la)
        ),
        (
            "commandes_enrichies : une ligne par commande",
            len(t["orders"]),
            len(ce)
        ),
        (
            "commandes_enrichies : order_id unique",
            len(ce),
            ce["order_id"].nunique()
        ),
        (
            "somme des prix conservée (articles)",
            round(t["order_items"]["price"].sum(), 2),
            round(la["price"].sum(), 2)
        ),
        (
            "somme des prix conservée (commandes)",
            round(t["order_items"]["price"].sum(), 2),
            round(ce["ca_articles"].sum(), 2)
        ),
        (
            "somme du transport conservée",
            round(t["order_items"]["freight_value"].sum(), 2),
            round(ce["transport"].sum(), 2)
        ),
        (
            "somme des paiements conservée",
            round(t["order_payments"]["payment_value"].sum(), 2),
            round(ce["valeur_payee"].sum(), 2)
        ),
        (
            "articles sans client retrouvé",
            0,
            int(la["customer_unique_id"].isna().sum())
        ),
        (
            "articles sans catégorie",
            0,
            int(la["categorie"].isna().sum())
        ),
        (
            "articles sans état de vendeur",
            0,
            int(la["seller_state"].isna().sum())
        )
    ]

    out = pd.DataFrame(
        cas,
        columns=["contrôle", "attendu", "obtenu"]
    )

    out["ok"] = [
        bool(abs(a - b) < 0.01)
        for a, b in zip(out["attendu"], out["obtenu"])
    ]

    return out

def construire_paniers(t):
    """Construit les paniers de catégories des commandes livrées."""

    articles = lignes_articles(t)

    # Garder uniquement les commandes livrées
    commandes_livrees = t["orders"].loc[
        t["orders"]["order_status"] == "delivered",
        "order_id"
    ]

    articles = articles[
        articles["order_id"].isin(commandes_livrees)
    ]

    # Construire un panier avec les catégories distinctes
    paniers = (
        articles
        .dropna(subset=["categorie"])
        .query("categorie != 'unknown'")
        .groupby("order_id")["categorie"]
        .apply(lambda x: sorted(set(x)))
    )

    return paniers
def filtrer_paniers(paniers):
    """Garde les commandes contenant au moins 2 catégories différentes."""

    paniers_multi = paniers[paniers.apply(len) >= 2]

    return paniers_multi
def verifier_paniers(paniers, paniers_multi):
    """Vérifie les paniers avant et après le filtrage."""

    resultats = {
        "Nombre total de commandes": len(paniers),
        "Commandes avec au moins 2 catégories": len(paniers_multi),
        "Commandes avec une seule catégorie": len(paniers) - len(paniers_multi),
        "Catégories différentes maximum": max(
            (len(p) for p in paniers),
            default=0
        ),
        "Paniers vides": int(paniers.apply(len).eq(0).sum())
    }

    return pd.DataFrame(
        list(resultats.items()),
        columns=["Indicateur", "Valeur"]
    )
def analyser_paniers(t):
    """
    Exécute la préparation, le filtrage et la vérification des paniers.
    """

    # 1. Construire les paniers
    paniers = construire_paniers(t)

    # 2. Garder les commandes avec au moins 2 catégories
    paniers_multi = filtrer_paniers(paniers)

    # 3. Vérifier les résultats
    verification = verifier_paniers(paniers, paniers_multi)

    return {
        "paniers": paniers,
        "paniers_multi": paniers_multi,
        "verification": verification
    }

def creer_matrice_paniers(paniers_multi):
    """
    Crée une matrice binaire :
    une ligne par commande et une colonne par catégorie.
    """

    articles = paniers_multi.explode().rename("categorie").reset_index()

    matrice = pd.crosstab(
        articles["order_id"],
        articles["categorie"]
    )

    return matrice.astype(bool)


def extraire_itemsets(matrice, min_support=0.005):
    """
    Extrait les ensembles fréquents de catégories avec Apriori.
    """

    itemsets = apriori(
        matrice,
        min_support=min_support,
        use_colnames=True
    )

    itemsets["length"] = itemsets["itemsets"].apply(len)

    return itemsets.sort_values(
        by="support",
        ascending=False
    ).reset_index(drop=True)

def extraire_regles(itemsets, num_itemsets, min_confidence=0.30, min_lift=1.0):
    """
    Génère les règles d'association et conserve
    celles dont le lift est supérieur au seuil défini.
    """

    if itemsets.empty or not (itemsets["length"] >= 2).any():
        return pd.DataFrame()

    regles = association_rules(
        itemsets,
        num_itemsets=num_itemsets,
        metric="confidence",
        min_threshold=min_confidence
    )

    regles = regles[regles["lift"] > min_lift].copy()

    return regles.sort_values(
        by=["lift", "confidence"],
        ascending=False
    ).reset_index(drop=True)

def exporter_resultats_apriori(matrice, itemsets, regles):
    """Exporte les résultats de l'analyse Apriori."""

    from pathlib import Path
    from src.etl import config

    dossier = config.RESULTS
    dossier.mkdir(parents=True, exist_ok=True)

    matrice.to_csv(dossier / "matrice_paniers.csv")
    itemsets.to_csv(dossier / "frequent_itemsets.csv", index=False)

    regles_export = regles.copy()

    for col in ["antecedents", "consequents"]:
        regles_export[col] = regles_export[col].apply(
            lambda x: ", ".join(sorted(x))
        )

    regles_export.to_csv(
        dossier / "association_rules.csv",
        index=False
    )

    return dossier
