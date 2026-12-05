"""Tests du design : thème CSS, briques HTML (échappement, badges de variation, mini-courbes, tableaux), éléments de page, graphiques et export ZIP."""
import io
import sys
import unittest
import zipfile
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from outils_dashboard import RACINE, FauxSt, mini, synthetique  # noqa: E402

sys.path.insert(0, str(RACINE / "app"))
import composants  # noqa: E402
import graphiques  # noqa: E402

from src.app import composants_html as ch  # noqa: E402
from src.app import donnees_app as da  # noqa: E402
from src.app import theme  # noqa: E402


class TestTheme(unittest.TestCase):
    def test_css_contient_les_composants_et_la_palette(self):
        css = theme.css()
        for cl in ("ob-kpi", "ob-hero", "ob-bandeau", "ob-alertes", "ob-prog", "ob-tableau", "ob-delta", "ob-sombre", "ob-header", "stSidebarNav"):
            self.assertIn(cl, css)
        self.assertIn(theme.PALETTE["primaire"], css)
        self.assertEqual(css.count("<style>"), 1)

    def test_navigation_native_masquee(self):
        self.assertIn('[data-testid="stSidebarNav"]', theme.css())


class TestBriquesHtml(unittest.TestCase):
    def test_echappement(self):
        h = ch.carte_kpi("<script>x</script>", "1 <b>", "a\"b")
        self.assertNotIn("<script>", h)
        self.assertIn("&lt;script&gt;", h)

    def test_une_seule_ligne_sans_ligne_vide(self):
        for h in (ch.carte_kpi("CA", "13 M", "aide", "+4,2 %", False, "euro", "bleu", [1, 2, 3, 4]), ch.carte_hero("CA", "1", "", "-3 %"), ch.bandeau_kpi([("a", "1", "", None)] * 4),
                  ch.carte_alerte("T", [("alerte", "x"), ("succes", "y")]), ch.barre_progression("a", 0.4, droite="40 %"), ch.tableau_style(pd.DataFrame({"a": [1, 2]}))):
            self.assertNotIn("\n", h)

    def test_sens_du_delta(self):
        self.assertEqual(ch.sens_delta("+4,2 %"), "bon")
        self.assertEqual(ch.sens_delta("-4,2 %"), "mauvais")
        self.assertEqual(ch.sens_delta("-0,7 pp", inverse=True), "bon")          # taux d'annulation en baisse = bien
        self.assertEqual(ch.sens_delta("+0,7 pp", inverse=True), "mauvais")
        self.assertEqual(ch.sens_delta(None), "neutre")
        self.assertEqual(ch.sens_delta("0,0 %"), "neutre")

    def test_badge_delta_classes_et_na(self):
        self.assertIn("ob-delta bon", ch.badge_delta("+12,5 %"))
        self.assertIn("▲", ch.badge_delta("+12,5 %"))
        self.assertIn("ob-delta mauvais", ch.badge_delta("-3,8 %"))
        self.assertIn("▼", ch.badge_delta("-3,8 %"))
        self.assertIn("n/a", ch.badge_delta(None))

    def test_sparkline(self):
        self.assertIsNone(ch.sparkline_uri([1, 2]))
        self.assertIsNone(ch.sparkline_uri([None, None, 3]))
        self.assertTrue(ch.sparkline_uri([1, 3, 2, 5]).startswith("data:image/svg+xml;base64,"))
        self.assertTrue(ch.sparkline_uri([2, 2, 2]).startswith("data:"))             # série constante : pas de division par zéro

    def test_barre_progression_bornee(self):
        self.assertIn("width:100.0%", ch.barre_progression("a", 3))
        self.assertIn("width:0.0%", ch.barre_progression("a", -1))
        self.assertIn("width:0.0%", ch.barre_progression("a", float("nan")))

    def test_tableau_style_badges_et_troncature(self):
        df = pd.DataFrame({"Segment": ["Champions", "Perdus", "Autre"], "Clients": [1200, 30, 5]})
        h = ch.tableau_style(df)
        self.assertIn("ob-badge vert", h)
        self.assertIn("ob-badge rouge", h)
        self.assertIn("ob-badge gris", h)
        self.assertIn("1 200", h)
        self.assertIn("lignes affichées", ch.tableau_style(pd.DataFrame({"a": range(500)}), max_lignes=10))
        self.assertEqual(ch.tableau_style(pd.DataFrame()), "")

    def test_md_html(self):
        h = ch.md_html("Texte **gras**\n\n- un\n- deux\n\n1. a\n2. b <i>")
        self.assertIn("<b>gras</b>", h)
        self.assertIn("<ul><li>un</li><li>deux</li></ul>", h)
        self.assertIn("<ol>", h)
        self.assertIn("&lt;i&gt;", h)

    def test_toutes_les_icones_existent(self):
        for nom in ch.noms_icones():
            self.assertTrue(ch.icone_uri(nom).startswith("data:image/svg+xml"))
        for lib in ("Chiffre d'affaires", "Panier moyen", "Taux de retard", "Note moyenne", "Vendeurs actifs", "Clients récurrents", "Délai moyen de livraison"):
            self.assertIn(composants.icone_kpi(lib), ch.noms_icones())


