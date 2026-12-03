"""Tests du tableau de bord (semaine 5, Personne 2) : contenu des pages (src/app/donnees_app.py) et affichage (app/main.py)."""
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

import pandas as pd

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))

from src.app import donnees_app as da  # noqa: E402
from src.etl import config, join  # noqa: E402

DONNEES = (config.DATA_PROCESSED / "olist_orders_clean.csv").exists() or (config.DATA_PROCESSED / "olist_orders_dataset.csv").exists()


class FauxSt:
    """Enregistre les appels d'affichage de Streamlit ; les widgets renvoient une valeur par défaut."""

    def __init__(self, profil, mois=None):
        self.appels, self._profil, self._mois = [], profil, mois
        self.sidebar = self

    def _noter(self, nom, *a, **k):
        self.appels.append(nom)

    def radio(self, *a, **k): self._noter("radio"); return self._profil
    def selectbox(self, label, options, **k): self._noter("selectbox"); return options[0]
    def select_slider(self, label, options, value=None, **k): self._noter("select_slider"); return value
    def slider(self, label, a, b, v, **k): self._noter("slider"); return v
    def checkbox(self, label, v=False, **k): self._noter("checkbox"); return v
    def columns(self, n): return [FauxSt._Col(self) for _ in range(n)]
    def __getattr__(self, nom): return lambda *a, **k: self._noter(nom)

    class _Col:
        def __init__(self, parent): self.p = parent
        def metric(self, *a, **k): self.p._noter("metric")


def mini():
    """4 commandes à la main. A (SP, livrée, 100+50, note 5), B (RJ, livrée, 200, note 3), C (SP, livrée, 60, note 1, même client que A), D (SP, annulée)."""
    d = pd.Timestamp
    orders = pd.DataFrame({"order_id": list("ABCD"), "customer_id": ["c1", "c2", "c3", "c4"], "order_status": ["delivered"] * 3 + ["canceled"],
                           "order_purchase_timestamp": [d("2017-03-10"), d("2017-04-05"), d("2018-02-01"), d("2017-03-12")],
                           "order_approved_at": [pd.NaT] * 4, "order_delivered_carrier_date": [pd.NaT] * 4,
                           "order_delivered_customer_date": [pd.NaT] * 4, "order_estimated_delivery_date": [pd.NaT] * 4})
    customers = pd.DataFrame({"customer_id": ["c1", "c2", "c3", "c4"], "customer_unique_id": ["u1", "u2", "u1", "u4"], "customer_state": ["SP", "RJ", "SP", "SP"]})
    items = pd.DataFrame({"order_id": ["A", "A", "B", "C", "D"], "order_item_id": [1, 2, 1, 1, 1], "product_id": ["p1", "p2", "p1", "p2", "p1"],
                          "seller_id": ["s1"] * 5, "price": [100.0, 50.0, 200.0, 60.0, 80.0], "freight_value": [10.0] * 5})
    pay = pd.DataFrame({"order_id": list("ABCD"), "payment_sequential": [1] * 4, "payment_value": [170.0, 210.0, 70.0, 90.0]})
    rev = pd.DataFrame({"review_id": ["r1", "r2", "r3"], "order_id": list("ABC"), "review_score": [5, 3, 1],
                        "review_answer_timestamp": [d("2017-03-20"), d("2017-04-20"), d("2018-02-15")]})
    prod = pd.DataFrame({"product_id": ["p1", "p2"], "product_category_name": ["cama", "brinq"]})
    tr = pd.DataFrame({"product_category_name": ["cama", "brinq"], "product_category_name_english": ["bed", "toys"]})
    sellers = pd.DataFrame({"seller_id": ["s1"], "seller_state": ["SP"]})
    t = {"orders": orders, "customers": customers, "order_items": items, "order_payments": pay, "order_reviews": rev, "products": prod,
         "category_translation": tr, "sellers": sellers}
    t["_lignes"] = join.lignes_articles(t)
    t["_commandes"] = join.commandes_enrichies(t)
    return t


