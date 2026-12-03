"""Tests de src/mining/apriori_rules.py (semaine 4, Personne 2) : petits paniers à la main, force brute, données réelles."""
import itertools
import sys
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.etl import config  # noqa: E402
from src.mining import apriori_rules as ar  # noqa: E402

DONNEES = (config.DATA_PROCESSED / "olist_orders_clean.csv").exists() or (config.DATA_PROCESSED / "olist_orders_dataset.csv").exists()


def paniers_test():
    # 10 paniers : A en a 6, B en a 5, A et B ensemble 4, C seul 3, A,B,C ensemble 1 (dans les 4)
    l = [{"A", "B"}] * 3 + [{"A", "B", "C"}] + [{"A"}] * 2 + [{"B"}] + [{"C"}] * 3
    return pd.Series([frozenset(x) for x in l])


class TestMesures(unittest.TestCase):
    def setUp(self):
        self.p = paniers_test()

    def test_supports(self):
        its = ar.apriori(self.p, min_n=1, taille_max=3)
        n = dict(zip(its["itemset"], its["n"]))
        sup = dict(zip(its["itemset"], its["support"]))
        self.assertEqual(n[frozenset("A")], 6)
        self.assertAlmostEqual(sup[frozenset("A")], 0.6)
        self.assertEqual(n[frozenset("AB")], 4)
        self.assertEqual(n[frozenset("ABC")], 1)

    def test_confiance_et_lift_a_la_main(self):
        r = ar.regles(ar.apriori(self.p, min_n=1, taille_max=2), len(self.p))
        x = r[(r.antecedent == "A") & (r.consequent == "B")].iloc[0]
        self.assertAlmostEqual(x["confiance"], 4 / 6)          # n(AB)/n(A)
        self.assertAlmostEqual(x["lift"], (4 / 6) / (5 / 10))  # confiance / support(B)
        self.assertAlmostEqual(x["levier"], 0.4 - 0.6 * 0.5)

    def test_lift_symetrique(self):
        r = ar.regles(ar.apriori(self.p, min_n=1, taille_max=2), len(self.p))
        ab = r[(r.antecedent == "A") & (r.consequent == "B")].iloc[0]
        ba = r[(r.antecedent == "B") & (r.consequent == "A")].iloc[0]
        self.assertAlmostEqual(ab["lift"], ba["lift"])
        self.assertNotAlmostEqual(ab["confiance"], ba["confiance"])

    def test_min_support_fraction_et_absolu(self):
        self.assertEqual(ar.min_support_abs(0.3, 10), 3)
        self.assertEqual(ar.min_support_abs(0.31, 10), 4)       # arrondi au-dessus
        a = ar.apriori(self.p, min_support=0.4, taille_max=2)
        b = ar.apriori(self.p, min_n=4, taille_max=2)
        self.assertEqual(set(a["itemset"]), set(b["itemset"]))
        with self.assertRaises(ValueError):
            ar.apriori(self.p)
        with self.assertRaises(ValueError):
            ar.apriori(self.p, min_support=0.1, min_n=2)

    def test_apriori_contre_force_brute(self):
        import random
        rnd = random.Random(1)
        items = list("ABCDEFG")
        p = pd.Series([frozenset(rnd.sample(items, rnd.randint(1, 4))) for _ in range(300)])
        its = ar.apriori(p, min_n=12, taille_max=4)
        brute = {}
        for k in range(1, 5):
            for c in itertools.combinations(items, k):
                n = sum(1 for b in p if set(c) <= b)
                if n >= 12:
                    brute[frozenset(c)] = n
        self.assertEqual(dict(zip(its["itemset"], its["n"])), brute)

    def test_monotonie_du_seuil(self):
        a = ar.apriori(self.p, min_n=1, taille_max=3)
        b = ar.apriori(self.p, min_n=3, taille_max=3)
        self.assertTrue(set(b["itemset"]) <= set(a["itemset"]))


