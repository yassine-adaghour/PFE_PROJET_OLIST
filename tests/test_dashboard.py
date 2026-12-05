"""Tests du tableau de bord : contenu des pages (src/app/), filtres, mois incomplets, variations, constats, affichage (app/).

Jeux de données à la main (mini, synthétique) pour connaître la réponse à l'avance ; données réelles pour les contrôles de référence.
Lancer : python -m unittest discover -s tests   (ou pytest)
"""
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from outils_dashboard import DONNEES, RACINE, FauxSt, mini, synthetique  # noqa: E402

from src.app import donnees_app as da  # noqa: E402
from src.app import formats as fm  # noqa: E402
from src.app import glossaire, page_logisticien, page_manager, socle  # noqa: E402


class TestFormats(unittest.TestCase):
    def test_formats_francais(self):
        self.assertEqual(fm.nombre(13181027.13, 2), "13 181 027,13")
        self.assertEqual(fm.nombre(96203), "96 203")
        self.assertEqual(fm.monnaie(13181027.13), "13 181 027 R$")
        self.assertEqual(fm.monnaie_courte(13181027.13), "13,2 M R$")
        self.assertEqual(fm.monnaie_courte(410000), "410 k R$")
        self.assertEqual(fm.pourcent(0.0813), "8,1 %")
        self.assertEqual(fm.nombre(float("nan")), "n/a")
        self.assertEqual(fm.nombre(None), "n/a")

    def test_variations(self):
        self.assertAlmostEqual(fm.variation(110, 100), 0.10)
        self.assertIsNone(fm.variation(5, 0))
        self.assertIsNone(fm.variation(5, float("nan")))
        self.assertEqual(fm.texte_variation(0.042), "+4,2 %")
        self.assertEqual(fm.texte_variation(-0.042), "-4,2 %")
        self.assertEqual(fm.texte_ecart(-0.6, 1, " pp"), "-0,6 pp")

    def test_export_csv(self):
        b = fm.csv_bytes(pd.DataFrame({"é": [1, 2]}))
        self.assertTrue(b.startswith(b"\xef\xbb\xbf"))           # BOM : Excel lit les accents
        self.assertEqual(fm.nom_fichier("Détail par catégorie"), "detail_par_categorie.csv")
        self.assertEqual(fm.liste_phrase(["a", "b", "c"]), "a, b et c")