class TestMini(unittest.TestCase):
    def setUp(self):
        self.t = mini()

    def test_kpis_manager_a_la_main(self):
        k = da.kpi_manager(self.t)
        self.assertEqual(k["ca"], 410.0)                      # 100 + 50 + 200 + 60 : l'annulée D est exclue
        self.assertEqual(k["commandes_livrees"], 3)
        self.assertAlmostEqual(k["panier_moyen"], 410 / 3)
        self.assertEqual(k["clients"], 2)                     # u1 achète deux fois
        self.assertAlmostEqual(k["note_moyenne"], 3.0)        # (5 + 3 + 1) / 3

    def test_filtre_periode(self):
        k = da.kpi_manager(self.t, "2017-03", "2017-04")
        self.assertEqual((k["ca"], k["commandes_livrees"]), (350.0, 2))

    def test_filtre_etat(self):
        k = da.kpi_manager(self.t, etat="SP")
        self.assertEqual((k["ca"], k["commandes_livrees"], k["clients"]), (210.0, 2, 1))

    def test_les_etats_se_partagent_le_ca(self):
        total = da.kpi_manager(self.t)["ca"]
        somme = sum(da.kpi_manager(self.t, etat=e)["ca"] for e in ("SP", "RJ"))
        self.assertEqual(somme, total)

    def test_ca_par_categorie(self):
        c = da.ca_par(self.t, "categorie")
        self.assertEqual(c.loc["bed", "CA (R$)"], 300.0)      # p1 : 100 (A) + 200 (B)
        self.assertEqual(c.loc["toys", "CA (R$)"], 110.0)     # p2 : 50 (A) + 60 (C)
        self.assertAlmostEqual(c["part du CA"].sum(), 1.0)

    def test_ca_mensuel(self):
        m = da.ca_mensuel(self.t)["CA (R$)"]
        self.assertEqual(m.to_dict(), {"2017-03": 150.0, "2017-04": 200.0, "2018-02": 60.0})

    def test_mois_et_etats(self):
        self.assertEqual(da.mois_disponibles(self.t), ["2017-03", "2017-04", "2018-02"])
        self.assertEqual(da.etats_disponibles(self.t)[0], da.TOUS)


class TestApriori(unittest.TestCase):
    def setUp(self):
        self.c = pd.DataFrame({"a": ["x", "y", "z"], "b": ["w", "w", "w"], "n": [40, 15, 12], "n_a": [100, 50, 40], "n_b": [200] * 3,
                               "lift_pop": [0.1] * 3, "lift_cond": [3.0, 2.0, 1.1], "ic_bas": [2.0, 1.2, 0.8], "ic_haut": [4.0, 3.0, 1.5], "lift_taille": [5.0] * 3})

    def test_filtre_ic(self):
        self.assertEqual(da.filtrer_apriori(self.c, 10, True)["a"].tolist(), ["x", "y"])
        self.assertEqual(len(da.filtrer_apriori(self.c, 10, False)), 3)

    def test_filtre_seuil_de_paniers(self):
        self.assertEqual(da.filtrer_apriori(self.c, 20, True)["a"].tolist(), ["x"])

    def test_phrase(self):
        s = da.phrase_paire(self.c.iloc[0], 5000, 700)
        self.assertIn("pas une cause", s)
        self.assertIn("« x »", s)
        self.assertIn("40,0 %", s)          # 40 paniers sur les 100 qui contiennent x
        self.assertIn("3,0 fois", s)
        self.assertIn("de 2,0 à 4,0", s)


