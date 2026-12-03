"""Tests de src/etl : config, jointures, schéma SQL, contrôles de chargement (essai sur SQLite) et fonctions de lecture de to_mysql.py."""
import re
import sqlite3
import sys
import unittest
from pathlib import Path

import pandas as pd

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))

from src.etl import config, controle_chargement as cc, join  # noqa: E402

DONNEES = (config.DATA_PROCESSED / "olist_orders_dataset.csv").exists() or (config.DATA_PROCESSED / "olist_orders_clean.csv").exists()


def echantillon(t, n=1500):
    """Sous-ensemble cohérent : n commandes et toutes les lignes qui s'y rattachent."""
    o = t["orders"].head(n)
    ids = set(o.order_id)
    it = t["order_items"][t["order_items"].order_id.isin(ids)]
    e = {
        "orders": o, "order_items": it,
        "order_payments": t["order_payments"][t["order_payments"].order_id.isin(ids)],
        "order_reviews": t["order_reviews"][t["order_reviews"].order_id.isin(ids)],
        "customers": t["customers"][t["customers"].customer_id.isin(set(o.customer_id))],
        "products": t["products"][t["products"].product_id.isin(set(it.product_id))],
        "sellers": t["sellers"][t["sellers"].seller_id.isin(set(it.seller_id))],
        "geolocation": t["geolocation"].head(2000),
        "category_translation": t["category_translation"],
    }
    return e


class TestConfig(unittest.TestCase):
    def test_chemins_relatifs_a_la_racine(self):
        for p in (config.DATA_RAW, config.DATA_PROCESSED, config.RESULTS, config.SCHEMA_SQL):
            self.assertTrue(str(p).startswith(str(config.RACINE)))
        code = Path(config.__file__).read_text(encoding="utf-8") + Path(RACINE / "src" / "etl" / "to_mysql.py").read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"[A-Za-z]:\\\\Users|/home/", code.replace("/home/claude", "")), "chemin absolu dans le code")

    def test_pas_de_mot_de_passe_dans_le_code(self):
        code = (RACINE / "src" / "etl" / "to_mysql.py").read_text(encoding="utf-8")
        self.assertNotIn('"password": "', code)
        self.assertIn("config.parametres_mysql()", code)

    def test_parametres_depuis_environnement(self):
        import os
        ancien = dict(os.environ)
        try:
            os.environ.update({"MYSQL_HOST": "serveur", "MYSQL_PORT": "3307", "MYSQL_USER": "u", "MYSQL_PASSWORD": "mdp", "MYSQL_DATABASE": "ma_base"})
            p = config.parametres_mysql()
            self.assertEqual((p["host"], p["port"], p["user"], p["password"], p["database"]), ("serveur", 3307, "u", "mdp", "ma_base"))
        finally:
            os.environ.clear(); os.environ.update(ancien)

    def test_ordre_de_chargement_respecte_les_cles_etrangeres(self):
        ordre = {t: i for i, t in enumerate(config.TABLES)}
        for enfant, parent in (("orders", "customers"), ("order_items", "orders"), ("order_items", "products"), ("order_items", "sellers"),
                               ("order_payments", "orders"), ("order_reviews", "orders")):
            self.assertLess(ordre[parent], ordre[enfant])


class TestSchema(unittest.TestCase):
    def test_9_tables_et_index(self):
        ins = cc.instructions_schema()
        tables = [re.search(r"CREATE TABLE (\w+)", s).group(1) for s in ins if s.startswith("CREATE TABLE")]
        self.assertEqual(sorted(tables), sorted(config.TABLES))
        self.assertGreaterEqual(sum(s.startswith("CREATE INDEX") for s in ins), 10)

    def test_tables_creees_dans_l_ordre_des_dependances(self):
        conn = cc.sqlite_vide()                         # échoue si une clé étrangère référence une table non créée
        noms = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertTrue(set(config.TABLES) <= noms)


