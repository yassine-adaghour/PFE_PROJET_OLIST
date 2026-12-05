"""Composants HTML réutilisables du tableau de bord : fonctions pures qui retournent du HTML (chaînes), sans Streamlit.

Cartes KPI (blanche, « hero » bleue, bandeau bleu), badges de variation, cartes d'alertes sombres, barres de progression, classements sombres,
tableaux stylés, cartes de graphiques, en-tête de page. Le CSS correspondant est dans ``theme.py`` (classes ``ob-*``).

Règles : tout texte venant des données est échappé (``html.escape``) ; le HTML est écrit sur une seule ligne (pas de ligne vide, qui couperait
le bloc HTML dans le rendu markdown de Streamlit) ; les icônes et mini-courbes sont des images SVG encodées en base64 (aucun fichier externe).
Chaque KPI porte son infobulle (attribut ``title`` = définition).
"""
import base64
import html
import re

import numpy as np
import pandas as pd

from src.app import formats as fm
from src.app import theme

_ICONES = {
    "accueil": '<rect x="3" y="3" width="7" height="7"/><rect x="14" y="3" width="7" height="7"/><rect x="14" y="14" width="7" height="7"/><rect x="3" y="14" width="7" height="7"/>',
    "maison": '<path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><polyline points="9 22 9 12 15 12 15 22"/>',
    "clients": '<path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/>',
    "camion": '<rect x="1" y="3" width="15" height="13"/><polygon points="16 8 20 8 23 11 23 16 16 16 16 8"/><circle cx="5.5" cy="18.5" r="2.5"/><circle cx="18.5" cy="18.5" r="2.5"/>',
    "barres": '<line x1="12" y1="20" x2="12" y2="10"/><line x1="18" y1="20" x2="18" y2="4"/><line x1="6" y1="20" x2="6" y2="16"/>',
    "etoile": '<polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/>',
    "sac": '<path d="M6 2L3 6v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V6l-3-4z"/><line x1="3" y1="6" x2="21" y2="6"/><path d="M16 10a4 4 0 0 1-8 0"/>',
    "colis": '<path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"/><polyline points="3.27 6.96 12 12.01 20.73 6.96"/><line x1="12" y1="22.08" x2="12" y2="12"/>',
    "horloge": '<circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/>',
    "alerte": '<path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/>',
    "ok": '<polyline points="20 6 9 17 4 12"/>',
    "tendance": '<polyline points="23 6 13.5 15.5 8.5 10.5 1 18"/><polyline points="17 6 23 6 23 12"/>',
    "carte": '<rect x="1" y="4" width="22" height="16" rx="2" ry="2"/><line x1="1" y1="10" x2="23" y2="10"/>',
    "pourcent": '<line x1="19" y1="5" x2="5" y2="19"/><circle cx="6.5" cy="6.5" r="2.5"/><circle cx="17.5" cy="17.5" r="2.5"/>',
    "base": '<ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M21 12c0 1.66-4 3-9 3s-9-1.34-9-3"/><path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5"/>',
    "cloche": '<path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.73 21a2 2 0 0 1-3.46 0"/>',
    "reglages": '<line x1="4" y1="21" x2="4" y2="14"/><line x1="4" y1="10" x2="4" y2="3"/><line x1="12" y1="21" x2="12" y2="12"/><line x1="12" y1="8" x2="12" y2="3"/><line x1="20" y1="21" x2="20" y2="16"/><line x1="20" y1="12" x2="20" y2="3"/><line x1="1" y1="14" x2="7" y2="14"/><line x1="9" y1="8" x2="15" y2="8"/><line x1="17" y1="16" x2="23" y2="16"/>',
    "bouclier": '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><polyline points="9 12 11 14 15 10"/>',
    "repeter": '<polyline points="17 1 21 5 17 9"/><path d="M3 11V9a4 4 0 0 1 4-4h14"/><polyline points="7 23 3 19 7 15"/><path d="M21 13v2a4 4 0 0 1-4 4H3"/>',
    "croix": '<circle cx="12" cy="12" r="10"/><line x1="15" y1="9" x2="9" y2="15"/><line x1="9" y1="9" x2="15" y2="15"/>',
    "info": '<circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/>',
    "euro": '<line x1="12" y1="1" x2="12" y2="23"/><path d="M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6"/>',
    "magasin": '<path d="M3 9l1-5h16l1 5"/><path d="M3 9a3 3 0 0 0 6 0 3 3 0 0 0 6 0 3 3 0 0 0 6 0"/><path d="M5 12v8h14v-8"/>',
}


