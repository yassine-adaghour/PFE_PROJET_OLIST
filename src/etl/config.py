"""Configuration commune de l'ETL (Personne 2, semaine 2).

- Tous les chemins sont relatifs à la racine du projet (calculée depuis ce fichier) : aucun chemin absolu.
- Les paramètres MySQL viennent du fichier ``.env`` (ignoré par Git) ou des variables d'environnement ;
  aucun mot de passe n'est écrit dans le code. Voir ``.env.example``.
"""
import os
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
DATA_RAW = RACINE / "data" / "raw"
DATA_PROCESSED = RACINE / "data" / "processed"
RESULTS = RACINE / "reports" / "results"
SCHEMA_SQL = RACINE / "sql" / "schema.sql"

try:  # python-dotenv est facultatif : sans lui, on lit seulement les variables d'environnement
    from dotenv import load_dotenv
    load_dotenv(RACINE / ".env")
except ImportError:  # pragma: no cover
    pass

# Les tables, dans l'ordre de chargement (les tables « parents » avant les tables qui les référencent).
TABLES = [
    "category_translation",
    "customers",
    "sellers",
    "products",
    "geolocation",
    "orders",
    "order_items",
    "order_payments",
    "order_reviews",
]

# Nom de fichier de base de chaque table (le CSV nettoyé s'appelle olist_<table>_clean.csv).
BASE_FICHIER = {t: f"olist_{t}" for t in TABLES}
BASE_FICHIER["category_translation"] = "product_category_name_translation"   # la table MySQL s'appelle category_translation

# Colonnes de dates à convertir en datetime à la lecture (sinon elles sont lues comme du texte).
COLONNES_DATES = {
    "orders": ["order_purchase_timestamp", "order_approved_at", "order_delivered_carrier_date",
               "order_delivered_customer_date", "order_estimated_delivery_date"],
    "order_items": ["shipping_limit_date"],
    "order_reviews": ["review_creation_date", "review_answer_timestamp"],
}

# Clé primaire de chaque table (sert au contrôle de doublons). geolocation : clé artificielle, pas de contrôle.
CLES_PRIMAIRES = {
    "category_translation": ["product_category_name"],
    "customers": ["customer_id"],
    "sellers": ["seller_id"],
    "products": ["product_id"],
    "orders": ["order_id"],
    "order_items": ["order_id", "order_item_id"],
    "order_payments": ["order_id", "payment_sequential"],
    "order_reviews": ["review_id", "order_id"],
}


def chemin_csv(table, dossier=None):
    """Chemin du CSV d'une table : ``olist_<table>_clean.csv`` si présent, sinon ``olist_<table>_dataset.csv`` (ou nom d'origine)."""
    dossier = Path(dossier) if dossier else DATA_PROCESSED
    base = BASE_FICHIER[table]
    for suffixe in ("_clean.csv", "_dataset.csv", ".csv"):
        f = dossier / f"{base}{suffixe}"
        if f.exists():
            return f
    raise FileNotFoundError(f"CSV introuvable pour la table {table!r} dans {dossier}")


def parametres_mysql():
    """Paramètres de connexion MySQL (depuis .env ou l'environnement). Le nom de base reste à fixer avec la Personne 1 (olist ou olist_db)."""
    return {
        "host": os.environ.get("MYSQL_HOST", "127.0.0.1"),
        "port": int(os.environ.get("MYSQL_PORT", "3306")),
        "user": os.environ.get("MYSQL_USER", "root"),
        "password": os.environ.get("MYSQL_PASSWORD", ""),
        "database": os.environ.get("MYSQL_DATABASE", "olist_db"),
    }
