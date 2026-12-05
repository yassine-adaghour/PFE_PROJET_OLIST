"""Composants d'affichage du tableau de bord (Streamlit) : navigation, en-tête, barre de filtres en pilules, cartes KPI, graphiques, alertes, tableaux.

Ce fichier ne calcule rien : il met en forme le contenu produit par ``src/app/donnees_app.py`` (contrat décrit en tête de ce module).
Deux étages :
- ``elements_page(nom, page)`` : fonction PURE (sans Streamlit) qui transforme le contenu d'une page en éléments prêts à afficher
  (HTML des cartes, tableaux, exports). Elle est mise en cache par ``app/main.py`` : changer d'onglet ne refait pas les graphiques ;
- ``afficher_page(st, nom, page)`` : émet ces éléments avec Streamlit (st.markdown HTML, st.tabs, st.download_button).
Le style (couleurs, CSS) est dans ``src/app/theme.py`` ; les briques HTML (carte_kpi, carte_hero, bandeau_kpi, carte_alerte, barre_progression,
badge_delta, tableau_style) sont dans ``src/app/composants_html.py``. Tout appel Streamlit récent est protégé (``try/except TypeError``).
"""
import io
import re
import sys
import zipfile
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import graphiques  # noqa: E402

from src.app import composants_html as ch  # noqa: E402
from src.app import donnees_app as da  # noqa: E402
from src.app import formats as fm  # noqa: E402
from src.app import socle, theme  # noqa: E402

RACCOURCIS = ["Personnalisée", "Toute la période", "12 derniers mois", "9 derniers mois", "6 derniers mois", "3 derniers mois"]
GROUPES_MENU = (("Navigation", ("Accueil",)), ("Analyses", ("Manager", "Logisticien", "Analyste")), ("Outils", ("Qualité",)))
LIBELLES_MENU = {"Accueil": "Accueil", "Manager": "Manager", "Logisticien": "Logisticien", "Analyste": "Analyste", "Qualité": "Qualité des données"}
ICONES_MENU = {"Accueil": ":material/dashboard:", "Manager": ":material/payments:", "Logisticien": ":material/local_shipping:", "Analyste": ":material/query_stats:", "Qualité": ":material/verified:"}
TITRES = {"Accueil": "Accueil", "Manager": "Vue Manager", "Logisticien": "Vue Logisticien", "Analyste": "Vue Analyste", "Qualité": "Qualité des données"}
PAGES_PLEINES = ("prevision", "heatmap", "schema_donnees", "schema_pipeline")
FILTRES_WIDGETS = ("debut", "fin", "etat", "categorie", "paiement", "statut")


def periode_raccourci(mois, nom):
    """(début, fin) pour un raccourci de période (« 6 derniers mois » = les 6 derniers mois de la liste). Retourne None pour « Personnalisée »."""
    if nom == "Toute la période":
        return mois[0], mois[-1]
    if nom.endswith("derniers mois"):
        n = int(nom.split()[0])
        return mois[max(0, len(mois) - n)], mois[-1]
    return None


def reinitialiser(ss):
    """Remet tous les filtres à leur valeur par défaut (copie mémorisée et widgets)."""
    defauts = socle.filtres_defaut()
    ss.setdefault("filtres", dict(defauts)).update(defauts)
    for c in FILTRES_WIDGETS:
        ss[f"w_{c}"] = defauts[c]
    ss["w_raccourci"] = RACCOURCIS[0]


# ---------------------------------------------------------------- navigation et en-tête
def injecter_css(st):
    st.markdown(theme.css(), unsafe_allow_html=True)


def _aller(ss, page):
    ss["page"] = page


def navigation(st):
    """Barre latérale : logo, menu groupé (Navigation, Analyses, Outils) avec pilule bleue sur la page active, bouton de réinitialisation et version.

    Une seule navigation (pas de dossier ``pages/``). La page courante est mémorisée dans ``st.session_state["page"]``. Retourne le nom de la page."""
    ss = st.session_state
    if ss.get("page") not in da.PAGES:
        ss["page"] = "Accueil"
    side = st.sidebar
    side.markdown(ch.logo(), unsafe_allow_html=True)
    for groupe, pages in GROUPES_MENU:
        side.markdown(ch.nav_titre(groupe), unsafe_allow_html=True)
        for p in pages:
            args = dict(key=f"nav_{p}", on_click=_aller, args=(ss, p), use_container_width=True)
            actif = "primary" if p == ss["page"] else "secondary"
            try:
                side.button(LIBELLES_MENU[p], type=actif, icon=ICONES_MENU[p], **args)
            except TypeError:
                side.button(LIBELLES_MENU[p], **args)
    side.markdown(ch.nav_titre("Filtres"), unsafe_allow_html=True)
    side.button("Réinitialiser les filtres", key="btn_reinit", on_click=reinitialiser, args=(ss,), use_container_width=True)
    side.markdown(f'<div class="ob-version">Olist BI · {theme.VERSION}<br>Données 2016-2018</div>', unsafe_allow_html=True)
    return ss["page"]