def e(texte):
    """Échappe un texte venant des données."""
    return html.escape(str(texte), quote=True)


def une_ligne(h):
    """Supprime les retours à la ligne et les espaces entre balises (un bloc HTML ne doit pas contenir de ligne vide)."""
    return re.sub(r">\s+<", "><", h.replace("\n", " ")).strip()


def _uri_svg(svg):
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf-8")).decode("ascii")


def icone_uri(nom, couleur="#FFFFFF", epaisseur=2):
    """Icône (trait) en image SVG encodée. ``nom`` doit être dans ``noms_icones()``."""
    corps = _ICONES.get(nom, _ICONES["info"])
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{couleur}" stroke-width="{epaisseur}" '
           f'stroke-linecap="round" stroke-linejoin="round">{corps}</svg>')
    return _uri_svg(svg)


def noms_icones():
    return sorted(_ICONES)


def logo_uri():
    """Petite icône en barres colorées (logo « Olist BI »)."""
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="9" fill="#2F4BDA"/>'
           '<rect x="7" y="16" width="4.5" height="9" rx="2" fill="#38BDF8"/><rect x="13.7" y="9" width="4.5" height="16" rx="2" fill="#FFFFFF"/>'
           '<rect x="20.5" y="13" width="4.5" height="12" rx="2" fill="#22C58B"/></svg>')
    return _uri_svg(svg)


def sparkline_uri(valeurs, couleur="#2F4BDA", largeur=90, hauteur=30):
    """Mini-courbe lissée (SVG) d'une série mensuelle ; None si moins de 3 valeurs exploitables."""
    v = [x for x in (valeurs or []) if x is not None and not (isinstance(x, float) and np.isnan(x))]
    if len(v) < 3:
        return None
    a, b = min(v), max(v)
    marge = 3
    n = len(v)
    pts = [(marge + i * (largeur - 2 * marge) / (n - 1), hauteur - marge - ((x - a) / (b - a) if b > a else 0.5) * (hauteur - 2 * marge)) for i, x in enumerate(v)]
    d = f"M{pts[0][0]:.1f},{pts[0][1]:.1f}"
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        xm = (x0 + x1) / 2
        d += f" C{xm:.1f},{y0:.1f} {xm:.1f},{y1:.1f} {x1:.1f},{y1:.1f}"
    aire = d + f" L{pts[-1][0]:.1f},{hauteur} L{pts[0][0]:.1f},{hauteur} Z"
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{largeur}" height="{hauteur}" viewBox="0 0 {largeur} {hauteur}">'
           f'<defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{couleur}" stop-opacity=".25"/><stop offset="1" stop-color="{couleur}" stop-opacity="0"/></linearGradient></defs>'
           f'<path d="{aire}" fill="url(#g)"/><path d="{d}" fill="none" stroke="{couleur}" stroke-width="2" stroke-linecap="round"/>'
           f'<circle cx="{pts[-1][0]:.1f}" cy="{pts[-1][1]:.1f}" r="2.6" fill="{couleur}"/></svg>')
    return _uri_svg(svg)


# ---------------------------------------------------------------- badges
def sens_delta(delta, inverse=False):
    """'bon', 'mauvais' ou 'neutre' selon le signe de la variation ('+4,2 %') et le sens de l'indicateur (inverse : plus bas = mieux)."""
    if not delta:
        return "neutre"
    s = str(delta).strip()
    chiffres = re.sub(r"[^0-9]", "", s)
    if not chiffres or int(chiffres) == 0:
        return "neutre"
    positif = not s.startswith("-")
    return "bon" if positif != bool(inverse) else "mauvais"


def badge_delta(delta, inverse=False):
    """Badge de variation : ▲ vert / ▼ rouge (le rouge signale une dégradation, même pour un indicateur « plus bas = mieux »). ``n/a`` si absent."""
    if not delta:
        return '<span class="ob-delta neutre" title="Comparaison impossible sur cette période">n/a</span>'
    s = str(delta).strip()
    sens = sens_delta(s, inverse)
    fleche = "" if sens == "neutre" else ("▲ " if not s.startswith("-") else "▼ ")
    return f'<span class="ob-delta {sens}">{fleche}{e(s)}</span>'