class TestFiltreEtLecture(unittest.TestCase):
    def setUp(self):
        self.p = paniers_test()
        self.r = ar.regles(ar.apriori(self.p, min_n=1, taille_max=2), len(self.p))

    def test_filtre_seuils(self):
        f = ar.filtrer(self.r, n_min=4, lift_min=1.0)
        self.assertTrue((f["n"] >= 4).all() and (f["lift"] >= 1.0).all())

    def test_filtre_enleve_le_doublon_symetrique(self):
        f = ar.filtrer(self.r, n_min=1, lift_min=0.0)
        paires = [frozenset((a, b)) for a, b in zip(f["antecedent"], f["consequent"])]
        self.assertEqual(len(paires), len(set(paires)))
        g = ar.filtrer(self.r, n_min=1, lift_min=0.0, symetrique=False)
        self.assertGreater(len(g), len(f))

    def test_interpreter_contient_les_chiffres(self):
        x = self.r[(self.r.antecedent == "A") & (self.r.consequent == "B")].iloc[0]
        s = ar.interpreter(x, 10)
        self.assertIn("66.7%", s)
        self.assertIn("pas une cause", s)

    def test_ic_bootstrap_contient_le_lift(self):
        lift, bas, haut = ar.ic_lift_bootstrap(self.p, "A", "B", n_boot=300)
        self.assertLessEqual(bas, lift)
        self.assertGreaterEqual(haut, lift)
        self.assertAlmostEqual(lift, ar.lift_paire(self.p, "A", "B"))

    def test_lift_taille_formule(self):
        r = ar.ajouter_lift_taille(self.r, self.p)
        tailles = self.p.map(len)
        T = tailles.sum()
        somme = (tailles * (tailles - 1)).sum()
        x = r[(r.antecedent == "A") & (r.consequent == "B")].iloc[0]
        self.assertAlmostEqual(x["attendu_taille"], somme * 6 * 5 / T ** 2)


class TestPopulationEtConditionnel(unittest.TestCase):
    def test_le_lift_conditionnel_depasse_le_lift_population(self):
        # beaucoup de paniers à un élément : le lift de population est écrasé, le conditionnel est plus haut
        l = [{"A", "B"}] * 5 + [{"A"}] * 50 + [{"B"}] * 50
        p = pd.Series([frozenset(x) for x in l])
        pop = ar.regles_population(p, min_n=1)
        cond = ar.regles_conditionnelles(p, min_n=1)
        lp = pop[(pop.antecedent == "A") & (pop.consequent == "B")].iloc[0]["lift"]
        lc = cond[(cond.antecedent == "A") & (cond.consequent == "B")].iloc[0]["lift"]
        self.assertLess(lp, 1.0)
        self.assertAlmostEqual(lc, 1.0)           # dans les paniers mixtes, A et B sont toujours ensemble : lift = 1
        self.assertGreater(lc, lp)

    def test_resume_paniers(self):
        p = paniers_test()
        s = ar.resume_paniers(p)
        self.assertEqual((s["paniers"], s["multi"]), (10, 4))


@unittest.skipUnless(DONNEES, "data/processed absent")
class TestDonneesReelles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from src.etl import join
        cls.t = join.lire_toutes(config.DATA_PROCESSED)
        cls.p = ar.construire_paniers(cls.t)

    def test_nombre_de_paniers(self):
        s = ar.resume_paniers(self.p)
        self.assertEqual(s["paniers"], 95146)
        self.assertEqual(s["multi"], 723)

    def test_pas_de_unknown(self):
        self.assertFalse(any("unknown" in b for b in self.p))

    def test_paire_de_reference(self):
        self.assertAlmostEqual(ar.lift_paire(self.p, "bed_bath_table", "home_confort"), 1.1256, places=3)
        multi = self.p[self.p.map(len) >= 2]
        self.assertAlmostEqual(ar.lift_paire(multi, "bed_bath_table", "home_confort"), 3.156, places=2)

    def test_support_categorie_principale(self):
        its = ar.apriori(self.p, min_n=1000, taille_max=1)
        self.assertEqual(its.iloc[0]["itemset"], frozenset(["bed_bath_table"]))
        self.assertEqual(its.iloc[0]["n"], 9272)


if __name__ == "__main__":
    unittest.main()
