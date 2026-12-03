"""Olist - Professional Business Intelligence Dashboard."""
import sys
import html
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))

from src.app import donnees_app as da


CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');

:root {
    --bg: #EEF1FB;
    --card: #FFFFFF;
    --ink: #1B2559;
    --muted: #7A84A8;
    --line: #E3E7F5;
    --brand: #4B5CF0;
    --brand-dark: #3A48D6;
    --brand-soft: #E8EAFE;
    --radius: 20px;
    --shadow: 0 8px 24px rgba(75, 92, 240, 0.08);
}

html, body, .stApp, [class*="css"] {
    font-family: 'Plus Jakarta Sans', 'Segoe UI', sans-serif;
}

.stApp {
    background: var(--bg);
    color: var(--ink);
}

/* Barre du haut Streamlit */
[data-testid="stHeader"] {
    background: transparent;
}

/* Conteneur principal */
.block-container {
    padding-top: 2.2rem;
    padding-bottom: 3rem;
    max-width: 1500px;
}

/* ---------- Sidebar ---------- */
[data-testid="stSidebar"] {
    background: var(--card);
    border-right: none;
    border-radius: 0 28px 28px 0;
    box-shadow: 6px 0 30px rgba(75, 92, 240, 0.07);
}

[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p,
[data-testid="stSidebar"] label,
[data-testid="stSidebar"] h3 {
    color: var(--ink);
}

[data-testid="stSidebar"] h3 {
    font-size: 13px;
    font-weight: 700;
    color: var(--muted);
    margin-top: 6px;
}

[data-testid="stSidebar"] hr {
    border-color: var(--line);
}

/* Logo */
.sidebar-brand {
    display: flex;
    align-items: center;
    gap: 10px;
    font-size: 24px;
    font-weight: 800;
    color: var(--brand);
    padding: 10px 0 2px 0;
    letter-spacing: -0.5px;
}

.sidebar-logo {
    width: 34px;
    height: 34px;
    border-radius: 11px;
    background: linear-gradient(135deg, #6A78FF, #3A48D6);
    color: #fff;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    font-size: 17px;
    box-shadow: 0 6px 14px rgba(75, 92, 240, 0.35);
}

.sidebar-caption {
    color: var(--muted);
    font-size: 12px;
    margin-bottom: 18px;
}

/* Navigation des pages */
[data-testid="stSidebarNav"] a,
[data-testid="stSidebarNavLink"] {
    border-radius: 14px;
    padding: 9px 14px;
    margin-bottom: 4px;
    color: var(--muted) !important;
    font-weight: 600;
    transition: background 0.15s ease;
}

[data-testid="stSidebarNav"] a:hover,
[data-testid="stSidebarNavLink"]:hover {
    background: var(--brand-soft);
}

[data-testid="stSidebarNav"] a[aria-current="page"],
[data-testid="stSidebarNavLink"][aria-current="page"] {
    background: var(--brand) !important;
    box-shadow: 0 8px 18px rgba(75, 92, 240, 0.30);
}

[data-testid="stSidebarNav"] a[aria-current="page"] *,
[data-testid="stSidebarNavLink"][aria-current="page"] * {
    color: #FFFFFF !important;
}

/* Widgets de la sidebar */
[data-testid="stSidebar"] [data-baseweb="select"] > div {
    background: var(--bg);
    border: none;
    border-radius: 12px;
}

/* ---------- Titres ---------- */
h1 {
    color: var(--ink) !important;
    font-size: 30px !important;
    font-weight: 800 !important;
    letter-spacing: -0.6px;
    padding-top: 0 !important;
    margin-bottom: 4px;
}

h2, h3 {
    color: var(--ink) !important;
    font-weight: 700 !important;
}

.page-subtitle {
    color: var(--muted);
    font-size: 14px;
    font-weight: 500;
    margin-bottom: 4px;
}

.section-heading {
    color: var(--ink);
    font-size: 19px;
    font-weight: 700;
    margin: 26px 0 12px 2px;
}

/* ---------- Cartes KPI ---------- */
.kpi-card {
    position: relative;
    background: var(--card);
    border-radius: var(--radius);
    padding: 20px 20px 18px 20px;
    min-height: 128px;
    box-shadow: var(--shadow);
    overflow: hidden;
}

.kpi-card.featured {
    background: linear-gradient(145deg, #5B6BFF 0%, #4B5CF0 55%, #3A48D6 100%);
    box-shadow: 0 14px 30px rgba(75, 92, 240, 0.35);
}

.kpi-top {
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 8px;
}

.kpi-label {
    color: var(--muted);
    font-size: 14px;
    font-weight: 600;
    line-height: 1.3;
}

.kpi-badge {
    flex: none;
    width: 34px;
    height: 34px;
    border-radius: 11px;
    background: var(--brand-soft);
    color: var(--brand);
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 15px;
    font-weight: 700;
}

.kpi-value {
    color: var(--ink);
    font-size: clamp(22px, 2.1vw, 34px);
    font-weight: 800;
    letter-spacing: -0.8px;
    line-height: 1.15;
    margin-top: 16px;
    overflow-wrap: anywhere;
}

.kpi-card.featured .kpi-label { color: rgba(255, 255, 255, 0.82); }
.kpi-card.featured .kpi-value { color: #FFFFFF; }
.kpi-card.featured .kpi-badge {
    background: rgba(255, 255, 255, 0.20);
    color: #FFFFFF;
}

/* ---------- Cartes (graphiques, tableaux) ---------- */
div[data-testid="stVerticalBlockBorderWrapper"] {
    background: var(--card);
    border: none !important;
    border-radius: var(--radius) !important;
    box-shadow: var(--shadow);
    padding: 6px 8px;
}

[data-testid="stCaptionContainer"] {
    color: var(--muted);
}

/* ---------- Alertes et expander ---------- */
[data-testid="stAlert"] {
    background: var(--brand-soft);
    color: var(--ink);
    border: none;
    border-radius: 14px;
    margin-bottom: 8px;
}

[data-testid="stExpander"] {
    background: var(--card);
    border: none;
    border-radius: var(--radius);
    box-shadow: var(--shadow);
    margin-top: 18px;
}

[data-testid="stExpander"] summary {
    font-weight: 700;
    color: var(--ink);
}

/* ---------- Tableaux ---------- */
[data-testid="stDataFrame"] {
    border-radius: 14px;
    overflow: hidden;
}

/* ---------- Boutons ---------- */
.stButton button {
    background: var(--brand);
    color: white;
    border-radius: 12px;
    border: none;
    font-weight: 600;
}

.stButton button:hover {
    background: var(--brand-dark);
    color: white;
}

/* ---------- Mobile ---------- */
@media (max-width: 768px) {
    .block-container { padding: 1rem; }
    .kpi-card { min-height: 105px; padding: 15px; }
}
</style>
"""


def appliquer_style(st):
    """Design moderne type dashboard SaaS (bleu indigo, cartes blanches)."""
    st.markdown(CSS, unsafe_allow_html=True)


def afficher_graphique(st, g):
    """Affiche les graphiques."""

    st.markdown(
        f'<div class="section-heading">{html.escape(str(g["titre"]))}</div>',
        unsafe_allow_html=True
    )

    with st.container(border=True):
        if g["type"] == "ligne":
            st.line_chart(g["df"], use_container_width=True)

        elif g["type"] == "barres_h":
            try:
                st.bar_chart(
                    g["df"],
                    horizontal=True,
                    use_container_width=True
                )
            except TypeError:
                st.bar_chart(g["df"], use_container_width=True)

        else:
            st.bar_chart(g["df"], use_container_width=True)

        st.caption(g["lecture"])


def afficher_page(st, profil, page):
    """Affiche une page avec les KPI, graphiques et tableaux."""

    st.markdown(
        f'<div class="page-subtitle">Olist Business Intelligence · {html.escape(str(profil))}</div>',
        unsafe_allow_html=True
    )

    st.title(f"Dashboard {profil}")

    # KPI Cards (la première carte est mise en avant en bleu)
    kpis = page["kpis"]

    if kpis:
        colonnes = st.columns(len(kpis), gap="medium")

        for i, (col, (libelle, valeur, aide)) in enumerate(zip(colonnes, kpis)):
            with col:
                label = html.escape(str(libelle))
                value = html.escape(str(valeur))
                tooltip = html.escape(str(aide), quote=True)
                classe = "kpi-card featured" if i == 0 else "kpi-card"

                st.markdown(
                    f"""
                    <div class="{classe}" title="{tooltip}">
                        <div class="kpi-top">
                            <div class="kpi-label">{label}</div>
                            <div class="kpi-badge">↗</div>
                        </div>
                        <div class="kpi-value">{value}</div>
                    </div>
                    """,
                    unsafe_allow_html=True
                )

    # Avertissements
    if page["avertissements"]:
        with st.expander("Informations et notes sur les données", expanded=True):
            for message in page["avertissements"]:
                st.info(message, icon="ℹ️")

    # Graphiques
    if page["graphiques"]:
        st.markdown(
            '<div class="section-heading">Analyse et visualisation</div>',
            unsafe_allow_html=True
        )

        for g in page["graphiques"]:
            afficher_graphique(st, g)

    # Tableaux
    if page["tables"]:
        st.markdown(
            '<div class="section-heading">Données détaillées</div>',
            unsafe_allow_html=True
        )

        for titre, tableau in page["tables"]:
            with st.container(border=True):
                st.subheader(titre)
                st.dataframe(
                    tableau,
                    use_container_width=True,
                    hide_index=True
                )


def filtres(st, profil, t):
    """Filtres du tableau de bord."""

    if profil == "Analyste":
        st.sidebar.markdown("### Paramètres d'analyse")

        n_min = st.sidebar.slider(
            "Paniers minimum par paire",
            10, 50, 10
        )

        seul = st.sidebar.checkbox(
            "Seulement les paires dont l'IC 95 % du lift est au-dessus de 1",
            True
        )

        return {
            "n_min": n_min,
            "seulement_ic": bool(seul)
        }

    st.sidebar.markdown("### Filtres")

    mois = da.mois_disponibles(t)

    debut, fin = st.sidebar.select_slider(
        "Période (mois d'achat)",
        options=mois,
        value=(mois[0], mois[-1])
    )

    etat = st.sidebar.selectbox(
        "État du client",
        da.etats_disponibles(t)
    )

    return {
        "debut": debut,
        "fin": fin,
        "etat": etat
    }


def main(st=None, profil=None):
    if st is None:
        import streamlit as st

    st.set_page_config(
        page_title="Olist | Business Intelligence",
        page_icon="📊",
        layout="wide"
    )

    appliquer_style(st)

    # Branding sidebar
    st.sidebar.markdown(
        """
        <div class="sidebar-brand">
            <span class="sidebar-logo">◆</span>OLIST
        </div>
        <div class="sidebar-caption">Business Intelligence Platform</div>
        """,
        unsafe_allow_html=True
    )

    if profil is None:
        st.sidebar.markdown("### Navigation")

        profil = st.sidebar.radio(
            "Choisir un profil",
            da.PROFILS,
            label_visibility="collapsed"
        )

    t = da.charger()

    arguments = filtres(st, profil, t)

    page = da.construire_page(
        profil,
        t,
        **arguments
    )

    afficher_page(st, profil, page)


if __name__ == "__main__":
    main()
