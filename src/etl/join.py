"""Lecture des CSV nettoyés et jointures (Personne 2, semaine 2).

- ``lire_table`` / ``lire_toutes`` : lecture avec les dates converties (``parse_dates``), car après export CSV elles sont du texte.
- ``commandes_enrichies`` : une ligne par commande (client, articles, paiements, avis).
- ``lignes_articles`` : une ligne par article (commande, client, produit, catégorie en anglais, vendeur).
- ``controle_jointures`` : vérifie que les jointures ne perdent ni ne dupliquent aucune ligne et conservent les totaux.
"""
import pandas as pd

from src.etl import config


def lire_table(table, dossier=None):
    """Lit le CSV nettoyé d'une table, dates converties en datetime."""
    return pd.read_csv(config.chemin_csv(table, dossier), parse_dates=config.COLONNES_DATES.get(table, []))


def lire_toutes(dossier=None):
    """Lit les 9 tables et retourne un dict {nom_table: DataFrame}."""
    return {t: lire_table(t, dossier) for t in config.TABLES}


def avis_unique(reviews):
    """Un seul avis par commande : le plus récent (réponse la plus tardive), comme la règle des KPI."""
    r = reviews.sort_values(["review_answer_timestamp", "review_id"]).drop_duplicates("order_id", keep="last")
    return r[["order_id", "review_score"]]


def lignes_articles(t):
    """Une ligne par article vendu, avec la commande, le client, le produit, la catégorie anglaise et le vendeur."""
    tr = t["product_category_name_translation"]
    produits = t["products"][["product_id", "product_category_name"]].merge(tr, on="product_category_name", how="left")
    # catégorie sans traduction (ou « inconnu ») : on garde le nom d'origine, « inconnu » devient unknown
    produits["categorie"] = produits["product_category_name_english"].fillna(produits["product_category_name"]).replace({"inconnu": "unknown"})
    commandes = t["orders"].merge(t["customers"][["customer_id", "customer_unique_id", "customer_state"]], on="customer_id", how="left")
    x = t["order_items"].merge(commandes, on="order_id", how="left")
    x = x.merge(produits[["product_id", "categorie"]], on="product_id", how="left")
    x = x.merge(t["sellers"][["seller_id", "seller_state"]], on="seller_id", how="left")
    return x


def commandes_enrichies(t):
    """Une ligne par commande : client, nombre d'articles, CA des articles, transport, valeur payée, note."""
    c = t["orders"].merge(t["customers"][["customer_id", "customer_unique_id", "customer_state"]], on="customer_id", how="left")
    art = t["order_items"].groupby("order_id").agg(nb_articles=("order_item_id", "size"), ca_articles=("price", "sum"), transport=("freight_value", "sum")).reset_index()
    pay = t["order_payments"].groupby("order_id").agg(nb_paiements=("payment_sequential", "size"), valeur_payee=("payment_value", "sum")).reset_index()
    c = c.merge(art, on="order_id", how="left").merge(pay, on="order_id", how="left").merge(avis_unique(t["order_reviews"]), on="order_id", how="left")
    for col in ("nb_articles", "ca_articles", "transport", "nb_paiements", "valeur_payee"):
        c[col] = c[col].fillna(0)      # commande sans article ou sans paiement : 0 et non « manquant »
    return c


def controle_jointures(t):
    """Contrôles de cohérence des jointures. Retourne un tableau (contrôle, attendu, obtenu, ok)."""
    la, ce = lignes_articles(t), commandes_enrichies(t)
    cas = [
        ("lignes_articles : une ligne par article", len(t["order_items"]), len(la)),
        ("commandes_enrichies : une ligne par commande", len(t["orders"]), len(ce)),
        ("commandes_enrichies : order_id unique", len(ce), ce["order_id"].nunique()),
        ("somme des prix conservée (articles)", round(t["order_items"]["price"].sum(), 2), round(la["price"].sum(), 2)),
        ("somme des prix conservée (commandes)", round(t["order_items"]["price"].sum(), 2), round(ce["ca_articles"].sum(), 2)),
        ("somme du transport conservée", round(t["order_items"]["freight_value"].sum(), 2), round(ce["transport"].sum(), 2)),
        ("somme des paiements conservée", round(t["order_payments"]["payment_value"].sum(), 2), round(ce["valeur_payee"].sum(), 2)),
        ("articles sans client retrouvé", 0, int(la["customer_unique_id"].isna().sum())),
        ("articles sans catégorie (même « unknown »)", 0, int(la["categorie"].isna().sum())),
        ("articles sans État de vendeur", 0, int(la["seller_state"].isna().sum())),
    ]
    out = pd.DataFrame(cas, columns=["contrôle", "attendu", "obtenu"])
    out["ok"] = [bool(abs(a - b) < 0.01) for a, b in zip(out["attendu"], out["obtenu"])]
    return out
