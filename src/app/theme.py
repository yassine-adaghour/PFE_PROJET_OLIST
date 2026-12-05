"""Thème visuel du tableau de bord (palette et CSS global) : un seul endroit, aucune page ne duplique de CSS.

Style visé : « SaaS dashboard » clair et aéré (fond gris très clair, cartes blanches arrondies, barre latérale navy, indigo en couleur principale).
``css()`` retourne la feuille de style complète ; ``app/composants.py`` l'injecte une fois par rendu avec ``st.markdown(unsafe_allow_html=True)``.
Les classes propres au projet commencent par ``ob-`` ; les sélecteurs Streamlit utilisés sont les ``data-testid`` publics (stSidebar, stHeader, stSelectbox...).
Aucun calcul ici : ce module ne dépend ni de pandas ni de Streamlit.
"""

PALETTE = {
    "fond": "#F4F6FB", "carte": "#FFFFFF", "navy": "#0B1630", "navy_carte": "#0B1A4A", "primaire": "#2F4BDA", "primaire_clair": "#DDE3FB",
    "texte": "#0F172A", "texte2": "#8A93A6", "bordure": "#E8ECF6",
    "vert": "#22C58B", "vert_fond": "#E7F8F0", "orange": "#F59E0B", "orange_fond": "#FEF3DC", "rouge": "#EF4444", "rouge_fond": "#FDECEC",
    "violet": "#8B5CF6", "cyan": "#38BDF8",
}
COULEURS_ICONES = {"rouge": "#EF4444", "orange": "#F59E0B", "vert": "#22C58B", "bleu": "#3B4EE8", "violet": "#8B5CF6", "cyan": "#38BDF8"}
POLICE = "Inter, 'Plus Jakarta Sans', 'Segoe UI', Arial, sans-serif"
VERSION = "v2.0"