def badge_statut(texte, couleur="gris"):
    return f'<span class="ob-badge {couleur if couleur in ("vert", "orange", "rouge", "gris") else "gris"}">{e(texte)}</span>'


# ---------------------------------------------------------------- KPI
def _pastille_icone(nom, couleur):
    fond = theme.COULEURS_ICONES.get(couleur, couleur)
    return f'<div class="ob-ico" style="background:{fond}"><img src="{icone_uri(nom)}" alt=""></div>'


def carte_kpi(libelle, valeur, aide="", delta=None, inverse=False, icone="barres", couleur="bleu", serie=None):
    """Carte KPI blanche : icône colorée, libellé, valeur, badge de variation, mini-courbe, menu « ... ». ``delta=False`` : pas de badge (page sans notion de variation) ; ``None`` : « n/a »."""
    spark = sparkline_uri(serie, theme.COULEURS_ICONES.get(couleur, theme.PALETTE["primaire"]))
    img = f'<img class="ob-spark" src="{spark}" alt="">' if spark else ""
    return une_ligne(f'<div class="ob-kpi" title="{e(aide)}"><span class="ob-menu">···</span><div class="ob-kpi-tete">{_pastille_icone(icone, couleur)}'
                     f'<div><div class="ob-kpi-lib">{e(libelle)}</div><div class="ob-kpi-val">{e(valeur)}</div></div></div>'
                     f'<div class="ob-kpi-bas">{"" if delta is False else badge_delta(delta, inverse)}{img}</div></div>')


def carte_hero(libelle, valeur, aide="", delta=None, inverse=False, icone="euro", note=""):
    """Carte KPI « hero » : fond bleu dégradé, très gros chiffre (indicateur principal)."""
    n = f'<div class="ob-note">{e(note)}</div>' if note else ""
    return une_ligne(f'<div class="ob-hero" title="{e(aide)}">{_pastille_icone(icone, "rgba(255,255,255,.2)")}<div class="ob-kpi-lib">{e(libelle)}</div>'
                     f'<div class="ob-kpi-val">{e(valeur)}</div><div style="margin-top:8px">{"" if delta is False else badge_delta(delta, inverse)}</div>{n}</div>')


def bandeau_kpi(items):
    """Bandeau bleu horizontal : ``items`` = [(libellé, valeur, aide, delta ou None, inverse)] (4 indicateurs côte à côte)."""
    cases = []
    for it in items:
        lib, val, aide = it[0], it[1], it[2] if len(it) > 2 else ""
        delta = it[3] if len(it) > 3 else None
        inverse = it[4] if len(it) > 4 else False
        if delta is False:
            d = ""
        elif delta:
            sens = sens_delta(delta, inverse)
            fl = "" if sens == "neutre" else ("▲ " if not str(delta).startswith("-") else "▼ ")
            d = f'<div class="ob-b-delta {"mauvais" if sens == "mauvais" else ""}">{fl}{e(delta)}</div>'
        else:
            d = '<div class="ob-b-delta" style="color:#9FB6F5">n/a</div>'
        cases.append(f'<div title="{e(aide)}"><div class="ob-b-lib">{e(lib)}</div><div class="ob-b-val">{e(val)}</div>{d}</div>')
    return une_ligne(f'<div class="ob-bandeau" style="grid-template-columns:repeat({max(len(cases), 1)},minmax(0,1fr))">{"".join(cases)}</div>')


# ---------------------------------------------------------------- alertes, progression, classement
def carte_alerte(titre, lignes, icone_titre=None):
    """Carte sombre d'alertes : ``lignes`` = [(niveau, texte)], niveau parmi succes, alerte, erreur, info (pastille verte, orange, rouge, cyan)."""
    icones = {"succes": "ok", "alerte": "alerte", "erreur": "croix", "info": "info"}
    corps = "".join(f'<div class="ob-alerte {n if n in icones else "info"}"><span class="ob-pastille"><img src="{icone_uri(icones.get(n, "info"))}" alt=""></span><div>{e(t)}</div></div>'
                    for n, t in lignes)
    return une_ligne(f'<div class="ob-alertes"><h3><span>{e(titre)}</span><span class="ob-nb">{len(lignes)}</span></h3>{corps}</div>')