class TestDid(unittest.TestCase):
    def test_fichier_de_yassin(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            pd.DataFrame({"categorie": ["a"], "effet": [0.2], "p_value": [0.04]}).to_csv(d / "did_resultats.csv", index=False)
            df, src = da.lire_did(d)
            self.assertEqual(df["effet"].tolist(), [0.2])
            self.assertIn("Personne 1", src)

    def test_repli_sur_la_version_precedente(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            pd.DataFrame({"categorie": ["a"], "reaction_relative": [0.4], "p_BH": [0.5]}).to_csv(d / "bf_reaction.csv", index=False)
            df, src = da.lire_did(d)
            self.assertEqual(df["p_value"].tolist(), [0.5])
            self.assertIn("bf_reaction", src)

    def test_colonnes_manquantes(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            pd.DataFrame({"categorie": ["a"]}).to_csv(d / "did_resultats.csv", index=False)
            df, msg = da.lire_did(d)
            self.assertIsNone(df)
            self.assertIn("manquantes", msg)

    def test_aucun_fichier(self):
        with tempfile.TemporaryDirectory() as d:
            df, msg = da.lire_did(Path(d))
            self.assertIsNone(df)
            self.assertIn("aucun", msg)


@unittest.skipUnless(DONNEES, "data/processed absent")
class TestDonneesReelles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.t = da.charger()
        spec = importlib.util.spec_from_file_location("app_main", RACINE / "app" / "main.py")
        cls.main = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.main)

    def test_kpis_manager_de_reference(self):
        k = da.kpi_manager(self.t)
        self.assertEqual(k["commandes_livrees"], 96211)
        self.assertAlmostEqual(k["ca"], 13181027.13, places=2)

    def test_les_etats_se_partagent_le_ca_reel(self):
        etats = [e for e in da.etats_disponibles(self.t) if e != da.TOUS]
        somme = sum(da.kpi_manager(self.t, etat=e)["ca"] for e in etats)
        self.assertAlmostEqual(somme, da.kpi_manager(self.t)["ca"], places=2)

    def test_logisticien_coherent_avec_logistics(self):
        from src.kpi import logistics as lg
        p = da.page_logisticien(self.t)
        k = dict((a, b) for a, b, _ in p["kpis"])
        self.assertEqual(k["Commandes analysées"], "96 203")
        self.assertEqual(k["Taux de service"], "91,9 %")
        ind = lg.indicateurs(lg.preparer(self.t))
        self.assertAlmostEqual(ind["taux_retard"], 0.0813, places=3)

    def test_filtre_etat_logisticien(self):
        p = da.page_logisticien(self.t, etat="AM")
        k = dict((a, b) for a, b, _ in p["kpis"])
        self.assertEqual(k["Commandes analysées"], "145")
        self.assertTrue(any("Filtre actif" in m for m in p["avertissements"]))
        self.assertEqual(p["tables"], [])                      # aucun vendeur à 30 commandes dans l'Amazonas
        self.assertTrue(any("Aucun vendeur" in m for m in p["avertissements"]))

    def test_analyste_reference(self):
        p = da.page_analyste(self.t)
        k = dict((a, b) for a, b, _ in p["kpis"])
        self.assertEqual((k["Paniers"], k["Paniers mixtes"], k["Paires affichées"]), ("95 146", "723", "8"))
        self.assertTrue(any("Seuls 723" in m for m in p["avertissements"]))

    def test_analyste_did_affiche_ou_prevenu(self):
        p = da.page_analyste(self.t)
        textes = " ".join(p["avertissements"])
        self.assertIn("DiD", textes)

    def test_chaque_profil_a_kpis_graphiques_avertissements(self):
        for pr in da.PROFILS:
            p = da.construire_page(pr, self.t)
            self.assertGreaterEqual(len(p["kpis"]), 4, pr)
            self.assertGreaterEqual(len(p["graphiques"]), 1, pr)
            self.assertTrue(p["avertissements"], pr)
            for g in p["graphiques"]:
                self.assertIn(g["type"], ("ligne", "barres", "barres_h"))
                self.assertGreater(len(g["df"]), 0, g["titre"])

    def test_profil_inconnu(self):
        with self.assertRaises(ValueError):
            da.construire_page("Directeur", self.t)

    def test_main_streamlit_pour_chaque_profil(self):
        for pr in da.PROFILS:
            st = FauxSt(pr)
            self.main.main(st)
            self.assertIn("title", st.appels)
            self.assertIn("metric", st.appels)
            self.assertIn("warning", st.appels)
        st = FauxSt("Manager"); self.main.main(st)
        self.assertIn("select_slider", st.appels); self.assertIn("selectbox", st.appels)
        st = FauxSt("Analyste"); self.main.main(st)
        self.assertIn("slider", st.appels); self.assertIn("checkbox", st.appels)

    def test_pages_affichent_leur_profil(self):
        for fichier, profil in (("1_Manager", "Manager"), ("2_Logisticien", "Logisticien"), ("3_Analyste", "Analyste")):
            spec = importlib.util.spec_from_file_location(fichier, RACINE / "app" / "pages" / f"{fichier}.py")
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            st = FauxSt(profil)
            mod.afficher(st)
            self.assertNotIn("radio", st.appels)
            self.assertIn("title", st.appels)


if __name__ == "__main__":
    unittest.main()
