"""Tableau de bord Streamlit du projet Olist (Personne 2) : Accueil, profils Manager, Logisticien, Analyste, et page Qualité des données.

Lancer, depuis la racine du projet :
    streamlit run app/main.py

La logique (calculs, contenu des pages) est dans src/app/ (testée sans serveur) ; l'affichage est dans app/composants.py et app/graphiques.py ;
ce fichier assemble le tout. Données : data/processed/ (données nettoyées). Résultats lus : reports/results/ (apriori_*.csv, did_resultats.csv).
"""
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import composants  # noqa: E402

from src.app import donnees_app as da  # noqa: E402


def _calculer(nom, filtres):
    """Contenu d'une page ET ses éléments d'affichage (HTML, graphiques) pour des filtres donnés (``filtres`` : tuple trié de couples, hachable pour le cache)."""
    page = da.construire_page(nom, da.charger(), **dict(filtres))
    return page, composants.elements_page(nom, page)


def page_en_cache(st, nom, filtres):
    """Calcule la page avec le cache de Streamlit (``st.cache_data``) quand il existe : un changement de filtre ne recalcule que ce qui a changé,
    et un simple changement d'onglet ne refait ni les calculs ni les graphiques. Retourne (page, éléments)."""
    f = _calculer
    deco = getattr(st, "cache_data", None)
    if callable(deco):
        try:
            candidat = deco(show_spinner="Calcul de la page…")(_calculer)
            f = candidat if callable(candidat) else _calculer
        except TypeError:
            f = _calculer
    return f(nom, tuple(sorted(filtres.items())))


def main(st=None, profil=None):
    """Une seule navigation : le menu de la barre latérale (boutons, pas de dossier pages/ qui créerait une 2e liste en double).
    ``profil`` : page imposée (tests et captures)."""
    if st is None:
        import streamlit as st  # noqa: F811
    st.set_page_config(page_title="Olist BI : tableau de bord", page_icon=":bar_chart:", layout="wide", initial_sidebar_state="expanded")
    composants.injecter_css(st)
    nav = composants.navigation(st)
    if profil is None:
        profil = nav
    else:
        st.session_state["page"] = profil
    t = da.charger()
    filtres = composants.barre_filtres(st, profil, t)
    page, elements = page_en_cache(st, profil, filtres)
    composants.afficher_page(st, profil, page, elements)


if __name__ == "__main__":
    main()
