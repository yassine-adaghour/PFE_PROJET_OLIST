"""Tests de src/kpi/logistics.py : cas construits à la main (résultat connu) puis valeurs de référence sur les données nettoyées."""
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))

from src.etl import config  # noqa: E402
from src.kpi import logistics as lg  # noqa: E402


def mini():
    """Petit jeu de données : 7 commandes, chaque cas a un résultat attendu écrit dans les tests."""
    d = pd.Timestamp
    cmd = [  # id, statut, achat, transporteur, livraison, estimée, client
        ("A", "delivered", d("2017-03-01"), d("2017-03-03"), d("2017-03-11"), d("2017-03-21"), "c1"),   # délai 10, avance 10 -> à l'heure
        ("B", "delivered", d("2017-03-01"), d("2017-03-02"), d("2017-03-24"), d("2017-03-21"), "c1"),   # délai 23, retard 3 -> tranche 0-3
        ("C", "delivered", d("2017-03-01"), d("2017-03-02"), d("2017-03-31"), d("2017-03-21"), "c2"),   # retard 10 -> tranche > 7
        ("D", "delivered", d("2017-03-01"), d("2017-03-05"), d("2017-03-04"), d("2017-03-21"), "c2"),   # livraison avant transporteur : étape transport exclue
        ("E", "delivered", d("2017-03-01"), d("2017-03-02"), pd.NaT, d("2017-03-21"), "c2"),            # livrée sans date : exclue
        ("F", "canceled", d("2017-03-01"), pd.NaT, pd.NaT, d("2017-03-21"), "c1"),                      # non livrée
        ("G", "delivered", d("2016-10-01"), d("2016-10-02"), d("2016-10-05"), d("2016-10-20"), "c1"),   # hors période
    ]
    orders = pd.DataFrame(cmd, columns=["order_id", "order_status", "order_purchase_timestamp", "order_delivered_carrier_date",
                                        "order_delivered_customer_date", "order_estimated_delivery_date", "customer_id"])
    orders["order_approved_at"] = orders["order_purchase_timestamp"]
    customers = pd.DataFrame({"customer_id": ["c1", "c2"], "customer_unique_id": ["u1", "u2"], "customer_state": ["SP", "RJ"]})
    items = pd.DataFrame({"order_id": ["A", "B", "C", "C", "D", "E", "F", "G"], "seller_id": ["s1", "s1", "s1", "s2", "s2", "s2", "s1", "s1"],
                          "order_item_id": [1, 1, 1, 2, 1, 1, 1, 1]})
    reviews = pd.DataFrame({"review_id": ["r1", "r2", "r3", "r4", "r5"], "order_id": ["A", "B", "C", "C", "D"], "review_score": [5, 3, 1, 2, 4],
                            "review_answer_timestamp": pd.to_datetime(["2017-03-12", "2017-03-25", "2017-04-01", "2017-04-05", "2017-03-06"])})
    sellers = pd.DataFrame({"seller_id": ["s1", "s2"], "seller_state": ["SP", "SP"]})
    return {"orders": orders, "customers": customers, "order_items": items, "order_reviews": reviews, "sellers": sellers}


class TestCasConstruits(unittest.TestCase):
    def setUp(self):
        self.t = mini()
        self.o = lg.preparer(self.t)

    def test_periode_et_population(self):
        self.assertEqual(len(self.o), 6)                                  # G (2016) hors période
        self.assertEqual(sorted(lg.livraisons(self.o)["order_id"]), ["A", "B", "C", "D"])   # E (sans date) et F (annulée) exclues

    def test_delai_retard_a_l_heure(self):
        o = self.o.set_index("order_id")
        self.assertAlmostEqual(o.loc["A", "delai_jours"], 10)
        self.assertAlmostEqual(o.loc["A", "retard_jours"], -10)
        self.assertTrue(o.loc["A", "a_l_heure"])
        self.assertAlmostEqual(o.loc["B", "retard_jours"], 3)
        self.assertFalse(o.loc["B", "a_l_heure"])

    def test_taux_et_indicateurs(self):
        ind = lg.indicateurs(self.o)
        self.assertEqual(ind["commandes_periode"], 6)
        self.assertEqual(ind["livrees_sans_date"], 1)
        self.assertEqual(ind["commandes_analysees"], 4)
        self.assertAlmostEqual(ind["taux_retard"], 0.5)                   # B et C en retard sur 4
        self.assertAlmostEqual(ind["taux_service"], 0.5)
        self.assertAlmostEqual(ind["taux_service_global"], 2 / 6)         # 2 à l'heure sur 6 commandes de la période
        self.assertAlmostEqual(ind["delai_moyen_jours"], (10 + 23 + 30 + 3) / 4)

    def test_etape_negative_exclue_de_son_etape_seulement(self):
        o = self.o.set_index("order_id")
        self.assertFalse(o.loc["D", "etape_transport_ok"])                # livraison (4 mars) avant le transporteur (5 mars)
        self.assertEqual(lg.indicateurs(self.o)["etape_transport_exclues"], 1)
        self.assertAlmostEqual(o.loc["D", "delai_jours"], 3)              # mais le délai total reste compté

    def test_tranches_aux_bornes(self):
        r = pd.Series([-5.0, 0.0, 0.0001, 3.0, 3.0001, 7.0, 7.0001])
        self.assertEqual([str(x) for x in lg.tranche_retard(r)],
                         [lg.TRANCHES[0], lg.TRANCHES[0], lg.TRANCHES[1], lg.TRANCHES[1], lg.TRANCHES[2], lg.TRANCHES[2], lg.TRANCHES[3]])

    def test_un_seul_avis_par_commande_le_plus_recent(self):
        o = self.o.set_index("order_id")
        self.assertEqual(o.loc["C", "review_score"], 2)                   # r4 (5 avril) remplace r3 (1er avril)
        self.assertEqual(len(self.o), self.o["order_id"].nunique())

    def test_note_selon_retard(self):
        g = lg.note_selon_retard(self.o).set_index("tranche")
        self.assertAlmostEqual(g.loc[lg.TRANCHES[0], "note_moyenne"], 4.5)   # A (5) et D (4)
        self.assertAlmostEqual(g.loc[lg.TRANCHES[3], "note_moyenne"], 2.0)

    def test_vendeurs_commande_multi_vendeurs(self):
        v = lg.vendeurs(self.t, self.o, min_commandes=1).set_index("seller_id")
        self.assertEqual(v.loc["s1", "commandes"], 3)                     # A, B, C
        self.assertEqual(v.loc["s2", "commandes"], 2)                     # C, D (E exclue)
        self.assertAlmostEqual(v.loc["s1", "part_multi_vendeurs"], 1 / 3)  # seule C est partagée
        self.assertAlmostEqual(v.loc["s1", "note_moyenne"], (5 + 3 + 2) / 3)

    def test_note_lissee(self):
        self.assertAlmostEqual(lg.note_lissee(0, 5.0, 4.0), 4.0)           # aucun avis : moyenne générale
        self.assertAlmostEqual(lg.note_lissee(10 ** 6, 5.0, 4.0), 5.0, places=3)   # beaucoup d'avis : note observée
        self.assertAlmostEqual(lg.note_lissee(20, 5.0, 3.0, force=20), 4.0)        # autant de poids de chaque côté
        self.assertTrue(3.0 < lg.note_lissee(5, 5.0, 3.0) < 5.0)

    def test_export(self):
        with tempfile.TemporaryDirectory() as d:
            fichiers = lg.exporter(self.t, d)
            self.assertEqual(len(fichiers), 5)
            for f in fichiers:
                self.assertTrue((Path(d) / f).exists())