def barre_progression(libelle, part, couleur="#2F4BDA", droite=""):
    """Barre fine colorée : ``part`` entre 0 et 1 ; ``droite`` : texte à droite (valeur ou pourcentage)."""
    p = 0 if part is None or (isinstance(part, float) and np.isnan(part)) else min(max(float(part), 0), 1)
    return une_ligne(f'<div class="ob-prog"><div class="ob-prog-tete"><span>{e(libelle)}</span><span>{e(droite)}</span></div>'
                     f'<div class="ob-prog-piste"><div class="ob-prog-barre" style="width:{p * 100:.1f}%;background:{couleur}"></div></div></div>')


def classement_sombre(lignes):
    """Cartes de classement sombres (type « Top routes ») : ``lignes`` = [(nom, tete_gauche, tete_droite, part 0-1, bas_gauche, bas_droite)]."""
    out = []
    for nom, tg, td, part, bg, bd in lignes:
        p = min(max(float(part), 0), 1) if part == part else 0
        out.append(f'<div class="ob-classement"><div class="ob-c-tete"><span>{e(tg)}</span><span>{e(td)}</span></div><div class="ob-c-nom">{e(nom)}</div>'
                   f'<div class="ob-prog-piste" style="background:rgba(255,255,255,.14)"><div class="ob-prog-barre" style="width:{p * 100:.1f}%;background:#22C58B"></div></div>'
                   f'<div class="ob-c-bas"><span>{e(bg)}</span><span>{e(bd)}</span></div></div>')
    return une_ligne("".join(out))


# ---------------------------------------------------------------- cartes de contenu
def carte(titre, corps, lecture=None, aide=None, sombre=False, pleine=False, sous_titre=None):
    """Carte blanche (ou sombre) avec titre, corps HTML et phrase « Lecture » en dessous."""
    cl = "ob-carte" + (" ob-sombre" if sombre else "") + (" ob-pleine" if pleine else "")
    st_ = f'<div class="ob-sous-titre">{e(sous_titre)}</div>' if sous_titre else ""
    lec = f'<div class="ob-lecture"><b>Lecture :</b> {e(lecture)}</div>' if lecture else ""
    return une_ligne(f'<div class="{cl}" title="{e(aide or "")}"><h3><span>{e(titre)}</span><span class="ob-menu">···</span></h3>{st_}{corps}{lec}</div>')


def carte_image(titre, png_base64, lecture=None, aide=None, sombre=False, pleine=False, sous_titre=None):
    """Carte de graphique : l'image PNG (base64) du graphique dans une carte."""
    return carte(titre, f'<img class="ob-graphique" src="data:image/png;base64,{png_base64}" alt="{e(titre)}">', lecture, aide, sombre, pleine, sous_titre)


def grille(elements, colonnes=2):
    """Place des éléments HTML dans une grille de ``colonnes`` colonnes."""
    return une_ligne(f'<div class="ob-grille ob-g{colonnes}">{"".join(elements)}</div>')


def titre_section(texte):
    return f'<div class="ob-section-titre">{e(texte)}</div>'


def en_tete(titre, sous_titre="", n_commandes=None, initiales="MA"):
    """En-tête de page : titre et sous-titre à gauche ; puce de résumé, cloche (point vert), réglages et avatar à droite."""
    puce = f'<span class="ob-puce"><b>{e(n_commandes)}</b> commandes</span>' if n_commandes else ""
    return une_ligne(f'<div class="ob-header"><div><h1>{e(titre)}</h1><div class="ob-sous">{e(sous_titre)}</div></div>'
                     f'<div class="ob-header-droite">{puce}<div class="ob-icone-ronde"><img src="{icone_uri("cloche", "#475569")}" alt=""><i></i></div>'
                     f'<div class="ob-icone-ronde"><img src="{icone_uri("reglages", "#475569")}" alt=""></div><div class="ob-avatar">{e(initiales)}</div></div></div>')


def resume(texte):
    return f'<div class="ob-resume">{e(texte)}</div>'


def logo():
    return une_ligne(f'<div class="ob-logo"><img src="{logo_uri()}" alt=""><b>Olist BI</b></div>')


def nav_titre(texte):
    return f'<div class="ob-nav-titre">{e(texte)}</div>'


