"""Captures statiques des 3 profils du dashboard (rendu HTML des mêmes données que app/main.py).

Ce n'est PAS une capture du serveur Streamlit : c'est un rendu fidèle du contenu des pages (mêmes KPI, figures, tableaux,
avertissements), utile pour le rapport et la présentation quand Streamlit n'est pas disponible.

Usage : python app/captures_statiques.py   ->  outputs/app/captures/<profil>.png
"""
import base64
import html
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))

from src.app import donnees_app as da  # noqa: E402

CSS = """
body{margin:0;font-family:'Source Sans Pro',Arial,sans-serif;background:#fff;color:#262730;display:flex}
aside{width:230px;background:#f0f2f6;padding:24px 18px;min-height:100vh;box-sizing:border-box;flex:none}
aside h3{margin:0 0 12px;font-size:15px}
.r{display:flex;align-items:center;gap:8px;margin:7px 0;font-size:15px}
.dot{width:14px;height:14px;border-radius:50%;border:2px solid #9aa0a6;box-sizing:border-box}
.on .dot{border:4px solid #ff4b4b}
aside p{font-size:12px;color:#6b7280;margin-top:30px}
main{flex:1;padding:28px 40px;max-width:1080px}
h1{font-size:30px;margin:0 0 18px}
h2{font-size:20px;margin:26px 0 8px}
.k{display:flex;gap:16px;margin-bottom:14px}
.k div{flex:1;background:#f7f8fa;border-radius:8px;padding:12px 14px}
.k b{display:block;font-size:12px;color:#6b7280;font-weight:600}
.k span{font-size:26px}
.k small{display:block;color:#8a919a;font-size:11px;margin-top:2px}
.w{background:#fff8e1;border-left:4px solid #f0b429;padding:10px 14px;margin:8px 0;font-size:14px;border-radius:4px}
img{max-width:100%;border:1px solid #eee}
.f{font-size:12px;color:#444;margin:6px 0}
.c{font-size:13px;color:#6b7280;margin:4px 0 0}
table{border-collapse:collapse;font-size:12.5px;width:100%}
th,td{border-bottom:1px solid #e5e7eb;padding:5px 8px;text-align:left}
th{background:#f7f8fa}
"""


def image_graphique(g, chemin):
    """Dessine un graphique du contenu de page avec matplotlib (équivalent statique de st.line_chart / st.bar_chart)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["text.parse_math"] = False
    df = g["df"]
    fig, ax = plt.subplots(figsize=(8, 3.4))
    if g["type"] == "ligne":
        for c in df.columns:
            ax.plot(range(len(df)), df[c].values, color="#ff4b4b", lw=2)
        pas = max(1, len(df) // 9)
        ax.set_xticks(range(0, len(df), pas)); ax.set_xticklabels(df.index[::pas], rotation=45, fontsize=8)
    elif g["type"] == "barres_h":
        ax.barh(df.index.astype(str)[::-1], df.iloc[:, 0].values[::-1], color="#ff4b4b")
        ax.tick_params(axis="y", labelsize=8)
    else:
        ax.bar(df.index.astype(str), df.iloc[:, 0].values, color="#ff4b4b")
        ax.tick_params(axis="x", labelsize=8, rotation=15)
    ax.grid(alpha=0.3); ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout(); fig.savefig(chemin, dpi=110); plt.close(fig)


def page_html(profil, page, filtres_txt, dossier_fig):
    prof = "".join(f'<div class="r{" on" if p == profil else ""}"><span class="dot"></span>{p}</div>' for p in da.PROFILS)
    k = "".join(f"<div><b>{html.escape(a)}</b><span>{html.escape(b)}</span><small>{html.escape(c)}</small></div>" for a, b, c in page["kpis"])
    w = "".join(f'<div class="w">{html.escape(m)}</div>' for m in page["avertissements"])
    figs = ""
    for i, g in enumerate(page["graphiques"]):
        chemin = dossier_fig / f"{profil.lower()}_{i}.png"
        image_graphique(g, chemin)
        b64 = base64.b64encode(chemin.read_bytes()).decode()
        figs += f'<h2>{html.escape(g["titre"])}</h2><img src="data:image/png;base64,{b64}" style="width:62%"><p class="c">{html.escape(g["lecture"])}</p>'
    tabs = ""
    for titre, df in page["tables"]:
        tabs += f"<h2>{html.escape(titre)}</h2>" + df.to_html(index=False, border=0, escape=True)
    return (f"<html><head><meta charset='utf-8'><style>{CSS}</style></head><body><aside><h3>Profil</h3>{prof}"
            f"<p class='f'>{filtres_txt}</p><p>Données Olist, janvier 2017 à août 2018. CA = commandes livrées, hors transport.</p></aside>"
            f"<main><h1>Profil {profil}</h1><div class='k'>{k}</div>{w}{figs}{tabs}</main></body></html>")


def main():
    from playwright.sync_api import sync_playwright
    sortie = RACINE / "outputs" / "app"
    (sortie / "captures").mkdir(parents=True, exist_ok=True)
    (sortie / "figures_s5").mkdir(exist_ok=True)
    t = da.charger()
    cas = [("manager", "Manager", {}, "Période : 2017-01 à 2018-08<br>État : Tous les États"),
           ("logisticien", "Logisticien", {}, "Période : 2017-01 à 2018-08<br>État : Tous les États"),
           ("analyste", "Analyste", {}, "Paniers minimum : 10<br>IC 95 % > 1 : oui"),
           ("manager_sp_nov2017", "Manager", {"debut": "2017-11", "fin": "2017-11", "etat": "SP"}, "Période : 2017-11 à 2017-11<br>État : SP")]
    with sync_playwright() as p:
        nav = p.chromium.launch()
        for nom, profil, kw, txt in cas:
            page = da.construire_page(profil, t, **kw)
            pg = nav.new_page(viewport={"width": 1400, "height": 900}, device_scale_factor=1.5)
            pg.set_content(page_html(profil, page, txt, sortie / "figures_s5"))
            pg.screenshot(path=str(sortie / "captures" / f"{nom}.png"), full_page=True)
            pg.close()
        nav.close()
    print("captures écrites dans", sortie / "captures")


if __name__ == "__main__":
    main()