def _sous_titre(nom, page):
    f = (page.get("resume_filtres") or "")
    m = re.search(r"période (\d{4}-\d{2}) à (\d{4}-\d{2})", f)
    n = re.search(r"([\d  ]+) commandes concernées", f)
    base = page.get("question") or ""
    return base, (n.group(1).strip() if n else None), (f"{m.group(1)} → {m.group(2)}" if m else None)


def en_tete(st, nom, page):
    base, n, periode = _sous_titre(nom, page)
    sous = base + (f"  ·  Période : {periode}" if periode else "")
    st.markdown(ch.en_tete(TITRES.get(nom, nom), sous, n_commandes=n), unsafe_allow_html=True)


# ---------------------------------------------------------------- filtres (barre horizontale en pilules)
def barre_filtres(st, nom, t):
    """Barre de filtres en pilules sous l'en-tête. Les filtres communs sont mémorisés dans st.session_state["filtres"] et conservés d'une page à l'autre.

    Retourne les arguments de ``construire_page``. Manager : période, État, catégorie, moyen de paiement, statut. Logisticien : sans statut.
    Analyste : période, État, et les réglages des paires (paniers minimum, IC). Accueil et Qualité : aucun filtre.
    """
    if nom not in da.PAGES_AVEC_FILTRES:
        return {}
    ss = st.session_state
    stock = ss.setdefault("filtres", socle.filtres_defaut())
    mois = da.mois_disponibles(t)
    listes = {"etat": da.etats_disponibles(t), "categorie": da.categories_disponibles(t), "paiement": da.paiements_disponibles(t), "statut": da.statuts_disponibles(t)}
    defauts = socle.filtres_defaut()

    def valide(cle):
        options = mois if cle in ("debut", "fin") else listes[cle]
        return stock.get(cle) if stock.get(cle) in options else defauts[cle]

    def init(cle_widget, cle):
        # les widgets disparaissent de session_state quand une page ne les affiche pas : on les recrée depuis la copie mémorisée
        if cle_widget not in ss:
            ss[cle_widget] = valide(cle)

    def appliquer_raccourci():
        p = periode_raccourci(mois, ss.get("w_raccourci", RACCOURCIS[0]))
        if p:
            ss["w_debut"], ss["w_fin"] = p

    if "w_raccourci" not in ss:
        ss["w_raccourci"] = RACCOURCIS[0]
    init("w_debut", "debut")
    init("w_fin", "fin")
    init("w_etat", "etat")
    avec_pm = nom in ("Manager", "Logisticien")
    if avec_pm:
        init("w_categorie", "categorie")
        init("w_paiement", "paiement")
    if nom == "Manager":
        init("w_statut", "statut")
    st.markdown('<div class="ob-filtres-titre">Filtres</div>', unsafe_allow_html=True)
    larg = [1.15, 0.9, 0.9, 1.0] + ([1.3, 1.1] if avec_pm else []) + ([1.1] if nom == "Manager" else [])
    cols = st.columns(larg)
    cols[0].selectbox("Raccourci de période", RACCOURCIS, key="w_raccourci", on_change=appliquer_raccourci)
    debut = cols[1].selectbox("Du mois", mois, key="w_debut")
    fin = cols[2].selectbox("Au mois", mois, key="w_fin")
    if debut > fin:
        st.warning("Le mois de début est après le mois de fin : les deux sont inversés.")
        debut, fin = fin, debut
    stock["debut"], stock["fin"] = debut, fin
    stock["etat"] = cols[3].selectbox("État du client", listes["etat"], key="w_etat", format_func=lambda c: c if c == socle.TOUS else socle.nom_etat(c))
    out = {"debut": debut, "fin": fin, "etat": stock["etat"]}
    if avec_pm:
        stock["categorie"] = cols[4].selectbox("Catégorie de produit", listes["categorie"], key="w_categorie")
        stock["paiement"] = cols[5].selectbox("Moyen de paiement", listes["paiement"], key="w_paiement")
        out.update(categorie=stock["categorie"], paiement=stock["paiement"])
    if nom == "Manager":
        stock["statut"] = cols[6].selectbox("Statut de commande", listes["statut"], key="w_statut")
        out["statut"] = stock["statut"]
    if nom == "Analyste":
        with st.expander("Réglages de l'analyse des paniers"):
            out["n_min"] = st.slider("Paniers minimum par paire", 10, 50, 10)
            out["seulement_ic"] = bool(st.checkbox("Seulement les paires dont l'IC 95 % du lift est au-dessus de 1", True))
    return out