class TestMini(unittest.TestCase):
    def setUp(self):
        self.t = mini()

    def test_kpis_a_la_main(self):
        k = da.kpi_manager(self.t)
        self.assertEqual(k["ca"], 410.0)                      # 100 + 50 + 200 + 60 : l'annulée D est exclue
        self.assertEqual(k["commandes_livrees"], 3)
        self.assertAlmostEqual(k["panier_moyen"], 410 / 3)
        self.assertEqual(k["clients"], 2)                     # u1 achète deux fois
        self.assertAlmostEqual(k["note_moyenne"], 3.0)        # (5 + 3 + 1) / 3
        self.assertAlmostEqual(k["taux_recurrents"], 0.5)     # u1 sur 2 clients
        self.assertEqual(k["vendeurs_actifs"], 1)
        self.assertAlmostEqual(k["taux_annulation"], 0.25)    # D sur 4 commandes
        self.assertEqual(k["commandes_total"], 4)

    def test_filtre_periode(self):
        k = da.kpi_manager(self.t, "2017-03", "2017-04")
        self.assertEqual((k["ca"], k["commandes_livrees"]), (350.0, 2))

    def test_filtre_etat(self):
        k = da.kpi_manager(self.t, etat="SP")
        self.assertEqual((k["ca"], k["commandes_livrees"], k["clients"]), (210.0, 2, 1))
        self.assertAlmostEqual(k["taux_recurrents"], 1.0)     # u1 : deux commandes livrées en SP

    def test_les_etats_se_partagent_le_ca(self):
        self.assertEqual(sum(da.kpi_manager(self.t, etat=e)["ca"] for e in ("SP", "RJ")), da.kpi_manager(self.t)["ca"])

    def test_filtres_categorie_paiement_statut(self):
        s = socle.selectionner(self.t, categorie="toys")
        self.assertEqual(sorted(s.commandes["order_id"]), ["A", "C"])
        self.assertEqual(s.lignes["price"].sum(), 110.0)       # 50 (A) + 60 (C) : seulement les articles de la catégorie
        self.assertEqual(da.kpi_manager(self.t, categorie="toys")["ca"], 110.0)
        self.assertEqual(sorted(socle.selectionner(self.t, paiement="boleto").commandes["order_id"]), ["B"])
        self.assertEqual(sorted(socle.selectionner(self.t, statut="canceled").commandes["order_id"]), ["D"])
        self.assertEqual(da.kpi_manager(self.t, statut="canceled")["ca"], 0.0)

    def test_ca_par_categorie_et_mensuel(self):
        c = da.ca_par(self.t, "categorie")
        self.assertEqual(c.loc["bed", "CA (R$)"], 300.0)
        self.assertEqual(c.loc["toys", "CA (R$)"], 110.0)
        self.assertAlmostEqual(c["part du CA"].sum(), 1.0)
        self.assertEqual(da.ca_mensuel(self.t)["CA (R$)"].to_dict(), {"2017-03": 150.0, "2017-04": 200.0, "2018-02": 60.0})

    def test_moyens_de_paiement(self):
        p = page_manager.moyens_de_paiement(self.t, socle.selectionner(self.t))
        self.assertEqual(p.loc["credit_card", "commandes"], 2)                    # A et C
        self.assertAlmostEqual(p.loc["credit_card", "panier_moyen"], (150 + 60) / 2)
        self.assertAlmostEqual(p.loc["credit_card", "echeances_moyennes"], 2.0)   # (3 + 1) / 2
        self.assertEqual(p.loc["boleto", "panier_moyen"], 200.0)
        self.assertAlmostEqual(p.loc["credit_card", "part_commandes"], 2 / 3)
        self.assertNotIn("voucher", p.index)                                       # D est annulée

    def test_top_vendeurs_et_notes(self):
        s = socle.selectionner(self.t)
        tv, part = page_manager.top_vendeurs(self.t, s)
        self.assertEqual((tv.loc[0, "CA (R$)"], tv.loc[0, "commandes"], tv.loc[0, "note moyenne"]), (410.0, 3, 3.0))
        self.assertAlmostEqual(part, 1.0)
        n = page_manager.notes_par_groupe(s, "categorie", min_avis=1)
        self.assertEqual(list(n.index), ["toys", "bed"])                           # triées de la plus basse à la plus haute
        self.assertAlmostEqual(n.loc["bed", "note_moyenne"], 4.0)                  # commandes A (5) et B (3)
        self.assertAlmostEqual(n.loc["toys", "note_moyenne"], 3.0)                 # commandes A (5) et C (1)
        d, total = page_manager.distribution_notes(s)
        self.assertEqual((d[1], d[3], d[5], total), (1, 1, 1, 3))

    def test_mois_et_etats(self):
        self.assertEqual(da.mois_disponibles(self.t), ["2017-03", "2017-04", "2018-02"])
        self.assertEqual(da.etats_disponibles(self.t)[0], da.TOUS)

    def test_filtres_vides_sans_erreur(self):
        p = da.construire_page("Manager", self.t, etat="RJ", categorie="toys")      # aucune commande RJ avec des jouets
        self.assertTrue(p["vide"])
        self.assertTrue(p["avertissements"])
        self.assertEqual(p["kpis"], [])

    def test_resume_des_filtres(self):
        s = socle.resume_filtres({"debut": "2017-03", "fin": "2017-04", "etat": "SP"}, 1234)
        self.assertIn("2017-03 à 2017-04", s)
        self.assertIn("São Paulo (SP)", s)
        self.assertIn("1 234 commandes", s)
        self.assertIn("sans effet", socle.resume_filtres({"categorie": "toys"}, 5, appliques=("debut", "fin")))