@unittest.skipUnless(DONNEES, "data/processed absent")
class TestChargement(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.t = join.lire_toutes()

    def test_dates_lues_comme_dates(self):
        self.assertTrue(pd.api.types.is_datetime64_any_dtype(self.t["orders"]["order_purchase_timestamp"]))
        self.assertTrue(pd.api.types.is_datetime64_any_dtype(self.t["order_reviews"]["review_answer_timestamp"]))

    def test_cles_primaires_uniques(self):
        for table, cle in config.CLES_PRIMAIRES.items():
            self.assertFalse(self.t[table].duplicated(cle).any(), table)

    def test_jointures_sans_perte_ni_doublon(self):
        res = join.controle_jointures(self.t)
        self.assertTrue(res["ok"].all(), res[~res["ok"]].to_string())

    def test_chargement_sqlite_et_controles(self):
        e = echantillon(self.t)
        conn = cc.sqlite_vide()
        cc.charger_sqlite(conn, e)
        res = cc.controler(conn, e)
        self.assertTrue(res["ok"].all(), res[~res["ok"]].to_string())
        self.assertEqual(int(res[(res["type"] == "lignes") & (res["contrôle"] == "orders")]["obtenu"].iloc[0]), 1500)

    def test_un_controle_detecte_une_ligne_manquante(self):
        e = echantillon(self.t, 300)
        conn = cc.sqlite_vide()
        cc.charger_sqlite(conn, e)
        conn.execute("PRAGMA foreign_keys = OFF")
        conn.execute("DELETE FROM order_payments WHERE rowid IN (SELECT rowid FROM order_payments LIMIT 1)")
        res = cc.controler(conn, e)
        self.assertFalse(res["ok"].all())
        self.assertIn("order_payments", res[~res["ok"]]["contrôle"].tolist())

    def test_cle_etrangere_refusee_si_parent_absent(self):
        e = echantillon(self.t, 300)
        e["customers"] = e["customers"].iloc[:-5]       # on retire des clients : les commandes deviennent orphelines
        conn = cc.sqlite_vide()
        with self.assertRaises(sqlite3.IntegrityError):
            cc.charger_sqlite(conn, e)
    def test_translation_peut_avoir_plus_de_lignes_que_le_csv(self):
        e = echantillon(self.t, 200)
        conn = cc.sqlite_vide()
        cc.charger_sqlite(conn, e)
        conn.execute("INSERT INTO category_translation VALUES ('categorie_ajoutee', 'added_category')")
        res = cc.controler(conn, e)
        self.assertTrue(res["ok"].all(), res[~res["ok"]].to_string())


@unittest.skipUnless(DONNEES, "data/processed absent")
class TestToMysqlFonctionsDeLecture(unittest.TestCase):
    """Les fonctions de lecture de to_mysql.py (version fusionnée) marchent sans serveur MySQL."""

    @classmethod
    def setUpClass(cls):
        import importlib
        import tempfile
        cls.tmp = tempfile.TemporaryDirectory()
        for t in config.TABLES:                          # to_mysql.py attend des fichiers nommés olist_<table>_clean.csv
            nom = config.chemin_csv(t).name.replace("_dataset.csv", "_clean.csv")
            if not nom.endswith("_clean.csv"):
                nom = nom.replace(".csv", "_clean.csv")
            (Path(cls.tmp.name) / nom).symlink_to(config.chemin_csv(t))
        cls.m = importlib.import_module("src.etl.to_mysql")
        cls.ancien = cls.m.DATA_DIR
        cls.m.DATA_DIR = Path(cls.tmp.name)

    @classmethod
    def tearDownClass(cls):
        cls.m.DATA_DIR = cls.ancien
        cls.tmp.cleanup()

    def test_le_module_s_importe_sans_mysql_connector(self):
        self.assertTrue(hasattr(self.m, "get_connection"))

    def test_validation_des_en_tetes_des_9_csv(self):
        self.m.validate_files()                          # lève une erreur si une colonne diffère du modèle attendu

    def test_comptage_des_lignes_csv(self):
        for cfg in self.m.TABLES:
            attendu = len(join.lire_table("category_translation" if cfg["table"] == "category_translation" else cfg["table"]))
            self.assertEqual(self.m.count_csv_rows(self.m.DATA_DIR / cfg["file"]), attendu, cfg["table"])

    def test_lecture_par_lots(self):
        cfg = next(c for c in self.m.TABLES if c["table"] == "orders")
        lots = list(self.m.read_batches(self.m.DATA_DIR / cfg["file"], cfg["columns"]))
        self.assertEqual(sum(len(b) for b in lots), 99441)
        self.assertTrue(all(len(b) <= self.m.BATCH_SIZE for b in lots))
        self.assertTrue(all(len(r) == len(cfg["columns"]) for r in lots[0]))

    def test_valeurs_vides_deviennent_null(self):
        self.assertIsNone(self.m.clean_value("  "))
        self.assertEqual(self.m.clean_value(" a "), "a")

    def test_table_vide_detectee(self):
        class Curseur:
            def execute(self, *a): pass
            def fetchone(self): return (0,)
        cfg = next(c for c in self.m.TABLES if c["table"] == "customers")
        self.assertEqual(self.m.compare_existing_table(Curseur(), cfg), "EMPTY")


if __name__ == "__main__":
    unittest.main()