def zip_exports(page):
    """Archive ZIP (octets) de tous les tableaux et exports CSV d'une page (bouton « Exporter » de l'en-tête). None s'il n'y a rien à exporter."""
    fichiers = {}
    for t in page.get("tables", []):
        fichiers[fm.nom_fichier(t[0])] = t[1]
    for libelle, df, fichier, _ in page.get("exports", []):
        fichiers[fichier] = df
    if not fichiers:
        return None
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as z:
        for nom, df in fichiers.items():
            z.writestr(nom, fm.csv_bytes(df))
    return tampon.getvalue()


# ---------------------------------------------------------------- construction des éléments (pure)
_ICONES_KPI = (("ca", "euro"), ("chiffre", "euro"), ("panier", "sac"), ("récurrent", "repeter"), ("client", "clients"), ("annul", "croix"), ("indisponible", "croix"), ("vendeur", "magasin"),
               ("note", "etoile"), ("retard", "horloge"), ("délai", "horloge"), ("expédition", "colis"), ("livr", "camion"), ("commande", "colis"), ("frais", "pourcent"), ("écart", "tendance"),
               ("table", "base"), ("ligne", "base"), ("manquant", "alerte"), ("doublon", "alerte"), ("contrôle", "bouclier"))
_COULEURS_KPI = ("bleu", "vert", "orange", "violet", "rouge", "cyan")


def icone_kpi(libelle):
    """Nom de l'icône d'un KPI d'après son libellé."""
    l = libelle.lower()
    for mot, ic in _ICONES_KPI:
        if (re.search(r"\b" + re.escape(mot) + r"\b", l) if len(mot) <= 2 else mot in l):
            return ic
    return "barres"


def _html_kpis(nom, page):
    """KPI : hero + cartes (Manager), bandeau + cartes (Logisticien, Qualité), cartes blanches (autres). Regroupés par thème."""
    extras = page.get("kpi_extras", {})
    sans_delta = not extras                       # Accueil, Qualité : pas de notion de variation -> aucun badge « n/a »
    dl = (lambda e: False) if sans_delta else (lambda e: e.get("delta"))
    themes = page.get("kpi_themes") or [("", page["kpis"])]
    out, k = [], 0
    for ith, (theme_nom, kpis) in enumerate(themes):
        if not kpis:
            continue
        if theme_nom and len(themes) > 1:
            out.append(ch.titre_section(theme_nom))
        cartes, bande = [], False
        premier = kpis
        if ith == 0 and nom in ("Logisticien", "Qualité") and len(kpis) >= 3:
            band = kpis[:4]
            out.append(ch.bandeau_kpi([(lib, val, aide, dl(extras.get(lib, {})), extras.get(lib, {}).get("inverse", False)) for lib, val, aide in band]))
            premier, bande = kpis[4:], True
        for j, (lib, val, aide) in enumerate(premier):
            e = extras.get(lib, {})
            if ith == 0 and j == 0 and nom == "Manager":
                cartes.append(ch.carte_hero(lib, val, aide, dl(e), e.get("inverse", False), icone_kpi(lib), note=page.get("comparaison") or ""))
            else:
                cartes.append(ch.carte_kpi(lib, val, aide, dl(e), e.get("inverse", False), icone_kpi(lib), _COULEURS_KPI[k % len(_COULEURS_KPI)], e.get("serie")))
            k += 1
        if cartes:
            out.append(ch.grille(cartes, 4 if bande else (3 if len(cartes) == 5 else min(len(cartes), 4))))
    if page.get("comparaison") and nom != "Manager":
        out.append(f'<div class="ob-question">{ch.e(page["comparaison"])}</div>')
    return "".join(out)