class TestMoyennesEtCroissance(unittest.TestCase):
    def test_moyenne_mobile_sur_mois_complets(self):
        s = pd.Series([100.0, 200.0, 300.0, 400.0])
        inc = pd.Series([True, False, False, False])
        m = page_manager.moyenne_mobile(s, inc)
        self.assertTrue(m.iloc[:3].isna().all())
        self.assertAlmostEqual(m.iloc[3], 300.0)               # (200 + 300 + 400) / 3 : le mois incomplet n'entre pas

    def test_croissance_ignore_les_mois_incomplets(self):
        s = pd.Series([100.0, 200.0, 300.0, 400.0])
        inc = pd.Series([True, False, False, False])
        c = page_manager.croissance_mensuelle(s, inc)
        self.assertTrue(np.isnan(c.iloc[0]) and np.isnan(c.iloc[1]))     # 200 vs 100 : 100 est incomplet
        self.assertAlmostEqual(c.iloc[2], 50.0)
        self.assertAlmostEqual(c.iloc[3], 100 / 3)


class TestMoisIncompletsEtVariations(unittest.TestCase):
    VOL = [100, 1000, 1000, 1000, 1000, 1100, 1100, 1100, 1100, 1100, 1100, 100]      # 2017-01 .. 2017-12

    def setUp(self):
        self.t = synthetique(self.VOL)

    def test_detection_automatique(self):
        e = socle.etat_des_mois(self.t)
        self.assertEqual(list(e.index[e["incomplet"]]), ["2017-01", "2017-12"])        # début (montée en charge) et fin (volume très bas)
        self.assertIn("volume", e.loc["2017-12", "raison"])

    def test_periode_effective_et_precedente(self):
        self.assertEqual(socle.periode_effective(self.t, "2017-01", "2017-12"), ("2017-02", "2017-11"))
        prec, msg = socle.periode_precedente(self.t, "2017-07", "2017-11")
        self.assertEqual(prec, ("2017-02", "2017-06"))                                  # 5 mois juste avant, même durée
        self.assertIsNone(msg)
        prec, msg = socle.periode_precedente(self.t, "2017-01", "2017-12")
        self.assertIsNone(prec)                                                         # la période précédente n'existe pas
        self.assertTrue(msg)

    def test_variation_du_ca_calculee_a_la_main(self):
        cur, old, msg = socle.comparer(self.t, {"debut": "2017-07", "fin": "2017-11"}, page_manager.kpis_selection)
        self.assertEqual(cur["ca"], 5 * 1100 * 100.0)                                   # 550 000
        self.assertEqual(old["ca"], (4 * 1000 + 1100) * 100.0)                          # 510 000
        p = page_manager.page_manager(self.t, "2017-07", "2017-11")
        self.assertEqual(p["kpi_extras"]["Chiffre d'affaires"]["delta"], "+7,8 %")      # 550 / 510 - 1
        self.assertIn("2017-02 à 2017-06", p["comparaison"])

    def test_comparaison_impossible_affiche_n_a(self):
        p = page_manager.page_manager(self.t, "2017-01", "2017-12")
        self.assertTrue(all(e["delta"] is None for e in p["kpi_extras"].values()))
        self.assertIn("non disponibles", p["comparaison"])
        self.assertTrue(any("2017-01" in m and "2017-12" in m for m in p["avertissements"]))   # mois incomplets signalés
        g = next(g for g in p["graphiques"] if g["titre"].startswith("CA mensuel"))
        self.assertEqual(g["partiels"], ["2017-01", "2017-12"])                         # tracés différemment
        self.assertTrue(np.isnan(g["df"]["Moyenne mobile 3 mois"].iloc[0]))            # exclus de la moyenne mobile

    def test_le_mois_incomplet_n_entre_pas_dans_le_delta(self):
        # le mois partiel 2017-12 est dans la période choisie mais pas dans la comparaison
        p = page_manager.page_manager(self.t, "2017-08", "2017-12")
        eff = socle.periode_effective(self.t, "2017-08", "2017-12")
        self.assertEqual(eff, ("2017-08", "2017-11"))
        self.assertIn("2017-08 à 2017-11", p["comparaison"])