class TestGraphiques(unittest.TestCase):
    def _g(self, type_, df, **kw):
        return dict({"titre": "t", "type": type_, "df": df, "lecture": "l", "x_label": "x", "y_label": "y"}, **kw)

    def test_tous_les_types_sans_erreur_et_donnees_minimales(self):
        idx = ["2017-01", "2017-02", "2017-03", "2017-04"]
        cas = [self._g("ligne", pd.DataFrame({"a": [1.0, 3, 2, 5]}, index=idx), partiels=["2017-04"]),
               self._g("ligne", pd.DataFrame({"a": [1.0]}, index=idx[:1])),                                   # un seul point
               self._g("barres", pd.DataFrame({"a": [1.0, -3, 2, 5]}, index=idx), signe=True),
               self._g("barres", pd.DataFrame({"a": [1.0, 3, 2, 5]}, index=idx), partiels=["2017-04"]),
               self._g("barres_h", pd.DataFrame({"a": [4.0, 2, 1]}, index=list("xyz")), parts=[0.5, 0.3, 0.2], reference=("Moy", 2.0)),
               self._g("double_axe", pd.DataFrame({"a": [1.0, 3, 2, 5], "b": [10.0, 12, 9, 15]}, index=idx)),
               self._g("pareto", pd.DataFrame({"a": [5.0, 3, 1], "p": [55.0, 88, 100]}, index=list("xyz"))),
               self._g("donut", pd.DataFrame({"a": [5.0, 3, 1]}, index=list("xyz"))),
               self._g("carte_bresil", pd.DataFrame({"a": [5.0, 3, 1]}, index=["SP", "RJ", "XX"])),               # code inconnu ignoré
               self._g("heatmap", pd.DataFrame([[1.0, float("nan")], [2.0, 3.0]], index=["a", "b"], columns=["c", "d"]))]
        for g in cas:
            fig = graphiques.figure(g)
            self.assertTrue(len(fig.axes) >= 1, g["type"])
            graphiques.plt.close(fig)
        self.assertTrue(graphiques.png_base64(cas[2])[:8].startswith("iVBOR"))             # PNG encodé
        g = dict(cas[0], sombre=True)
        graphiques.plt.close(graphiques.figure(g))

    def test_type_inconnu(self):
        with self.assertRaises(ValueError):
            graphiques.figure(self._g("camembert", pd.DataFrame({"a": [1]})))

    def test_regions_couvrent_les_27_etats(self):
        r = graphiques.regions()
        self.assertEqual(len(r), 27)
        self.assertEqual(set(r.values()), {"Nord", "Nord-Est", "Centre-Ouest", "Sud-Est", "Sud"})


class TestElementsPage(unittest.TestCase):
    def test_page_vide_ne_plante_pas(self):
        t = synthetique([40, 40, 40])
        page = da.construire_page("Manager", t, debut="2017-01", fin="2017-03", etat="RJ")        # aucun client de RJ
        res = composants.elements_page("Manager", page)
        self.assertTrue(res["vide"])
        st = FauxSt("Manager")
        composants.afficher_page(st, "Manager", page, res)
        self.assertTrue(st.warnings)

    def test_page_complete_contient_kpis_alertes_et_onglets(self):
        t = synthetique([60, 70, 80, 90, 100, 110, 120, 130])
        page = da.construire_page("Manager", t, debut="2017-01", fin="2017-08")
        res = composants.elements_page("Manager", page)
        self.assertIn("ob-hero", res["kpis"])
        self.assertIn("ob-alertes", res["alertes"])
        self.assertTrue(res["sections"])
        st = FauxSt("Manager")
        composants.afficher_page(st, "Manager", page, res)
        self.assertIn("tabs", st.appels)

    def test_export_zip(self):
        page = {"tables": [("Mon tableau", pd.DataFrame({"a": [1, 2]}))], "exports": [("Export", pd.DataFrame({"b": [3]}), "b.csv", "S")]}
        z = zipfile.ZipFile(io.BytesIO(composants.zip_exports(page)))
        self.assertEqual(len(z.namelist()), 2)
        self.assertIn("b.csv", z.namelist())
        self.assertIsNone(composants.zip_exports({"tables": [], "exports": []}))

    def test_reinitialiser_et_raccourcis(self):
        ss = {"filtres": {"etat": "SP"}, "w_etat": "SP"}
        composants.reinitialiser(ss)
        self.assertEqual(ss["w_etat"], da.TOUS)
        self.assertEqual(ss["filtres"]["etat"], da.TOUS)
        mois = ["2017-01", "2017-02", "2017-03", "2017-04"]
        self.assertEqual(composants.periode_raccourci(mois, "3 derniers mois"), ("2017-02", "2017-04"))
        self.assertEqual(composants.periode_raccourci(mois, "12 derniers mois"), ("2017-01", "2017-04"))
        self.assertIsNone(composants.periode_raccourci(mois, "Personnalisée"))

    def test_navigation_boutons(self):
        st = FauxSt("Logisticien")
        self.assertEqual(composants.navigation(st), "Logisticien")
        st.session_state["page"] = "inconnue"
        self.assertEqual(composants.navigation(st), "Accueil")


if __name__ == "__main__":
    unittest.main()