def _niveau(texte):
    t = texte.lower()
    if re.search(r"retard|baisse|chute|recul|dégrad|faible|risque|anormal|manqu|incompl|moins bien|écart défavorable", t):
        return "alerte"
    return "info"


def _html_alertes(page):
    cartes = []
    if page.get("constats"):
        cartes.append(ch.carte_alerte("Points clés", [(_niveau(x), x) for x in page["constats"]]))
    if page.get("recommandations"):
        cartes.append(ch.carte_alerte("Recommandations", [("succes", x) for x in page["recommandations"]]))
    return ch.grille(cartes, 2 if len(cartes) == 2 else 1) if cartes else ""


def _sections(page):
    ordre = list(page.get("sections") or [])
    for g in page["graphiques"]:
        s = g.get("section", "Général")
        if s not in ordre:
            ordre.append(s)
    for t in page["tables"]:
        s = t[2] if len(t) > 2 else "Général"
        if s not in ordre:
            ordre.append(s)
    for b in page.get("blocs", []):
        if b["section"] not in ordre:
            ordre.append(b["section"])
    return ordre


def _carte_graphique(g, sombre):
    g2 = dict(g, sombre=True) if sombre else g
    sous = g.get("unite") and f"Unité : {g['unite']}" or None
    pleine = g["type"] in PAGES_PLEINES or sombre
    return ch.carte_image(g["titre"], graphiques.png_base64(g2, largeur=10.0 if pleine else 7.2), lecture=g.get("lecture"), aide=g.get("definition"), sombre=sombre, pleine=pleine, sous_titre=sous)


def _complements(nom, page, section):
    """Cartes complémentaires construites depuis les mêmes données : barres de complétude par table (Qualité), classement sombre des 3 premiers vendeurs (Manager)."""
    out = []
    if nom == "Qualité" and section == "Volumétrie":
        for t in page["tables"]:
            df = t[1]
            if "table" in df.columns and "valeurs manquantes (%)" in df.columns and len(df):
                barres = "".join(ch.barre_progression(r["table"], 1 - float(r["valeurs manquantes (%)"]) / 100, "#22C58B" if r["valeurs manquantes (%)"] < 1 else ("#F59E0B" if r["valeurs manquantes (%)"] < 10 else "#EF4444"),
                                                      f"{100 - float(r['valeurs manquantes (%)']):.1f} %".replace(".", ",")) for _, r in df.iterrows())
                out.append(("html", ch.carte("Complétude des tables", barres, lecture="Part des cellules renseignées (100 % moins les valeurs manquantes) ; vert : moins de 1 % manquant, orange : moins de 10 %, rouge : au-delà.", pleine=True)))
                break
    if nom == "Manager" and section == "Paiement et vendeurs":
        for g in page["graphiques"]:
            if g["titre"].startswith("10 premiers vendeurs") and len(g["df"]):
                d = g["df"].iloc[:3, 0].astype(float)
                tot = float(g["df"].iloc[:, 0].sum()) or 1
                mx = float(d.max()) or 1
                lignes = [(f"Vendeur {i}", f"#{k + 1}", fm.nombre(v) + " R$", v / mx, f"{fm.pourcent(v / tot)} du CA des 10 premiers", "") for k, (i, v) in enumerate(d.items())]
                out.append(("html", ch.carte("Top 3 des vendeurs", ch.classement_sombre(lignes), lecture="Barre : CA relatif au premier vendeur ; l'identifiant est tronqué à 8 caractères.", pleine=True)))
                break
    return out


def _elements_section(nom, page, section, etat):
    """Éléments d'une section : encarts, graphiques en grille de 2 colonnes, tableaux, exports. ``etat['sombre']`` : la carte sombre n'est utilisée qu'une fois par page."""
    els, cartes = [], []
    for b in page.get("blocs", []):
        if b["section"] == section:
            if b.get("ouvert"):
                els.append(("html", ch.carte_texte(b["titre"], b["texte"])))
            else:
                els.append(("expander", b["titre"], b["texte"]))
    for g in page["graphiques"]:
        if g.get("section", "Général") == section:
            sombre = nom == "Logisticien" and g["type"] == "ligne" and not etat["sombre"]
            etat["sombre"] = etat["sombre"] or sombre
            cartes.append(_carte_graphique(g, sombre))
    if cartes:
        els.append(("html", ch.grille(cartes, 2)))
    els += _complements(nom, page, section)
    for i, t in enumerate(page["tables"]):
        if (t[2] if len(t) > 2 else "Général") == section:
            els.append(("tableau", t[0], t[1], f"{nom}_t{i}"))
    for i, (libelle, df, fichier, sec) in enumerate(page.get("exports", [])):
        if sec == section:
            els.append(("export", libelle, df, fichier, f"{nom}_e{i}"))
    return els