def css():
    p = PALETTE
    return f"""<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
html, body, .stApp, [class*="css"] {{ font-family: {POLICE}; }}
.stApp {{ background: {p['fond']}; color: {p['texte']}; }}
[data-testid="stHeader"] {{ background: transparent; }}
[data-testid="stToolbar"], [data-testid="stDecoration"], #MainMenu, footer {{ display: none !important; visibility: hidden; }}
[data-testid="stSidebarNav"] {{ display: none !important; }}
.block-container {{ padding: 1.2rem 2rem 3rem 2rem; max-width: 1500px; }}
h1, h2, h3 {{ font-family: {POLICE}; color: {p['texte']}; }}

/* ---------- barre latérale ---------- */
[data-testid="stSidebar"] {{ background: {p['navy']}; border-right: none; }}
[data-testid="stSidebar"] > div:first-child {{ padding-top: 1rem; }}
[data-testid="stSidebar"] * {{ color: #AEB8D0; }}
[data-testid="stSidebar"] .stButton > button {{ width: 100%; justify-content: flex-start; text-align: left; background: transparent; border: none; border-radius: 12px;
  padding: .55rem .85rem; font-weight: 500; font-size: 14px; color: #AEB8D0; box-shadow: none; }}
[data-testid="stSidebar"] .stButton > button:hover {{ background: rgba(255,255,255,.07); color: #fff; }}
[data-testid="stSidebar"] .stButton > button p {{ font-size: 14px; margin: 0; }}
[data-testid="stSidebar"] .stButton > button[kind="primary"], [data-testid="stSidebar"] .stButton > button[data-testid="stBaseButton-primary"] {{
  background: {p['primaire']}; color: #fff; font-weight: 600; box-shadow: 0 6px 16px rgba(47,75,218,.45); }}
[data-testid="stSidebar"] .stButton > button[kind="primary"] *, [data-testid="stSidebar"] .stButton > button[data-testid="stBaseButton-primary"] * {{ color: #fff; }}
.ob-logo {{ display: flex; align-items: center; gap: 10px; padding: 6px 8px 18px 8px; }}
.ob-logo b {{ color: #fff; font-size: 20px; letter-spacing: .2px; }}
.ob-logo img {{ width: 30px; height: 30px; }}
.ob-nav-titre {{ font-size: 10.5px; letter-spacing: 1.4px; color: #6E7B9A !important; font-weight: 600; padding: 14px 10px 4px 10px; text-transform: uppercase; }}
.ob-version {{ font-size: 11px; color: #6E7B9A !important; padding: 10px; }}

/* ---------- en-tête de page ---------- */
.ob-header {{ display: flex; align-items: center; justify-content: space-between; margin: 0 0 14px 0; gap: 16px; }}
.ob-header h1 {{ font-size: 28px; font-weight: 800; margin: 0; letter-spacing: -.3px; }}
.ob-header .ob-sous {{ color: {p['texte2']}; font-size: 13.5px; margin-top: 3px; }}
.ob-header-droite {{ display: flex; align-items: center; gap: 12px; flex: none; }}
.ob-puce {{ background: #fff; border-radius: 999px; padding: 8px 16px; font-size: 13px; color: {p['texte']}; box-shadow: 0 4px 20px rgba(20,30,80,.06); font-weight: 500; }}
.ob-puce b {{ color: {p['primaire']}; }}
.ob-icone-ronde {{ position: relative; width: 38px; height: 38px; border-radius: 50%; background: #fff; display: flex; align-items: center; justify-content: center; box-shadow: 0 4px 20px rgba(20,30,80,.06); }}
.ob-icone-ronde img {{ width: 18px; height: 18px; }}
.ob-icone-ronde i {{ position: absolute; top: 8px; right: 9px; width: 8px; height: 8px; border-radius: 50%; background: {p['vert']}; border: 2px solid #fff; }}
.ob-avatar {{ width: 38px; height: 38px; border-radius: 50%; background: linear-gradient(135deg,#1F3FBF,#3B82F6); color: #fff; font-weight: 700; font-size: 13px; display: flex; align-items: center; justify-content: center; }}
.ob-resume {{ background: #EEF2FF; border-radius: 12px; padding: 10px 16px; color: #31407a; font-size: 13px; margin: 6px 0 16px 0; }}
.ob-question {{ color: {p['texte2']}; font-size: 13.5px; margin: -6px 0 12px 0; }}

/* ---------- filtres (widgets Streamlit en pilules) ---------- */
.ob-filtres-titre {{ font-size: 11px; color: {p['texte2']}; font-weight: 600; letter-spacing: .6px; text-transform: uppercase; margin: 2px 0 0 4px; }}
div[data-baseweb="select"] > div {{ border-radius: 999px !important; background: #fff !important; border: 1px solid {p['bordure']} !important; min-height: 40px; box-shadow: 0 2px 10px rgba(20,30,80,.04); }}
[data-testid="stSelectbox"] label, [data-testid="stSelectSlider"] label, [data-testid="stSlider"] label {{ font-size: 11px !important; color: {p['texte2']} !important; font-weight: 600; text-transform: uppercase; letter-spacing: .6px; }}
.stButton > button, .stDownloadButton > button {{ border-radius: 999px; font-weight: 600; border: 1px solid {p['bordure']}; padding: .4rem 1.1rem; }}
.main .stDownloadButton > button, [data-testid="stMain"] .stDownloadButton > button {{ background: {p['primaire']}; color: #fff; border: none; box-shadow: 0 6px 16px rgba(47,75,218,.30); }}
.main .stDownloadButton > button *, [data-testid="stMain"] .stDownloadButton > button * {{ color: #fff; }}
.stTabs [data-baseweb="tab-list"] {{ gap: 6px; background: #fff; border-radius: 999px; padding: 5px; width: fit-content; box-shadow: 0 4px 20px rgba(20,30,80,.06); }}
.stTabs [data-baseweb="tab"] {{ border-radius: 999px; padding: 7px 18px; height: auto; font-weight: 600; color: {p['texte2']}; }}
.stTabs [aria-selected="true"] {{ background: {p['primaire']}; color: #fff; }}
.stTabs [aria-selected="true"] * {{ color: #fff; }}
.stTabs [data-baseweb="tab-highlight"], .stTabs [data-baseweb="tab-border"] {{ display: none; }}

/* ---------- cartes ---------- */
.ob-carte {{ background: {p['carte']}; border-radius: 16px; box-shadow: 0 4px 20px rgba(20,30,80,.06); padding: 18px 20px; margin-bottom: 16px; border: 1px solid #F0F3FA; }}
.ob-carte h3 {{ font-size: 16.5px; font-weight: 700; margin: 0 0 2px 0; display: flex; align-items: center; justify-content: space-between; }}
.ob-carte .ob-menu {{ color: {p['texte2']}; font-weight: 700; letter-spacing: 1px; cursor: default; }}
.ob-carte .ob-sous-titre {{ color: {p['texte2']}; font-size: 12.5px; margin-bottom: 8px; }}
.ob-carte img.ob-graphique {{ width: 100%; display: block; margin: 6px 0 4px 0; }}
.ob-lecture {{ color: #4B5675; font-size: 12.8px; line-height: 1.5; border-top: 1px dashed {p['bordure']}; padding-top: 9px; margin-top: 6px; }}
.ob-lecture b {{ color: {p['primaire']}; }}
.ob-sombre {{ background: {p['navy_carte']}; color: #fff; border: none; }}
.ob-sombre h3 {{ color: #fff; }}
.ob-sombre .ob-lecture {{ color: #B7C3E8; border-top-color: rgba(255,255,255,.15); }}
.ob-sombre .ob-lecture b {{ color: {p['cyan']}; }}
.ob-grille {{ display: grid; gap: 16px; margin-bottom: 16px; }}
.ob-g2 {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
.ob-g3 {{ grid-template-columns: repeat(3, minmax(0, 1fr)); }}
.ob-g4 {{ grid-template-columns: repeat(4, minmax(0, 1fr)); }}
.ob-g2 > .ob-pleine {{ grid-column: 1 / -1; }}
.ob-section-titre {{ font-size: 11.5px; letter-spacing: 1.3px; text-transform: uppercase; color: {p['texte2']}; font-weight: 700; margin: 8px 2px 8px 2px; }}

/* ---------- KPI ---------- */
.ob-kpi {{ background: #fff; border-radius: 16px; box-shadow: 0 4px 20px rgba(20,30,80,.06); padding: 16px 18px; position: relative; border: 1px solid #F0F3FA; min-height: 112px; }}
.ob-kpi-tete {{ display: flex; align-items: center; gap: 12px; }}
.ob-ico {{ width: 44px; height: 44px; border-radius: 12px; display: flex; align-items: center; justify-content: center; flex: none; }}
.ob-ico img {{ width: 22px; height: 22px; }}
.ob-kpi-lib {{ color: {p['texte2']}; font-size: 12.5px; font-weight: 500; line-height: 1.25; }}
.ob-kpi-val {{ font-size: 28px; font-weight: 800; letter-spacing: -.5px; line-height: 1.15; margin-top: 2px; }}
.ob-kpi-bas {{ display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-top: 6px; }}
.ob-kpi .ob-menu {{ position: absolute; top: 10px; right: 14px; color: #B5BCCB; font-weight: 800; letter-spacing: 1px; }}
.ob-kpi img.ob-spark {{ height: 30px; width: 90px; }}
.ob-delta {{ display: inline-block; border-radius: 999px; padding: 3px 9px; font-size: 11.5px; font-weight: 700; white-space: nowrap; }}
.ob-delta.bon {{ background: {p['vert_fond']}; color: #12A06B; }}
.ob-delta.mauvais {{ background: {p['rouge_fond']}; color: #DC2626; }}
.ob-delta.neutre {{ background: #EEF1F8; color: {p['texte2']}; }}
.ob-hero {{ background: linear-gradient(135deg, #1F3FBF 0%, #3B82F6 100%); color: #fff; border-radius: 18px; padding: 18px 20px; box-shadow: 0 10px 28px rgba(47,75,218,.35); min-height: 112px; position: relative; }}
.ob-hero .ob-kpi-lib {{ color: #D5E0FF; font-size: 13px; }}
.ob-hero .ob-kpi-val {{ font-size: 40px; color: #fff; margin-top: 6px; }}
.ob-hero .ob-delta {{ background: rgba(255,255,255,.2); color: #fff; }}
.ob-hero .ob-delta.mauvais {{ background: rgba(255,255,255,.92); color: #DC2626; }}
.ob-hero .ob-ico {{ background: rgba(255,255,255,.2) !important; position: absolute; top: 16px; right: 16px; }}
.ob-hero .ob-note {{ color: #D5E0FF; font-size: 11.5px; margin-top: 6px; }}
.ob-bandeau {{ background: linear-gradient(120deg, #1F3FBF 0%, #3B82F6 100%); border-radius: 16px; padding: 18px 24px; display: grid; gap: 18px; box-shadow: 0 10px 28px rgba(47,75,218,.30); margin-bottom: 16px; }}
.ob-bandeau .ob-b-lib {{ color: #CFDBFF; font-size: 12.5px; }}
.ob-bandeau .ob-b-val {{ color: #fff; font-size: 28px; font-weight: 700; margin-top: 4px; letter-spacing: -.4px; }}
.ob-bandeau .ob-b-delta {{ color: #CFFAE6; font-size: 11.5px; font-weight: 600; margin-top: 2px; }}
.ob-bandeau .ob-b-delta.mauvais {{ color: #FFD1D1; }}

/* ---------- alertes, progression, classements ---------- */
.ob-alertes {{ background: {p['navy_carte']}; color: #fff; border-radius: 16px; padding: 18px 20px; margin-bottom: 16px; box-shadow: 0 10px 28px rgba(11,26,74,.28); }}
.ob-alertes h3 {{ color: #fff; font-size: 16.5px; margin: 0 0 10px 0; display: flex; justify-content: space-between; align-items: center; }}
.ob-alertes .ob-nb {{ background: rgba(255,255,255,.15); border-radius: 999px; font-size: 11px; padding: 2px 9px; }}
.ob-alerte {{ display: flex; gap: 12px; align-items: flex-start; background: rgba(255,255,255,.06); border-radius: 12px; padding: 10px 12px; margin-bottom: 8px; font-size: 13px; line-height: 1.45; color: #E6ECFF; }}
.ob-alerte .ob-pastille {{ width: 28px; height: 28px; border-radius: 50%; flex: none; display: flex; align-items: center; justify-content: center; }}
.ob-alerte .ob-pastille img {{ width: 14px; height: 14px; }}
.ob-alerte.succes .ob-pastille {{ background: {p['vert']}; }}
.ob-alerte.alerte .ob-pastille {{ background: {p['orange']}; }}
.ob-alerte.erreur .ob-pastille {{ background: {p['rouge']}; }}
.ob-alerte.info .ob-pastille {{ background: {p['cyan']}; }}
.ob-prog {{ margin: 11px 0; }}
.ob-prog-tete {{ display: flex; justify-content: space-between; align-items: center; font-size: 13px; margin-bottom: 5px; }}
.ob-prog-tete span:last-child {{ color: {p['texte2']}; font-weight: 600; }}
.ob-prog-piste {{ height: 7px; border-radius: 99px; background: #EEF1F8; overflow: hidden; }}
.ob-prog-barre {{ height: 100%; border-radius: 99px; }}
.ob-sombre .ob-prog-tete {{ color: #E6ECFF; }}
.ob-sombre .ob-prog-tete span:last-child {{ color: #9FB0DC; }}
.ob-sombre .ob-prog-piste {{ background: rgba(255,255,255,.14); }}
.ob-classement {{ background: #0F1B3D; border-radius: 14px; padding: 14px 16px; margin-bottom: 10px; color: #fff; }}
.ob-classement .ob-c-tete {{ display: flex; justify-content: space-between; font-size: 12.5px; color: #AFC0EA; }}
.ob-classement .ob-c-nom {{ font-size: 14px; font-weight: 600; color: #fff; margin: 4px 0 8px 0; }}
.ob-classement .ob-c-bas {{ display: flex; justify-content: space-between; font-size: 12px; color: #AFC0EA; margin-top: 6px; }}

/* ---------- tableaux ---------- */
.ob-tableau-zone {{ max-height: 420px; overflow: auto; border-radius: 12px; }}
table.ob-tableau {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
table.ob-tableau th {{ background: #F6F8FD; color: {p['texte2']}; font-size: 10.8px; letter-spacing: .8px; text-transform: uppercase; text-align: left; padding: 10px 12px; position: sticky; top: 0; font-weight: 700; }}
table.ob-tableau td {{ padding: 11px 12px; border-bottom: 1px solid #F0F3FA; color: {p['texte']}; vertical-align: middle; }}
table.ob-tableau tr:hover td {{ background: #FAFBFF; }}
table.ob-tableau td.num {{ text-align: right; font-variant-numeric: tabular-nums; }}
table.ob-tableau th.num {{ text-align: right; }}
.ob-badge {{ display: inline-block; border-radius: 999px; padding: 3px 11px; font-size: 11.5px; font-weight: 600; }}
.ob-badge.vert {{ background: {p['vert_fond']}; color: #12A06B; }}
.ob-badge.orange {{ background: {p['orange_fond']}; color: #B7791F; }}
.ob-badge.rouge {{ background: {p['rouge_fond']}; color: #DC2626; }}
.ob-badge.gris {{ background: #EEF1F8; color: #5B6785; }}
.ob-pastille-ligne {{ display: inline-flex; width: 26px; height: 26px; border-radius: 8px; align-items: center; justify-content: center; margin-right: 8px; vertical-align: middle; font-size: 11px; font-weight: 700; color: #fff; }}
.ob-note-bas {{ color: {p['texte2']}; font-size: 12px; margin: 8px 2px 0 2px; }}
.ob-texte p {{ font-size: 14px; line-height: 1.6; margin: 6px 0; color: #26324F; }}
.ob-texte ul, .ob-texte ol {{ margin: 6px 0 6px 18px; padding: 0; font-size: 14px; line-height: 1.6; color: #26324F; }}
.ob-texte code {{ background: #EEF2FF; border-radius: 6px; padding: 1px 6px; font-size: 12.5px; }}
.ob-profil {{ border-radius: 16px; padding: 18px; background: #fff; box-shadow: 0 4px 20px rgba(20,30,80,.06); border: 1px solid #F0F3FA; }}
.ob-profil h4 {{ margin: 10px 0 4px 0; font-size: 16px; }}
.ob-profil p {{ color: #55617F; font-size: 13px; line-height: 1.5; margin: 0; }}
@media (max-width: 1100px) {{ .ob-g3, .ob-g4 {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }} }}
@media (max-width: 760px) {{ .ob-g2, .ob-g3, .ob-g4 {{ grid-template-columns: 1fr; }} .ob-header {{ flex-direction: column; align-items: flex-start; }} }}
</style>"""