def md_html(texte):
    """Mini-convertisseur markdown -> HTML (paragraphes, listes à puces ou numérotées, **gras**, `code`). Le texte est échappé d'abord."""
    blocs, liste, ordonnee = [], [], False

    def inline(s):
        s = e(s)
        s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
        return re.sub(r"`(.+?)`", r"<code>\1</code>", s)

    def vider():
        nonlocal liste
        if liste:
            tag = "ol" if ordonnee else "ul"
            blocs.append(f"<{tag}>" + "".join(f"<li>{inline(x)}</li>" for x in liste) + f"</{tag}>")
            liste = []

    for ligne in str(texte).split("\n"):
        s = ligne.strip()
        if not s:
            vider()
            continue
        m_p = re.match(r"^[-*] (.*)", s)
        m_o = re.match(r"^\d+[.)] (.*)", s)
        if m_p or m_o:
            if liste and ordonnee != bool(m_o):
                vider()
            ordonnee = bool(m_o)
            liste.append((m_p or m_o).group(1))
        else:
            vider()
            blocs.append(f"<p>{inline(s)}</p>")
    vider()
    return "".join(blocs)


def carte_texte(titre, texte, sombre=False):
    return carte(titre, f'<div class="ob-texte">{md_html(texte)}</div>', sombre=sombre)


# ---------------------------------------------------------------- tableaux
_COULEURS_STATUT = {"vert": ("champions", "fidèles", "livré", "livrée", "delivered", "ok", "oui"), "orange": ("à risque", "en cours", "shipped", "nouveaux", "processing", "approved", "invoiced"),
                    "rouge": ("perdus", "retard", "canceled", "unavailable", "annulée", "annulées", "indisponibles", "non"), }
COLONNES_BADGE = ("segment", "statut", "cas", "état de la commande", "contrôle ok")


def couleur_badge(valeur):
    v = str(valeur).strip().lower()
    for c, mots in _COULEURS_STATUT.items():
        if any(v == m or v.startswith(m) for m in mots):
            return c
    return "gris"


def _cellule(v):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "–"
    if isinstance(v, (int, np.integer)) and not isinstance(v, bool):
        return fm.nombre(v)
    if isinstance(v, (float, np.floating)):
        r = round(float(v), 2)
        return fm.nombre(r, 0) if r == int(r) and abs(r) >= 1 else fm.nombre(r, 2).rstrip("0").rstrip(",") if abs(r) < 1000 else fm.nombre(r, 0)
    if isinstance(v, pd.Timestamp):
        return v.strftime("%d/%m/%Y")
    return str(v)


def tableau_style(df, max_lignes=200, badges=COLONNES_BADGE, pastille=False):
    """Tableau HTML propre : en-têtes en petites majuscules, nombres alignés à droite, badges de statut, pastille (initiales) sur la première colonne si demandé.

    Au plus ``max_lignes`` lignes sont affichées (le reste est signalé : l'export CSV contient tout).
    """
    if df is None or not len(df.columns):
        return ""
    d = df.head(max_lignes)
    num = [pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c]) for c in df.columns]
    tete = "".join(f'<th class="{"num" if n else ""}">{e(c)}</th>' for c, n in zip(df.columns, num))
    palette = ["#3B4EE8", "#22C58B", "#F59E0B", "#8B5CF6", "#38BDF8", "#EF4444"]
    lignes = []
    for i, (_, r) in enumerate(d.iterrows()):
        cases = []
        for j, (c, n) in enumerate(zip(df.columns, num)):
            v = r[c]
            txt = _cellule(v)
            if str(c).lower() in badges and not n:
                cont = badge_statut(txt, couleur_badge(txt))
            else:
                cont = e(txt)
            if pastille and j == 0:
                cont = f'<span class="ob-pastille-ligne" style="background:{palette[i % len(palette)]}">{e(str(v)[:2].upper())}</span>{cont}'
            cases.append(f'<td class="{"num" if n else ""}">{cont}</td>')
        lignes.append("<tr>" + "".join(cases) + "</tr>")
    note = f'<div class="ob-note-bas">{len(d)} lignes affichées sur {len(df)} ; l\'export CSV contient toutes les lignes.</div>' if len(df) > len(d) else ""
    return une_ligne(f'<div class="ob-tableau-zone"><table class="ob-tableau"><thead><tr>{tete}</tr></thead><tbody>{"".join(lignes)}</tbody></table></div>{note}')