def elements_page(nom, page):
    """Contenu d'une page prêt à afficher (voir le contrat en tête de module). Fonction pure : aucun appel à Streamlit.

    Retourne un dict : entete (page), vide (bool), avertissements, kpis (HTML), alertes (HTML), limites (liste), sections [(nom, [éléments])], export (octets ZIP ou None).
    Éléments : ("html", texte), ("expander", titre, markdown), ("tableau", titre, df, clé), ("export", libellé, df, fichier, clé).
    """
    res = {"page": page, "vide": bool(page.get("vide")), "avertissements": list(page.get("avertissements", [])), "kpis": "", "alertes": "", "limites": [], "sections": [], "export": None}
    res["resume"] = page.get("resume_filtres") or ""
    if res["vide"]:
        return res
    res["kpis"] = _html_kpis(nom, page)
    res["alertes"] = _html_alertes(page)
    res["limites"] = res["avertissements"]
    etat = {"sombre": False}
    secs = _sections(page)
    res["sections"] = [(s, _elements_section(nom, page, s, etat)) for s in (secs or ["Général"])]
    res["export"] = zip_exports(page)
    return res


# ---------------------------------------------------------------- affichage Streamlit
def _bouton_export(st, nom, res):
    if res.get("export"):
        try:
            st.download_button("Exporter", data=res["export"], file_name=f"olist_{nom.lower()}.zip", mime="application/zip", key=f"export_{nom}", type="primary", icon=":material/download:")
        except TypeError:
            st.download_button("Exporter", data=res["export"], file_name=f"olist_{nom.lower()}.zip", mime="application/zip", key=f"export_{nom}")


def _afficher_element(st, el):
    kind = el[0]
    if kind == "html":
        st.markdown(el[1], unsafe_allow_html=True)
    elif kind == "expander":
        with st.expander(el[1]):
            st.markdown(el[2])
    elif kind == "tableau":
        _, titre, df, cle = el
        st.markdown(ch.carte(titre, ch.tableau_style(df), pleine=True), unsafe_allow_html=True)
        st.download_button("Exporter en CSV", data=fm.csv_bytes(df), file_name=fm.nom_fichier(titre), mime="text/csv", key=cle)
    elif kind == "export":
        _, libelle, df, fichier, cle = el
        st.download_button(libelle, data=fm.csv_bytes(df), file_name=fichier, mime="text/csv", key=cle)


def afficher_page(st, nom, page, elements=None):
    """Affiche une page : en-tête, résumé des filtres, bouton Exporter, KPI, points clés et recommandations (carte sombre), limites, sections en onglets.

    ``elements`` : résultat (éventuellement en cache) de ``elements_page`` ; calculé ici s'il n'est pas fourni."""
    res = elements if elements is not None else elements_page(nom, page)
    en_tete(st, nom, page)
    if res["resume"]:
        st.markdown(ch.resume(res["resume"]), unsafe_allow_html=True)
    if res["vide"]:
        for m in res["avertissements"]:
            st.warning(m)
        return
    _bouton_export(st, nom, res)
    st.markdown(res["kpis"], unsafe_allow_html=True)
    if res["alertes"]:
        st.markdown(res["alertes"], unsafe_allow_html=True)
    if res["limites"]:
        with st.expander(f"Limites et points d'attention ({len(res['limites'])})", expanded=len(res["limites"]) <= 3):
            for m in res["limites"]:
                st.warning(m)
    sections = res["sections"]
    if len(sections) > 1:
        for onglet, (nom_s, els) in zip(st.tabs([s for s, _ in sections]), sections):
            with onglet:
                for el in els:
                    _afficher_element(st, el)
    else:
        for el in sections[0][1] if sections else []:
            _afficher_element(st, el)