DONNEES = (config.DATA_PROCESSED / "olist_orders_dataset.csv").exists() or (config.DATA_PROCESSED / "olist_orders_clean.csv").exists()


@unittest.skipUnless(DONNEES, "data/processed absent")
class TestValeursDeReference(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from src.etl import join
        cls.t = join.lire_toutes()
        cls.o = lg.preparer(cls.t)

    def test_chiffres_de_reference(self):
        i = lg.indicateurs(self.o)
        self.assertEqual(i["commandes_periode"], 99092)
        self.assertEqual(i["commandes_livrees"], 96211)
        self.assertEqual(i["commandes_analysees"], 96203)
        self.assertAlmostEqual(i["delai_moyen_jours"], 12.54, places=2)
        self.assertAlmostEqual(i["taux_retard"], 0.0813, places=4)
        self.assertAlmostEqual(i["taux_service"] + i["taux_retard"], 1.0)

    def test_coherence_avec_les_kpi_de_la_semaine_2(self):
        try:
            from src.kpi import calculs as k, prep
        except ImportError:
            self.skipTest("src/kpi/calculs.py et prep.py absents (dépôt de Yassin)")
        ref = k.synthese_kpi(prep.preparer(prep.charger_brut(config.DATA_PROCESSED)))
        i = lg.indicateurs(self.o)
        self.assertAlmostEqual(i["taux_retard"], ref["taux_retard"], places=6)
        self.assertAlmostEqual(i["delai_moyen_jours"], ref["delai_moyen_jours"], places=6)

    def test_note_decroit_avec_le_retard(self):
        g = lg.note_selon_retard(self.o)["note_moyenne"].tolist()
        self.assertEqual(g, sorted(g, reverse=True))

    def test_vendeurs(self):
        v = lg.vendeurs(self.t, self.o)
        self.assertEqual(len(v), lg.paires_commande_vendeur(self.t, self.o)["seller_id"].nunique())
        mu = float(lg.paires_commande_vendeur(self.t, self.o)["review_score"].mean())
        ok = v.dropna(subset=["note_moyenne"])
        bas, haut = np.minimum(ok["note_moyenne"], mu), np.maximum(ok["note_moyenne"], mu)
        self.assertTrue(((ok["note_lissee"] >= bas - 1e-9) & (ok["note_lissee"] <= haut + 1e-9)).all())   # entre la note observée et la moyenne générale
        peu, beaucoup = v[v["avis"] < 5], v[v["avis"] >= 100]
        self.assertLess(peu["note_lissee"].std(), peu["note_moyenne"].std())                              # le lissage réduit la dispersion des petits vendeurs
        ecart = (beaucoup["note_lissee"] - beaucoup["note_moyenne"]).abs()                                 # et ne change que de force/(n+force) x écart à la moyenne
        borne = lg.FORCE_A_PRIORI / (beaucoup["avis"] + lg.FORCE_A_PRIORI) * (beaucoup["note_moyenne"] - mu).abs()
        self.assertTrue((ecart <= borne + 1e-9).all())
        self.assertLess(ecart.mean(), 0.05)
        self.assertLess(lg.correlation_retard_note(v)["rho"], 0)


if __name__ == "__main__":
    unittest.main()