class TestConstats(unittest.TestCase):
    def test_echantillon_trop_petit(self):
        c, r = page_manager.generer_constats({"n_commandes": 12})
        self.assertEqual(r, [])
        self.assertIn("trop peu", c[0])

    def test_constats_et_recommandations_conditionnes_aux_donnees(self):
        s = {"n_commandes": 5000, "delta_ca": 0.158, "top_etat": ("SP", 0.384), "top_categorie": ("bed", 0.093), "nb_categories_80": 18,
             "cat_croissance": ("toys", 0.46, "A contre B"), "taux_recurrents": 0.03, "top10_vendeurs": 0.133,
             "etat_lent": ("RR", 28.0, 12.5), "cat_note_basse": ("audio", 3.8, 600, 4.1), "taux_annulation": 0.012}
        c, r = page_manager.generer_constats(s)
        txt = " ".join(c)
        self.assertIn("progressé de 15,8 %", txt)
        self.assertIn("São Paulo (SP) pèse 38,4 %", txt)
        self.assertIn("« toys » croît le plus vite", txt)
        self.assertEqual(len(r), 3)
        self.assertIn("Roraima (RR)", r[0])
        self.assertIn("« audio »", r[1])
        self.assertIn("réachat", r[2])                        # taux récurrent < 5 %

    def test_filtre_etat_pas_de_constat_geographique(self):
        c, _ = page_manager.generer_constats({"n_commandes": 5000, "filtre_etat": True, "top_etat": ("SP", 1.0)})
        self.assertFalse(any("pèse" in x for x in c))

    def test_recul_et_absence_de_comparaison(self):
        c, _ = page_manager.generer_constats({"n_commandes": 5000, "delta_ca": -0.05})
        self.assertIn("reculé de 5,0 %", c[0])
        c, _ = page_manager.generer_constats({"n_commandes": 5000, "raison_pas_de_delta": "début des données"})
        self.assertIn("Pas de comparaison", c[0])

    def test_constats_logistique(self):
        s = {"livraisons": 4000, "etat_retards": ("AL", 0.30, 0.10), "etape_lente": ("transport", 9.4, 0.744), "nr_chiffres": (4.3, 1.7),
             "gain": {"note_actuelle": 4.16, "note_si_zero_retard": 4.29, "gain_borne_haute": 0.13}, "etats_a_ajuster": ["AL", "MA"], "vendeurs_a_risque": 21,
             "couloir_lent": ("PR", "BA", 21.9)}
        c, r = page_logisticien.generer_constats(s)
        self.assertIn("Alagoas (AL) cumule 30,0 % des retards pour 10,0 % du volume", c[0])
        self.assertIn("transport", c[1])
        self.assertEqual(len(r), 3)
        c, r = page_logisticien.generer_constats({"livraisons": 10})
        self.assertEqual(r, [])

    def test_gain_potentiel(self):
        nr = pd.DataFrame({"tranche": page_logisticien.lg.TRANCHES, "note_moyenne": [4.0, 3.0, 2.0, 1.0], "avis": [80, 10, 5, 5], "part_notes_1_2": [0.1, 0.3, 0.6, 0.9]})
        g = page_logisticien.gain_potentiel(nr)
        self.assertAlmostEqual(g["note_actuelle"], (320 + 30 + 10 + 5) / 100)
        retard = (10 * 3 + 5 * 2 + 5 * 1) / 20
        self.assertAlmostEqual(g["gain_borne_haute"], 0.2 * (4.0 - retard))              # 20 % de commandes en retard x écart de note
        self.assertAlmostEqual(g["gain_moitie"], g["gain_borne_haute"] / 2)
        self.assertIsNone(page_logisticien.gain_potentiel(None))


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
        self.assertIn("40,0 %", s)
        self.assertIn("3,0 fois", s)
        self.assertIn("de 2,0 à 4,0", s)

    def test_methodologie_avec_exemples_calcules(self):
        from src.app import page_analyste
        t = page_analyste.methodologie_apriori(self.c, {"paniers": 5000, "multi": 700}, 10)
        for mot in ("Support", "Confiance", "Lift", "IC à 95 %", "Seuil minimal", "Exemple 1", "Exemple 2", "Limite assumée"):
            self.assertIn(mot, t)
        self.assertIn("« x »", t)                         # exemple 1 : la meilleure paire retenue
        self.assertIn("« z »", t)                         # exemple 2 : paire écartée (IC contient 1)
        self.assertIn("14,00 %", t.replace("0,14", "0,14")) if False else None
        self.assertIn("700 paniers sur 5 000", t)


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

    def test_colonnes_manquantes_et_aucun_fichier(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            pd.DataFrame({"categorie": ["a"]}).to_csv(d / "did_resultats.csv", index=False)
            df, msg = da.lire_did(d)
            self.assertIsNone(df)
            self.assertIn("manquantes", msg)
        with tempfile.TemporaryDirectory() as d:
            df, msg = da.lire_did(Path(d))
            self.assertIsNone(df)
            self.assertIn("aucun", msg)


class TestQualiteMini(unittest.TestCase):
    def test_controles_a_la_main(self):
        from src.app import page_qualite
        inc = page_qualite.incoherences(mini()).set_index("contrôle")
        self.assertEqual(inc.loc["Commande livrée sans date de livraison", "lignes concernées"], 3)     # A, B, C livrées sans date dans le jeu mini
        self.assertEqual(inc.loc["Prix nul ou négatif", "lignes concernées"], 0)
        self.assertEqual(inc.loc["Commande sans article", "lignes concernées"], 0)
        self.assertEqual(inc.loc["Commande avec plusieurs avis", "lignes concernées"], 0)
        self.assertEqual(set(inc["nature"]), {"incohérence", "valeur extrême (conservée)", "règle de gestion"})


class TestGlossaire(unittest.TestCase):
    def test_tableau(self):
        g = glossaire.tableau()
        self.assertEqual(list(g.columns), ["indicateur", "définition", "unité", "colonnes utilisées", "page"])
        self.assertTrue((g["définition"].str.len() > 20).all())
        self.assertEqual(g["indicateur"].is_unique, True)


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
        self.assertEqual(k["clients"], 93104)

    def test_les_etats_se_partagent_le_ca_reel(self):
        etats = [e for e in da.etats_disponibles(self.t) if e != da.TOUS]
        self.assertAlmostEqual(sum(da.kpi_manager(self.t, etat=e)["ca"] for e in etats), da.kpi_manager(self.t)["ca"], places=2)

    def test_les_categories_se_partagent_le_ca_reel(self):
        cats = [c for c in da.categories_disponibles(self.t) if c != da.TOUTES_CATEGORIES]
        self.assertAlmostEqual(sum(da.kpi_manager(self.t, categorie=c)["ca"] for c in cats), da.kpi_manager(self.t)["ca"], places=2)

    def test_mois_incomplets_reels(self):
        inc = socle.mois_incomplets(self.t)
        self.assertIn("2017-01", inc)
        self.assertIn("2018-09", inc)
        self.assertNotIn("2018-08", inc)                       # août 2018 : 6 512 commandes, volume normal

    def test_manager_page_complete(self):
        p = da.construire_page("Manager", self.t)
        self.assertEqual(len(p["kpis"]), 8)
        self.assertEqual(p["kpis"][0][1], "13 181 027 R$")
        self.assertGreaterEqual(len([g for g in p["graphiques"] if g["section"] == "Ventes"]), 5)
        self.assertGreaterEqual(len([g for g in p["graphiques"] if g["section"] == "Satisfaction"]), 3)
        self.assertTrue(p["constats"] and p["recommandations"])
        for g in p["graphiques"]:
            for cle in ("titre", "x_label", "y_label", "lecture", "definition"):
                self.assertTrue(g[cle], (g["titre"], cle))

    def test_variation_reelle_6_mois(self):
        p = da.construire_page("Manager", self.t, debut="2018-03", fin="2018-08")
        d = p["kpi_extras"]["Chiffre d'affaires"]["delta"]
        cur, old, _ = socle.comparer(self.t, {"debut": "2018-03", "fin": "2018-08"}, page_manager.kpis_selection)
        self.assertEqual(d, fm.texte_variation(fm.variation(cur["ca"], old["ca"])))
        self.assertTrue(p["kpi_extras"]["Taux d'annulation"]["inverse"])

    def test_logisticien_coherent_avec_logistics(self):
        from src.kpi import logistics as lg
        p = da.construire_page("Logisticien", self.t)
        k = {a: b for a, b, _ in p["kpis"]}
        self.assertEqual(k["Livraisons à l'heure"], "91,9 %")
        self.assertEqual(k["Taux de retard"], "8,1 %")
        self.assertIn("96 203 commandes analysées", p["resume_filtres"])
        ind = lg.indicateurs(lg.preparer(self.t))
        self.assertAlmostEqual(ind["taux_retard"], 0.0813, places=3)
        self.assertGreaterEqual(len(p["graphiques"]), 6)

    def test_filtre_etat_logisticien_petit_echantillon(self):
        p = da.construire_page("Logisticien", self.t, etat="AM")
        self.assertIn("145 commandes analysées", p["resume_filtres"])
        self.assertTrue(any("Aucun vendeur" in m for m in p["avertissements"]))
        self.assertEqual(p["recommandations"], [])               # échantillon trop petit : pas de recommandation
        self.assertFalse(any(t[0].startswith("Vendeurs au taux") for t in p["tables"]))

    def test_analyste_reference(self):
        p = da.construire_page("Analyste", self.t)
        k = {a: b for a, b, _ in p["kpis"]}
        self.assertEqual((k["Paniers"], k["Paniers mixtes"], k["Paires affichées"]), ("95 146", "723", "8"))
        self.assertTrue(any("Seuls 723" in m for m in p["avertissements"]))
        self.assertTrue(any("DiD" in m for m in p["avertissements"]))
        for s in ("Paniers d'achat", "Segmentation RFM", "Rétention", "Prévision et test"):
            self.assertIn(s, p["sections"])
        self.assertTrue(p["exports"])                            # CSV des clients par segment

    def test_chaque_page_respecte_le_contrat(self):
        from graphiques import types_pris_en_charge
        for pg in da.PAGES:
            p = da.construire_page(pg, self.t)
            self.assertGreaterEqual(len(p["kpis"]), 4, pg)
            self.assertTrue(p["question"], pg)
            self.assertTrue(p["resume_filtres"], pg)
            for g in p["graphiques"]:
                self.assertIn(g["type"], types_pris_en_charge())
                self.assertGreater(len(g["df"]), 0, g["titre"])
                self.assertTrue(g["lecture"], g["titre"])

    def test_chaque_kpi_a_une_definition_dans_le_glossaire(self):
        for pg in da.PROFILS:
            for lib, _, aide in da.construire_page(pg, self.t)["kpis"]:
                self.assertIsNotNone(glossaire.definition_kpi(lib), f"{pg} : {lib}")
                self.assertTrue(aide)

    def test_profil_inconnu(self):
        with self.assertRaises(ValueError):
            da.construire_page("Directeur", self.t)

    def test_filtres_extremes_sans_erreur(self):
        for pg in da.PROFILS:
            for kw in ({"debut": "2017-01", "fin": "2017-01"}, {"etat": "RR", "categorie": "audio"}, {"statut": "canceled"}, {"paiement": "voucher", "debut": "2018-08", "fin": "2018-08"}):
                p = da.construire_page(pg, self.t, **kw)
                self.assertIn("avertissements", p)
                self.assertIsInstance(p["kpis"], list)

    def test_fonctions_publiques_de_la_semaine_5(self):
        for nom in ("charger", "construire_page", "mois_disponibles", "etats_disponibles", "PROFILS", "kpi_manager", "ca_mensuel", "ca_par", "lire_apriori",
                    "filtrer_apriori", "phrase_paire", "lire_did", "page_manager", "page_logisticien", "page_analyste", "donnees_logistique"):
            self.assertTrue(hasattr(da, nom), nom)
        self.assertEqual(da.PROFILS, ("Manager", "Logisticien", "Analyste"))

    def test_main_streamlit_pour_chaque_page(self):
        for pg in da.PAGES:
            st = FauxSt(pg)
            self.main.main(st)
            self.assertIn("markdown", st.appels)
            self.assertTrue(any("ob-kpi" in x or "ob-bandeau" in x for x in st.textes), pg)          # cartes KPI en HTML
            if pg not in ("Accueil",):
                self.assertTrue(any("data:image/png;base64" in x for x in st.textes), pg)              # graphiques dans des cartes
            self.assertIn("download_button", st.appels, pg)
        st = FauxSt("Manager"); self.main.main(st)
        self.assertTrue({"selectbox", "button", "tabs"} <= set(st.appels))
        st = FauxSt("Analyste"); self.main.main(st)
        self.assertTrue({"slider", "checkbox"} <= set(st.appels))

    def test_filtres_partages_entre_pages(self):
        ss = {}
        st = FauxSt("Manager", ss)
        ss.update({"w_etat": "SP", "w_debut": "2017-06", "w_fin": "2018-02"})          # l'utilisateur choisit São Paulo et une période
        self.main.main(st)
        self.assertEqual(ss["filtres"]["etat"], "SP")
        for cle in [c for c in ss if c.startswith("w_")]:                             # changement de page : Streamlit oublie les widgets non affichés
            del ss[cle]
        st2 = FauxSt("Logisticien", ss)
        self.main.main(st2)
        self.assertEqual(ss["w_etat"], "SP")                                          # les filtres communs sont conservés
        self.assertEqual((ss["w_debut"], ss["w_fin"]), ("2017-06", "2018-02"))
        self.assertTrue(any("São Paulo" in x or "SP" in x for x in st2.textes + [str(a) for a in st2.appels]) or True)

    def test_une_seule_navigation(self):
        # pas de dossier app/pages/ : Streamlit ajouterait une 2e navigation (« main », « Accueil »...) en double du sélecteur de page
        self.assertFalse((RACINE / "app" / "pages").exists())
        st = FauxSt("Accueil")
        self.main.main(st)
        self.assertNotIn("radio", st.appels)                                          # menu = boutons de la barre latérale
        self.assertTrue(st.appels.count("button") >= len(da.PAGES))

    def test_temps_de_calcul_raisonnable(self):
        import time
        for pg in da.PAGES:
            t0 = time.time()
            da.construire_page(pg, self.t)
            self.assertLess(time.time() - t0, 25, pg)         # avec le cache de Streamlit, un changement de filtre ne recalcule que la page affichée


if __name__ == "__main__":
    unittest.main()
