"""Captures statiques des pages du tableau de bord : rendu HTML avec le MÊME thème (src/app/theme.py), les mêmes éléments (composants.elements_page)
et les mêmes graphiques que app/main.py.

Ce n'est PAS une capture du serveur Streamlit (les widgets natifs - filtres, onglets - sont simulés par du HTML) : c'est un contrôle visuel du CONTENU et du style,
utile pour le rapport et la présentation quand Streamlit n'est pas disponible. Usage : python app/captures_statiques.py   ->  outputs/app/captures/<page>.png
"""
import html
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import composants  # noqa: E402

from src.app import composants_html as ch  # noqa: E402
from src.app import donnees_app as da  # noqa: E402
from src.app import theme  # noqa: E402

CSS_STATIQUE = """
body{margin:0;display:flex;background:#F4F6FB}
aside{width:236px;min-height:100vh;background:#0B1630;padding:16px 14px;box-sizing:border-box;flex:none}
.nav{display:block;padding:9px 12px;border-radius:12px;color:#AEB8D0;font-size:14px;margin:2px 0}
.nav.on{background:#2F4BDA;color:#fff;font-weight:600}
main{flex:1;padding:20px 32px 40px 32px;max-width:1280px}
.pilules{display:flex;gap:10px;margin:4px 0 14px 0;align-items:center;flex-wrap:wrap}
.pil{background:#fff;border-radius:999px;padding:8px 16px;font-size:12.5px;box-shadow:0 4px 20px rgba(20,30,80,.06);color:#0F172A}
.pil small{color:#8A93A6;margin-right:6px;font-size:10.5px;text-transform:uppercase;letter-spacing:.5px}
.exp{background:#2F4BDA;color:#fff;border-radius:999px;padding:9px 20px;font-weight:600;font-size:13px;box-shadow:0 6px 16px rgba(47,75,218,.3);margin-left:auto}
.onglets{display:inline-flex;gap:6px;background:#fff;border-radius:999px;padding:5px;box-shadow:0 4px 20px rgba(20,30,80,.06);margin:14px 0 4px 0}
.onglets span{padding:7px 18px;border-radius:999px;font-weight:600;color:#8A93A6;font-size:13.5px}
.onglets span.on{background:#2F4BDA;color:#fff}
.sec-nom{font-size:15px;font-weight:700;margin:20px 0 6px 2px}
details{background:#fff;border-radius:12px;padding:10px 16px;margin:8px 0;border:1px solid #E8ECF6;font-size:14px}
.lim{background:#FEF3DC;border-radius:12px;padding:9px 14px;margin:6px 0;font-size:13px;color:#7a5a12}
"""


def _menu(actif):
    out = f'<div class="ob-logo"><img src="{ch.logo_uri()}"><b>Olist BI</b></div>'
    for groupe, pages in composants.GROUPES_MENU:
        out += ch.nav_titre(groupe)
        out += "".join(f'<span class="nav{" on" if p == actif else ""}">{html.escape(composants.LIBELLES_MENU[p])}</span>' for p in pages)
    out += ch.nav_titre("Filtres") + '<span class="nav">Réinitialiser les filtres</span>' + f'<div class="ob-version">Olist BI · {theme.VERSION}<br>Données 2016-2018</div>'
    return out


def _filtres(nom, kw):
    if nom not in da.PROFILS:
        return '<div class="pilules"><span class="exp">⬇ Exporter</span></div>'
    p = [("Période", f"{kw.get('debut', da.DEBUT)} → {kw.get('fin', da.FIN)}"), ("État", kw.get("etat", "Tous"))]
    if nom in ("Manager", "Logisticien"):
        p += [("Catégorie", kw.get("categorie", "Toutes")), ("Paiement", kw.get("paiement", "Tous"))]
    if nom == "Manager":
        p.append(("Statut", kw.get("statut", "Tous")))
    pil = "".join(f'<span class="pil"><small>{a}</small>{html.escape(str(b))}</span>' for a, b in p)
    return f'<div class="ob-filtres-titre">Filtres</div><div class="pilules">{pil}<span class="exp">⬇ Exporter</span></div>'


def page_html(nom, page, kw=None):
    res = composants.elements_page(nom, page)
    corps = [ch.en_tete(composants.TITRES.get(nom, nom), page.get("question", ""), n_commandes=composants._sous_titre(nom, page)[1]), _filtres(nom, kw or {})]
    if res["resume"]:
        corps.append(ch.resume(res["resume"]))
    if res["vide"]:
        corps += [f'<div class="lim">{html.escape(m)}</div>' for m in res["avertissements"]]
    else:
        corps += [res["kpis"], res["alertes"]]
        if res["limites"]:
            corps.append(f"<details open><summary>Limites et points d'attention ({len(res['limites'])})</summary>" + "".join(f'<div class="lim">{html.escape(m)}</div>' for m in res["limites"]) + "</details>")
        noms = [s for s, _ in res["sections"]]
        for i, (s, els) in enumerate(res["sections"]):
            if len(noms) > 1:
                corps.append('<div class="onglets">' + "".join(f'<span class="{"on" if j == i else ""}">{html.escape(x)}</span>' for j, x in enumerate(noms)) + "</div>")
            for el in els:
                if el[0] == "html":
                    corps.append(el[1])
                elif el[0] == "expander":
                    corps.append(f"<details><summary>{html.escape(el[1])}</summary><div class='ob-texte'>{ch.md_html(el[2])}</div></details>")
                elif el[0] == "tableau":
                    corps.append(ch.carte(el[1], ch.tableau_style(el[2]), pleine=True))
    return (f"<html><head><meta charset='utf-8'><style>{theme.css().replace('<style>', '').replace('</style>', '')}{CSS_STATIQUE}</style></head>"
            f"<body><aside>{_menu(nom)}</aside><main>{''.join(corps)}</main></body></html>")


CAS = [("accueil", "Accueil", {}), ("manager", "Manager", {}), ("manager_6mois", "Manager", {"debut": "2018-03", "fin": "2018-08"}), ("logisticien", "Logisticien", {}),
       ("analyste", "Analyste", {}), ("qualite", "Qualité", {}), ("manager_sp_nov2017", "Manager", {"debut": "2017-11", "fin": "2017-11", "etat": "SP"})]


def main(cas=None, sortie=None):
    from playwright.sync_api import sync_playwright
    sortie = Path(sortie) if sortie else RACINE / "outputs" / "app" / "captures"
    sortie.mkdir(parents=True, exist_ok=True)
    t = da.charger()
    with sync_playwright() as p:
        nav = p.chromium.launch()
        for fichier, page_nom, kw in (cas or CAS):
            page = da.construire_page(page_nom, t, **kw)
            pg = nav.new_page(viewport={"width": 1500, "height": 900}, device_scale_factor=1)
            pg.set_content(page_html(page_nom, page, kw))
            pg.wait_for_timeout(300)
            pg.screenshot(path=str(sortie / f"{fichier}.png"), full_page=True)
            pg.close()
        nav.close()
    print("captures écrites dans", sortie)


if __name__ == "__main__":
    main()
