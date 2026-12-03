"""Contrôles après chargement : lignes, sommes, lignes orphelines (Personne 2, semaine 2).

Ce module ne dépend pas de MySQL : il marche avec toute connexion DB-API (MySQL ou SQLite), ce qui permet de le tester
sans serveur. Il est appelé par ``to_mysql.py`` à la fin de l'import, et contient aussi l'outil d'essai sur SQLite.
"""
import re
import sqlite3

import numpy as np
import pandas as pd

from src.etl import config


# ----------------------------------------------------------------------------------------------- schéma
def instructions_schema(chemin=None):
    """Lit schema.sql et retourne la liste des instructions SQL (une par point-virgule)."""
    texte = (chemin or config.SCHEMA_SQL).read_text(encoding="utf-8")
    texte = re.sub(r"--[^\n]*", "", texte)
    return [s.strip() for s in texte.split(";") if s.strip()]


def creer_schema(cursor):
    """Exécute schema.sql (MySQL). Échoue si les tables existent déjà : on ne supprime jamais rien ici."""
    for ins in instructions_schema():
        cursor.execute(ins)


def adapter_sqlite(instruction):
    """Adapte une instruction MySQL de schema.sql à SQLite (essais sans serveur MySQL)."""
    s = re.sub(r"\)\s*ENGINE=InnoDB[^;]*$", ")", instruction)
    return s.replace("INT AUTO_INCREMENT", "INTEGER")


def sqlite_vide():
    """Base SQLite en mémoire avec le schéma de schema.sql (clés étrangères actives)."""
    conn = sqlite3.connect(":memory:")
    conn.execute("PRAGMA foreign_keys = ON")
    for ins in instructions_schema():
        conn.execute(adapter_sqlite(ins))
    conn.commit()
    return conn


# ----------------------------------------------------------------------------------------------- chargement d'essai
def _valeurs(df):
    d = df.copy()
    for c in d.columns:
        if pd.api.types.is_datetime64_any_dtype(d[c]):
            d[c] = d[c].dt.strftime("%Y-%m-%d %H:%M:%S")
    d = d.astype(object).where(d.notna(), None)
    return [tuple(x.item() if isinstance(x, np.generic) else x for x in ligne) for ligne in d.itertuples(index=False, name=None)]


def charger_sqlite(conn, tables, lot=5000):
    """Chargement d'essai dans SQLite (même ordre que le vrai import). Utilisé par les tests et le notebook."""
    cur = conn.cursor()
    for t in config.TABLES:
        df = tables[t]
        sql = f"INSERT INTO {t} ({', '.join(df.columns)}) VALUES ({', '.join(['?'] * df.shape[1])})"
        donnees = _valeurs(df)
        for i in range(0, len(donnees), lot):
            cur.executemany(sql, donnees[i:i + lot])
    conn.commit()


# ----------------------------------------------------------------------------------------------- contrôles
def _un(cursor, sql):
    cursor.execute(sql)
    return cursor.fetchone()[0]


def controler(conn, tables):
    """Contrôles après chargement. ``tables`` : dict {table: DataFrame lu dans les CSV}.

    Retourne un tableau (type, contrôle, attendu, obtenu, ok). category_translation peut contenir PLUS de lignes que le CSV
    (catégories ajoutées à la main, règle déjà présente dans to_mysql.py) ; toutes les autres tables doivent être égales.
    """
    cur = conn.cursor()
    lignes = [("lignes", t, len(tables[t]), _un(cur, f"SELECT COUNT(*) FROM {t}")) for t in config.TABLES]
    for nom, (t, c) in {"order_items.price": ("order_items", "price"), "order_items.freight_value": ("order_items", "freight_value"),
                        "order_payments.payment_value": ("order_payments", "payment_value")}.items():
        lignes.append(("somme", nom, round(float(tables[t][c].sum()), 2), round(float(_un(cur, f"SELECT SUM({c}) FROM {t}")), 2)))
    orphelins = {
        "orders sans client": "SELECT COUNT(*) FROM orders o LEFT JOIN customers c ON c.customer_id = o.customer_id WHERE c.customer_id IS NULL",
        "articles sans commande": "SELECT COUNT(*) FROM order_items i LEFT JOIN orders o ON o.order_id = i.order_id WHERE o.order_id IS NULL",
        "articles sans produit": "SELECT COUNT(*) FROM order_items i LEFT JOIN products p ON p.product_id = i.product_id WHERE p.product_id IS NULL",
        "articles sans vendeur": "SELECT COUNT(*) FROM order_items i LEFT JOIN sellers s ON s.seller_id = i.seller_id WHERE s.seller_id IS NULL",
        "paiements sans commande": "SELECT COUNT(*) FROM order_payments p LEFT JOIN orders o ON o.order_id = p.order_id WHERE o.order_id IS NULL",
        "avis sans commande": "SELECT COUNT(*) FROM order_reviews r LEFT JOIN orders o ON o.order_id = r.order_id WHERE o.order_id IS NULL",
    }
    for nom, sql in orphelins.items():
        lignes.append(("orphelins", nom, 0, _un(cur, sql)))
    out = pd.DataFrame(lignes, columns=["type", "contrôle", "attendu", "obtenu"])
    ok = []
    for _, r in out.iterrows():
        a, b = float(r["attendu"]), float(r["obtenu"])
        ok.append(bool(b >= a) if r["contrôle"] == "category_translation" else bool(abs(a - b) < 0.01))
    out["ok"] = ok
    out[["attendu", "obtenu"]] = out[["attendu", "obtenu"]].astype(object)
    entier = out["type"] != "somme"
    out.loc[entier, ["attendu", "obtenu"]] = out.loc[entier, ["attendu", "obtenu"]].astype(float).astype(int)
    return out
