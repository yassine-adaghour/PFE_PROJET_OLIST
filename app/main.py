"""Tableau de bord Streamlit du projet Olist (semaine 5, Personne 2) : profils Manager, Logisticien et Analyste.

Lancer, depuis la racine du projet :
    streamlit run app/main.py

La logique (calculs, contenu des pages) est dans src/app/donnees_app.py (testée sans serveur) ; ce fichier ne fait qu'afficher.
Données : data/processed/ (données nettoyées). Résultats lus : reports/results/ (apriori_*.csv, did_resultats.csv).
"""
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))

from src.app import donnees_app as da  # noqa: E402


def afficher_graphique(st, g):
    """Dessine un graphique du contenu de page avec les graphiques natifs de Streamlit."""
    st.subheader(g["titre"])
    if g["type"] == "ligne":
        st.line_chart(g["df"])
    elif g["type"] == "barres_h":
        try:
            st.bar_chart(g["df"], horizontal=True)
        except TypeError:           # anciennes versions de Streamlit : pas d'option horizontal
            st.bar_chart(g["df"])
    else:
        st.bar_chart(g["df"])
    st.caption(g["lecture"])


def afficher_page(st, profil, page):
    st.title(f"Profil {profil}")
    for col, (libelle, valeur, aide) in zip(st.columns(len(page["kpis"])), page["kpis"]):
        col.metric(libelle, valeur, help=aide)
    for message in page["avertissements"]:
        st.warning(message)
    for g in page["graphiques"]:
        afficher_graphique(st, g)
    for titre, tableau in page["tables"]:
        st.subheader(titre)
        st.dataframe(tableau, use_container_width=True)


def filtres(st, profil, t):
    """Barre latérale : période et État (Manager, Logisticien) ; seuil de paniers (Analyste). Retourne les arguments de construire_page."""
    if profil == "Analyste":
        n_min = st.sidebar.slider("Paniers minimum par paire", 10, 50, 10)
        seul = st.sidebar.checkbox("Seulement les paires dont l'IC 95 % du lift est au-dessus de 1", True)
        return {"n_min": n_min, "seulement_ic": bool(seul)}
    mois = da.mois_disponibles(t)
    debut, fin = st.sidebar.select_slider("Période (mois d'achat)", options=mois, value=(mois[0], mois[-1]))
    etat = st.sidebar.selectbox("État du client", da.etats_disponibles(t))
    return {"debut": debut, "fin": fin, "etat": etat}


def main(st=None, profil=None):
    if st is None:
        import streamlit as st  # noqa: F811
    st.set_page_config(page_title="Olist : tableau de bord", layout="wide")
    if profil is None:
        profil = st.sidebar.radio("Profil", da.PROFILS)
    t = da.charger()
    page = da.construire_page(profil, t, **filtres(st, profil, t))
    afficher_page(st, profil, page)


if __name__ == "__main__":
    main()
