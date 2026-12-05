"""Page Manager : « Comment se porte l'activité, d'où vient la croissance, et où agir en priorité ? » (cahier des charges M1 à M7).

Fonctions de calcul (testées sans Streamlit) puis ``page_manager``, qui assemble le contenu de la page (voir ``donnees_app``).
Toutes les valeurs affichées sont calculées depuis les données filtrées ; les limites connues (mois incomplets, échantillon faible)
sont écrites dans la page.

Définitions (glossaire dans ``glossaire.py``) :
- chiffre d'affaires (CA) : somme du prix des articles (hors transport) des commandes livrées, par date d'achat ;
- panier moyen : CA / nombre de commandes livrées qui ont au moins un article ;
- clients récurrents : part des clients (customer_unique_id) ayant au moins 2 commandes livrées dans la période choisie ;
- taux d'annulation : commandes « canceled » ou « unavailable » / toutes les commandes de la sélection.
"""
import numpy as np
import pandas as pd

from src.app import formats as fm
from src.app import socle
from src.app.socle import TOUS
from src.kpi import logistics as lg

MIN_AVIS = 100                  # nombre minimal d'avis pour classer une catégorie ou un État par note
MIN_COMMANDES_CONSTATS = 300    # en dessous, aucun constat ni recommandation (échantillon trop petit)


# ---------------------------------------------------------------- indicateurs
def kpis_selection(sel):
    """Indicateurs d'une sélection (dict). Valeurs manquantes : NaN."""
    c, l = sel.commandes, socle.livrees(sel)
    liv = c[c["order_status"] == "delivered"]
    ca = float(l["price"].sum())
    n_art = int(l["order_id"].nunique())
    par_client = liv.groupby("customer_unique_id").size()
    return {
        "ca": ca,
        "commandes_livrees": int(len(liv)),
        "commandes_avec_articles": n_art,
        "panier_moyen": ca / n_art if n_art else float("nan"),
        "clients": int(len(par_client)),
        "taux_recurrents": float((par_client >= 2).mean()) if len(par_client) else float("nan"),
        "vendeurs_actifs": int(l["seller_id"].nunique()),
        "note_moyenne": float(liv["review_score"].mean()) if len(liv) else float("nan"),
        "taux_annulation": float(c["order_status"].isin(socle.STATUTS_NON_LIVRES).mean()) if len(c) else float("nan"),
        "commandes_total": int(len(c)),
    }


def kpi_manager(t, debut=socle.DEBUT, fin=socle.FIN, etat=TOUS, **autres):
    """Indicateurs du Manager pour une période et des filtres (compatibilité semaine 5 : mêmes clés, plus les nouveaux KPI)."""
    return kpis_selection(socle.selectionner(t, debut, fin, etat, **autres))


def serie_mensuelle(t, sel):
    """Un tableau par mois d'achat (tous les mois de la période, même vides) : CA, commandes, panier, clients, note, annulation, vendeurs."""
    f = sel.filtres
    mois = socle.liste_mois(f["debut"], f["fin"])
    c, l = sel.commandes, socle.livrees(sel)
    liv = c[c["order_status"] == "delivered"]
    mc = c["order_purchase_timestamp"].dt.strftime("%Y-%m")
    ml = l["order_purchase_timestamp"].dt.strftime("%Y-%m")
    ca = l.groupby(ml)["price"].sum()
    n_art = l.groupby(ml)["order_id"].nunique()
    d = pd.DataFrame(index=mois)
    d["ca"] = ca.reindex(mois).fillna(0.0)
    d["commandes"] = liv.groupby(liv["order_purchase_timestamp"].dt.strftime("%Y-%m")).size().reindex(mois).fillna(0).astype(int)
    d["panier_moyen"] = (ca / n_art).reindex(mois)
    d["clients"] = liv.groupby(liv["order_purchase_timestamp"].dt.strftime("%Y-%m"))["customer_unique_id"].nunique().reindex(mois).fillna(0).astype(int)
    d["note_moyenne"] = liv.groupby(liv["order_purchase_timestamp"].dt.strftime("%Y-%m"))["review_score"].mean().reindex(mois)
    d["avis"] = liv.groupby(liv["order_purchase_timestamp"].dt.strftime("%Y-%m"))["review_score"].count().reindex(mois).fillna(0).astype(int)
    d["taux_annulation"] = c["order_status"].isin(socle.STATUTS_NON_LIVRES).groupby(mc).mean().reindex(mois)
    d["vendeurs_actifs"] = l.groupby(ml)["seller_id"].nunique().reindex(mois).fillna(0).astype(int)
    e = socle.etat_des_mois(t)
    d["incomplet"] = [bool(e.loc[m, "incomplet"]) if m in e.index else True for m in mois]
    return d


def ca_mensuel(t, debut=socle.DEBUT, fin=socle.FIN, etat=TOUS, **autres):
    """CA livré par mois d'achat (DataFrame à une colonne « CA (R$) » ; seuls les mois avec des ventes)."""
    sel = socle.selectionner(t, debut, fin, etat, **autres)
    l = socle.livrees(sel)
    m = l.groupby(l["order_purchase_timestamp"].dt.strftime("%Y-%m"))["price"].sum().rename("CA (R$)")
    return m.to_frame()


def ca_par(t, colonne, debut=socle.DEBUT, fin=socle.FIN, etat=TOUS, n=10, **autres):
    """CA par catégorie (colonne='categorie') ou par État du client (colonne='customer_state'), les n premiers."""
    return _ca_par_sel(socle.selectionner(t, debut, fin, etat, **autres), colonne, n)


def _ca_par_sel(sel, colonne, n=10):
    l = socle.livrees(sel)
    g = l.groupby(colonne)["price"].sum().sort_values(ascending=False)
    top = g.head(n).to_frame("CA (R$)")
    top["part du CA"] = top["CA (R$)"] / g.sum() if g.sum() else float("nan")
    return top


def moyenne_mobile(serie, incomplet, fenetre=3):
    """Moyenne mobile sur ``fenetre`` mois consécutifs COMPLETS ; NaN pour les mois incomplets et pour le début de la série."""
    s = serie.where(~incomplet)
    return s.rolling(fenetre, min_periods=fenetre).mean()


def croissance_mensuelle(serie, incomplet):
    """Variation en % d'un mois sur le précédent, seulement si les DEUX mois sont complets (sinon NaN)."""
    ok = (~incomplet) & (~incomplet.shift(1, fill_value=True))
    return (serie.pct_change() * 100).where(ok)


def moyens_de_paiement(t, sel):
    """Par moyen de paiement : commandes livrées, part, panier moyen et nombre moyen d'échéances.

    Une commande payée avec deux moyens compte pour chacun d'eux (la somme des parts dépasse alors un peu 100 %).
    """
    l = socle.livrees(sel)
    par_cmd = l.groupby("order_id")["price"].sum().rename("ca")
    p = t["order_payments"]
    p = p[p["order_id"].isin(par_cmd.index)]
    d = p.groupby(["order_id", "payment_type"], as_index=False).agg(echeances=("payment_installments", "mean")).merge(par_cmd, on="order_id")
    g = d.groupby("payment_type").agg(commandes=("order_id", "nunique"), panier_moyen=("ca", "mean"), echeances_moyennes=("echeances", "mean"))
    g["part_commandes"] = g["commandes"] / max(len(par_cmd), 1)
    return g.sort_values("commandes", ascending=False)


def top_vendeurs(t, sel, n=10):
    """Les n premiers vendeurs par CA : État, CA, commandes, note moyenne, part du CA. Retourne (tableau, part du top n dans le CA total)."""
    l = socle.livrees(sel)
    if not len(l):
        return pd.DataFrame(columns=["seller_id", "seller_state", "CA (R$)", "commandes", "note moyenne", "part du CA"]), float("nan")
    g = l.groupby("seller_id").agg(**{"CA (R$)": ("price", "sum"), "commandes": ("order_id", "nunique"), "seller_state": ("seller_state", "first")})
    avis = socle.livrees(sel.commandes)[["order_id", "review_score"]]
    notes = l[["order_id", "seller_id"]].drop_duplicates().merge(avis, on="order_id", how="left").groupby("seller_id")["review_score"].mean().rename("note moyenne")
    g = g.join(notes).sort_values("CA (R$)", ascending=False)
    g["part du CA"] = g["CA (R$)"] / g["CA (R$)"].sum()
    top = g.head(n).reset_index()[["seller_id", "seller_state", "CA (R$)", "commandes", "note moyenne", "part du CA"]]
    return top, float(g["part du CA"].head(n).sum())


def notes_par_groupe(sel, colonne, min_avis=MIN_AVIS):
    """Note moyenne par catégorie (colonne='categorie') ou par État (colonne='customer_state') avec au moins ``min_avis`` avis.

    Une commande qui contient plusieurs catégories compte pour chacune ; le tableau est trié de la plus basse à la plus haute note.
    """
    c = socle.livrees(sel.commandes)[["order_id", "review_score", "customer_state"]].dropna(subset=["review_score"])
    if colonne == "categorie":
        k = sel.lignes[["order_id", "categorie"]].drop_duplicates().merge(c[["order_id", "review_score"]], on="order_id")
    else:
        k = c
    if colonne == "categorie":
        k = k[k["categorie"] != "unknown"]            # « unknown » n'est pas une catégorie sur laquelle on peut agir
    g = k.groupby(colonne)["review_score"].agg(avis="count", note_moyenne="mean", part_notes_1_2=lambda s: (s <= 2).mean())
    return g[g["avis"] >= min_avis].sort_values("note_moyenne")


def distribution_notes(sel):
    liv = socle.livrees(sel.commandes).dropna(subset=["review_score"])
    d = liv["review_score"].round().astype(int).value_counts().reindex([1, 2, 3, 4, 5]).fillna(0)
    return d, int(len(liv))


# ---------------------------------------------------------------- constats et recommandations
def generer_constats(s):
    """Constats et recommandations à partir d'une synthèse calculée (dict) ; fonction pure, testée avec des valeurs à la main.

    Clés lues (toutes optionnelles sauf n_commandes) : n_commandes, filtre_etat, delta_ca, raison_pas_de_delta, top_etat (code, part),
    top_categorie (nom, part), nb_categories_80, cat_croissance (nom, croissance, periode), cat_note_basse (nom, note, avis, note_generale),
    etat_lent (code, delai, delai_general), taux_recurrents, top10_vendeurs, taux_annulation.
    """
    n = s["n_commandes"]
    if n < MIN_COMMANDES_CONSTATS:
        return [f"Seulement {n} commande(s) correspondent aux filtres : trop peu pour tirer des constats fiables. Élargir la période ou retirer un filtre."], []
    constats, recos = [], []
    if s.get("delta_ca") is not None:
        sens = "progressé" if s["delta_ca"] >= 0 else "reculé"
        constats.append(f"Le CA a {sens} de {fm.nombre(abs(s['delta_ca']) * 100, 1, ' %')} par rapport à la période précédente de même durée.")
    elif s.get("raison_pas_de_delta"):
        constats.append(f"Pas de comparaison avec la période précédente : {s['raison_pas_de_delta']}.")
    if s.get("top_etat") and not s.get("filtre_etat"):
        code, part = s["top_etat"]
        constats.append(f"{socle.nom_etat(code)} pèse {fm.pourcent(part)} du CA : l'activité est très concentrée géographiquement.")
    if s.get("top_categorie"):
        nom, part = s["top_categorie"]
        extra = f" ; {s['nb_categories_80']} catégories suffisent pour atteindre 80 % du CA" if s.get("nb_categories_80") else ""
        constats.append(f"La catégorie « {nom} » fait {fm.pourcent(part)} du CA{extra}.")
    if s.get("cat_croissance"):
        nom, g, per = s["cat_croissance"]
        constats.append(f"La catégorie « {nom} » croît le plus vite : {fm.texte_variation(g, 0)} de CA entre la première et la seconde moitié de la période ({per}).")
    if s.get("taux_recurrents") is not None and not pd.isna(s["taux_recurrents"]):
        constats.append(f"Seuls {fm.pourcent(s['taux_recurrents'])} des clients ont commandé plus d'une fois dans la période : la fidélisation est le principal levier de croissance.")
    if s.get("top10_vendeurs") is not None and not pd.isna(s["top10_vendeurs"]):
        constats.append(f"Les 10 premiers vendeurs réalisent {fm.pourcent(s['top10_vendeurs'])} du CA.")
    if s.get("etat_lent"):
        code, d, dg = s["etat_lent"]
        recos.append(f"Renforcer la logistique dans l'État le plus lent, {socle.nom_etat(code)} : {fm.nombre(d, 1)} jours de délai moyen contre {fm.nombre(dg, 1)} dans l'ensemble.")
    if s.get("cat_note_basse"):
        nom, note, avis, gen = s["cat_note_basse"]
        recos.append(f"Travailler la catégorie la moins bien notée, « {nom} » : note {fm.nombre(note, 2)} sur {fm.nombre(avis)} avis, contre {fm.nombre(gen, 2)} en moyenne.")
    if s.get("taux_recurrents") is not None and not pd.isna(s["taux_recurrents"]) and s["taux_recurrents"] < 0.05:
        recos.append("Lancer une action de réachat (relance après la première livraison, offre sur une catégorie complémentaire) et mesurer son effet sur le taux de clients récurrents.")
    elif s.get("top10_vendeurs") is not None and not pd.isna(s["top10_vendeurs"]) and s["top10_vendeurs"] > 0.25:
        recos.append("Réduire la dépendance aux 10 premiers vendeurs : recruter des vendeurs dans les catégories à fort CA.")
    if s.get("taux_annulation") is not None and not pd.isna(s["taux_annulation"]) and s["taux_annulation"] > 0.02:
        recos.append(f"Analyser les annulations ({fm.pourcent(s['taux_annulation'])} des commandes) : rupture de stock (« unavailable ») ou abandon après paiement.")
    return constats, recos[:3]


def _croissance_categories(sel, eff):
    """Catégorie dont le CA progresse le plus entre la première et la seconde moitié de la période effective (6 mois complets minimum)."""
    mois = socle.liste_mois(*eff)
    if len(mois) < 6:
        return None
    moitie = len(mois) // 2
    m1, m2 = mois[:moitie], mois[-moitie:]
    l = socle.livrees(sel)
    ml = l["order_purchase_timestamp"].dt.strftime("%Y-%m")
    a = l[ml.isin(m1)].groupby("categorie")["price"].agg(["sum", "size"])
    b = l[ml.isin(m2)].groupby("categorie")["price"].agg(["sum", "size"])
    j = a.join(b, lsuffix="_1", rsuffix="_2", how="inner")
    j = j[(j["sum_1"] >= 0.01 * a["sum"].sum()) & (j["size_1"] >= 30) & (j["size_2"] >= 30)]
    if not len(j):
        return None
    g = (j["sum_2"] / j["sum_1"] - 1).sort_values(ascending=False)
    return g.index[0], float(g.iloc[0]), f"{m1[0]} à {m1[-1]} contre {m2[0]} à {m2[-1]}"


def synthese_manager(t, sel, cur, old, message):
    """Calcule la synthèse lue par ``generer_constats`` (pour les filtres actifs)."""
    f = sel.filtres
    s = {"n_commandes": int(len(sel.commandes)), "filtre_etat": f["etat"] != TOUS}
    if old is not None and old["ca"]:
        s["delta_ca"] = fm.variation(cur["ca"], old["ca"])
    else:
        s["raison_pas_de_delta"] = message
    etats = _ca_par_sel(sel, "customer_state", 1)
    if len(etats):
        s["top_etat"] = (etats.index[0], float(etats["part du CA"].iloc[0]))
    cats = _ca_par_sel(sel, "categorie", 500)
    if len(cats):
        s["top_categorie"] = (cats.index[0], float(cats["part du CA"].iloc[0]))
        s["nb_categories_80"] = int((cats["part du CA"].cumsum() < 0.8).sum() + 1)
    eff = socle.periode_effective(t, f["debut"], f["fin"])
    if eff:
        s["cat_croissance"] = _croissance_categories(sel, eff)
    k = kpis_selection(sel)
    s["taux_recurrents"], s["taux_annulation"] = k["taux_recurrents"], k["taux_annulation"]
    s["top10_vendeurs"] = top_vendeurs(t, sel)[1]
    nc = notes_par_groupe(sel, "categorie")
    if len(nc) and not pd.isna(k["note_moyenne"]):
        s["cat_note_basse"] = (nc.index[0], float(nc["note_moyenne"].iloc[0]), int(nc["avis"].iloc[0]), k["note_moyenne"])
    if f["etat"] == TOUS:
        o = socle.commandes_preparees(t, f["debut"], f["fin"])
        o = o[o["order_id"].isin(sel.commandes["order_id"])]
        pe = lg.par_etat(o, min_commandes=socle_min_etat())
        if len(pe):
            ind = lg.indicateurs(o)
            s["etat_lent"] = (pe["customer_state"].iloc[0], float(pe["delai_moyen"].iloc[0]), ind["delai_moyen_jours"])
    return s


def socle_min_etat():
    return lg.MIN_COMMANDES_ETAT


# ---------------------------------------------------------------- page
def _delta(nom, cur, old, mode):
    """(texte du delta, ...) pour un KPI ; mode : 'rel' (variation relative) , 'pts' (points de note), 'pp' (points de pourcentage)."""
    if old is None or cur is None or pd.isna(cur) or pd.isna(old):
        return None
    if mode == "rel":
        return fm.texte_variation(fm.variation(cur, old))
    if mode == "pts":
        return fm.texte_ecart(cur - old, 2, " pt")
    return fm.texte_ecart((cur - old) * 100, 1, " pp")


def page_manager(t, debut=socle.DEBUT, fin=socle.FIN, etat=TOUS, categorie=socle.TOUTES_CATEGORIES, paiement=socle.TOUS_PAIEMENTS, statut=socle.TOUS_STATUTS):
    sel = socle.selectionner(t, debut, fin, etat, categorie, paiement, statut)
    f = sel.filtres
    k = kpis_selection(sel)
    cur, old, message = socle.comparer(t, f, kpis_selection)
    ser = serie_mensuelle(t, sel)
    avert = []
    if k["commandes_total"] == 0:
        return {"kpis": [], "graphiques": [], "tables": [], "avertissements": ["Aucune commande ne correspond aux filtres choisis : modifier la période ou retirer un filtre."],
                "resume_filtres": socle.resume_filtres(f, 0), "vide": True, "constats": [], "recommandations": [], "kpi_extras": {}, "kpi_themes": [], "comparaison": ""}

    # KPI : (libellé, valeur, aide) + extras (delta, série, thème)
    defs = [  # (thème, libellé, clé, formateur, aide, mode du delta, inverse, clé de série)
        ("Ventes", "Chiffre d'affaires", "ca", lambda v: fm.monnaie(v), "Somme du prix des articles des commandes livrées, hors transport, par date d'achat.", "rel", False, "ca"),
        ("Ventes", "Commandes livrées", "commandes_livrees", lambda v: fm.nombre(v), "Commandes au statut « delivered ».", "rel", False, "commandes"),
        ("Ventes", "Panier moyen", "panier_moyen", lambda v: fm.nombre(v, 2, " R$"), "CA divisé par le nombre de commandes livrées qui ont au moins un article.", "rel", False, "panier_moyen"),
        ("Clients", "Clients distincts", "clients", lambda v: fm.nombre(v), "Clients uniques (customer_unique_id) ayant au moins une commande livrée.", "rel", False, "clients"),
        ("Clients", "Clients récurrents", "taux_recurrents", lambda v: fm.pourcent(v), "Part des clients uniques ayant au moins 2 commandes livrées dans la période choisie.", "pp", False, None),
        ("Clients", "Vendeurs actifs", "vendeurs_actifs", lambda v: fm.nombre(v), "Vendeurs (seller_id) ayant vendu au moins un article livré dans la période.", "rel", False, "vendeurs_actifs"),
        ("Qualité", "Note moyenne", "note_moyenne", lambda v: fm.nombre(v, 2, " / 5"), "Moyenne des notes (1 à 5) ; un seul avis par commande, le plus récent.", "pts", False, "note_moyenne"),
        ("Qualité", "Taux d'annulation", "taux_annulation", lambda v: fm.pourcent(v), "Commandes « canceled » ou « unavailable » divisées par toutes les commandes de la sélection.", "pp", True, "taux_annulation"),
    ]
    kpis, extras, themes = [], {}, {}
    for theme, lib, cle, fmt, aide, mode, inverse, cle_serie in defs:
        kpis.append((lib, fmt(k[cle]), aide))
        d = _delta(lib, cur[cle], old[cle], mode) if (cur is not None and old is not None) else None
        extras[lib] = {"delta": d, "inverse": inverse, "theme": theme,
                       "serie": [None if pd.isna(x) else float(x) for x in ser[cle_serie]] if cle_serie else None}
        themes.setdefault(theme, []).append(kpis[-1])
    prec, _ = socle.periode_precedente(t, f["debut"], f["fin"])
    eff = socle.periode_effective(t, f["debut"], f["fin"])
    if prec is not None and old is not None:
        comparaison = f"Variations : mois complets {eff[0]} à {eff[1]} comparés à {prec[0]} à {prec[1]} (même durée)."
    else:
        comparaison = f"Variations non disponibles : {message}."
    incomplets = [m for m, v in ser["incomplet"].items() if v]

    # graphiques
    g = []
    part_fmt = lambda v: fm.pourcent(v)
    ca = ser["ca"]
    mm3 = moyenne_mobile(ca, ser["incomplet"])
    df_ca = pd.DataFrame({"CA (R$)": ca, "Moyenne mobile 3 mois": mm3})
    complets = ser[~ser["incomplet"] & (ser["commandes"] > 0)]
    if len(complets):
        pic = complets["ca"].idxmax()
        lect = f"Le CA mensuel culmine en {pic} ({fm.monnaie_courte(complets.loc[pic, 'ca'])}) ; le dernier mois complet, {complets.index[-1]}, atteint {fm.monnaie_courte(complets['ca'].iloc[-1])}."
    else:
        lect = "Aucun mois complet dans la période : seules les valeurs brutes sont tracées."
    if incomplets:
        lect += " Les mois en pointillé sont incomplets : ils ne servent ni aux moyennes mobiles ni aux variations."
    g.append({"section": "Ventes", "titre": "CA mensuel et moyenne mobile sur 3 mois", "type": "ligne", "df": df_ca, "partiels": incomplets,
              "x_label": "Mois d'achat", "y_label": "CA (R$)", "unite": "R$", "lecture": lect,
              "definition": "CA = somme du prix des articles des commandes livrées (hors transport). Moyenne mobile : moyenne de 3 mois complets consécutifs."})
    cr = croissance_mensuelle(ca, ser["incomplet"])
    cr_ok = cr.dropna()
    if len(cr_ok):
        lect = (f"Croissance moyenne de {fm.nombre(cr_ok.mean(), 1, ' %')} par mois ; meilleur mois : {cr_ok.idxmax()} ({fm.texte_variation(cr_ok.max() / 100)}), "
                f"pire mois : {cr_ok.idxmin()} ({fm.texte_variation(cr_ok.min() / 100)}). Variation calculée uniquement entre deux mois complets.")
        g.append({"section": "Ventes", "titre": "Croissance mensuelle du CA", "type": "barres", "df": cr.to_frame("Croissance (%)"), "x_label": "Mois d'achat", "y_label": "Variation du CA vs mois précédent (%)",
                  "unite": "%", "lecture": lect, "definition": "(CA du mois - CA du mois précédent) / CA du mois précédent ; vide si l'un des deux mois est incomplet.", "signe": True})
    if (ser["commandes"] > 0).any():
        dd = ser[["commandes", "panier_moyen"]].rename(columns={"commandes": "Commandes livrées", "panier_moyen": "Panier moyen (R$)"})
        pm = ser.loc[~ser["incomplet"], "panier_moyen"].dropna()
        lect = (f"Le panier moyen reste entre {fm.nombre(pm.min(), 0)} et {fm.nombre(pm.max(), 0)} R$ (mois complets) : la croissance vient surtout du nombre de commandes, pas de la taille du panier."
                if len(pm) >= 3 and pm.max() / max(pm.min(), 1) < 1.5 else "Comparer le nombre de commandes (barres) et le panier moyen (ligne) pour voir si la croissance vient du volume ou du montant.")
        g.append({"section": "Ventes", "titre": "Commandes livrées et panier moyen par mois", "type": "double_axe", "df": dd, "partiels": incomplets,
                  "x_label": "Mois d'achat", "y_label": "Commandes livrées", "y2_label": "Panier moyen (R$)", "unite": "", "lecture": lect,
                  "definition": "Barres : commandes livrées (axe de gauche). Ligne : CA / commandes livrées avec articles (axe de droite)."})
    cats_all = _ca_par_sel(sel, "categorie", 10 ** 6)
    if len(cats_all) >= 2:
        top = cats_all.head(10)
        p = pd.DataFrame({"CA (R$)": top["CA (R$)"], "Part cumulée (%)": top["part du CA"].cumsum() * 100})
        n80 = int((cats_all["part du CA"].cumsum() < 0.8).sum() + 1)
        g.append({"section": "Ventes", "titre": "CA par catégorie de produit (10 premières) et courbe de Pareto", "type": "pareto", "df": p,
                  "x_label": "Catégorie (nom anglais)", "y_label": "CA (R$)", "y2_label": "Part cumulée du CA total (%)", "unite": "R$",
                  "lecture": f"Les 10 premières catégories (sur {len(cats_all)}) font {fm.pourcent(top['part du CA'].sum())} du CA ; {n80} catégories suffisent pour atteindre 80 %. « {top.index[0]} » est la première ({fm.pourcent(top['part du CA'].iloc[0])}).",
                  "definition": "Catégories issues de la table de traduction (anglais). Part cumulée = somme des parts des catégories classées par CA décroissant."})
    etats = _ca_par_sel(sel, "customer_state", 10)
    if len(etats) >= 2:
        e2 = etats.copy()
        e2.index = [socle.nom_etat(x) for x in e2.index]
        g.append({"section": "Ventes", "titre": "CA par État du client (10 premiers)", "type": "barres_h", "df": e2[["CA (R$)"]], "x_label": "CA (R$)", "y_label": "État du client", "unite": "R$",
                  "parts": e2["part du CA"].tolist(),
                  "lecture": f"{e2.index[0]} réalise {fm.pourcent(etats['part du CA'].iloc[0])} du CA ; les {len(etats)} premiers États en font {fm.pourcent(etats['part du CA'].sum())}.",
                  "definition": "État du client (customer_state), CA des commandes livrées. Entre parenthèses : le code de l'État."})
        tous = _ca_par_sel(sel, "customer_state", 30)
        g.append({"section": "Ventes", "titre": "Carte du CA par État du client", "type": "carte_bresil", "df": tous[["CA (R$)"]], "x_label": "Position approximative des États", "y_label": "CA (R$) par État", "legende_titre": "Part du CA par région", "unite": "R$",
                  "lecture": "Bulle proportionnelle au CA de l'État (positions approximatives des États) ; la légende donne la part du CA de chaque région.",
                  "definition": "Mêmes données que le graphique précédent, pour tous les États. Les régions sont les cinq régions administratives du Brésil."})
    pay = moyens_de_paiement(t, sel)
    if len(pay):
        dd = pay[["commandes", "panier_moyen"]].rename(columns={"commandes": "Commandes livrées", "panier_moyen": "Panier moyen (R$)"})
        g.append({"section": "Paiement et vendeurs", "titre": "Moyens de paiement : commandes et panier moyen", "type": "double_axe", "df": dd, "x_label": "Moyen de paiement", "y_label": "Commandes livrées",
                  "y2_label": "Panier moyen (R$)", "unite": "", "marqueurs": True,
                  "lecture": f"« {pay.index[0]} » concerne {fm.pourcent(pay['part_commandes'].iloc[0])} des commandes ; paiement en moyenne en {fm.nombre(pay['echeances_moyennes'].iloc[0], 1)} échéance(s). Les commandes payées avec plusieurs moyens comptent pour chacun.",
                  "definition": "payment_type de la table order_payments ; échéances = payment_installments."})
        if len(pay) >= 2:
            g.append({"section": "Paiement et vendeurs", "titre": "Répartition des commandes par moyen de paiement", "type": "donut", "df": pay[["commandes"]].rename(columns={"commandes": "Commandes livrées"}), "x_label": "Moyen de paiement", "y_label": "Part des commandes livrées (%)",
                      "centre_sous": "paiements", "unite": "",
                      "lecture": f"« {pay.index[0]} » représente {fm.pourcent(pay['part_commandes'].iloc[0])} des commandes (une commande payée avec plusieurs moyens compte pour chacun).",
                      "definition": "Nombre de commandes livrées par payment_type ; le centre indique le total de paiements comptés."})
    tv, part10 = top_vendeurs(t, sel)
    if len(tv):
        v = tv.copy()
        v["vendeur"] = v["seller_id"].str[:8]
        g.append({"section": "Paiement et vendeurs", "titre": "10 premiers vendeurs par CA", "type": "barres_h", "df": v.set_index("vendeur")[["CA (R$)"]], "x_label": "CA (R$)", "y_label": "Vendeur (8 premiers caractères de l'identifiant)", "unite": "R$",
                  "lecture": f"Les 10 premiers vendeurs font {fm.pourcent(part10)} du CA total : concentration {'forte' if part10 > 0.25 else 'modérée'}.",
                  "definition": "Concentration = CA des 10 premiers vendeurs / CA total des vendeurs de la sélection."})
    # satisfaction
    dist, n_avis = distribution_notes(sel)
    if n_avis:
        dn = (dist / n_avis * 100).to_frame("Part des commandes (%)")
        dn.index = [f"{i} ★" for i in dn.index]
        g.append({"section": "Satisfaction", "titre": "Distribution des notes (1 à 5 étoiles)", "type": "barres", "df": dn, "x_label": "Note", "y_label": "Part des commandes notées (%)", "unite": "%",
                  "lecture": f"{fm.nombre(dist[5] / n_avis * 100, 1, ' %')} des commandes notées reçoivent 5 étoiles et {fm.nombre((dist[1] + dist[2]) / n_avis * 100, 1, ' %')} reçoivent 1 ou 2 étoiles (sur {fm.nombre(n_avis)} avis).",
                  "definition": "Un seul avis par commande (le plus récent), commandes livrées de la sélection."})
        dm = ser[["note_moyenne"]].rename(columns={"note_moyenne": "Note moyenne"})
        nm = ser.loc[~ser["incomplet"], "note_moyenne"].dropna()
        lect = (f"La note moyenne mensuelle varie de {fm.nombre(nm.min(), 2)} ({nm.idxmin()}) à {fm.nombre(nm.max(), 2)} ({nm.idxmax()})." if len(nm) else "Pas assez de mois complets.")
        g.append({"section": "Satisfaction", "titre": "Évolution mensuelle de la note moyenne", "type": "ligne", "df": dm, "partiels": incomplets, "x_label": "Mois d'achat", "y_label": "Note moyenne (sur 5)",
                  "unite": "", "lecture": lect, "ylim": (3, 5), "definition": "Moyenne des notes des commandes livrées, par mois d'achat."})
    nc = notes_par_groupe(sel, "categorie")
    if len(nc) >= 2:
        b = nc.head(10)
        g.append({"section": "Satisfaction", "titre": f"Catégories les moins bien notées ({MIN_AVIS} avis minimum)", "type": "barres_h", "df": b[["note_moyenne"]].rename(columns={"note_moyenne": "Note moyenne"}), "x_label": "Note moyenne (sur 5)", "y_label": "Catégorie",
                  "unite": "", "xlim": (0, 5), "lecture": f"« {b.index[0]} » est la moins bien notée : {fm.nombre(b['note_moyenne'].iloc[0], 2)} sur {fm.nombre(b['avis'].iloc[0])} avis (note générale : {fm.nombre(k['note_moyenne'], 2)}).",
                  "definition": f"Catégories avec au moins {MIN_AVIS} avis ; une commande à plusieurs catégories compte pour chacune."})
    ne = notes_par_groupe(sel, "customer_state")
    if len(ne) >= 2 and f["etat"] == TOUS:
        b = ne.head(10)
        b.index = [socle.nom_etat(x) for x in b.index]
        g.append({"section": "Satisfaction", "titre": f"États les moins bien notés ({MIN_AVIS} avis minimum)", "type": "barres_h", "df": b[["note_moyenne"]].rename(columns={"note_moyenne": "Note moyenne"}), "x_label": "Note moyenne (sur 5)", "y_label": "État du client",
                  "unite": "", "xlim": (0, 5), "lecture": f"{b.index[0]} est l'État le moins bien noté ({fm.nombre(b['note_moyenne'].iloc[0], 2)}). Voir la page Logisticien pour le lien avec les retards.",
                  "definition": f"États avec au moins {MIN_AVIS} avis."})
    o = socle.commandes_preparees(t, f["debut"], f["fin"])
    o = o[o["order_id"].isin(sel.commandes["order_id"])]
    nr = lg.note_selon_retard(o) if len(o) else pd.DataFrame()
    if len(nr) and nr["avis"].sum() > 0 and nr["note_moyenne"].notna().sum() >= 2:
        dr = nr.set_index("tranche")[["note_moyenne"]].rename(columns={"note_moyenne": "Note moyenne"})
        a, bb = nr.iloc[0]["note_moyenne"], nr.iloc[-1]["note_moyenne"]
        g.append({"section": "Satisfaction", "titre": "Note moyenne selon le retard de livraison", "type": "barres", "df": dr, "x_label": "Retard de livraison", "y_label": "Note moyenne (sur 5)", "unite": "", "ylim": (0, 5),
                  "lecture": f"Livrée à l'heure : {fm.nombre(a, 2)} ; plus de 7 jours de retard : {fm.nombre(bb, 2)}. Association, pas cause démontrée (détail dans la page Logisticien).",
                  "definition": "Retard = date de livraison - date estimée ; commandes livrées avec date de livraison."})

    # tableaux
    cats = cats_all.reset_index().rename(columns={"categorie": "catégorie"})
    nbc = socle.livrees(sel).groupby("categorie")["order_id"].nunique()
    tab = pd.DataFrame({"catégorie": cats["catégorie"], "CA (R$)": cats["CA (R$)"].round(2), "part du CA (%)": (cats["part du CA"] * 100).round(2),
                        "commandes": cats["catégorie"].map(nbc).astype(int)})
    tables = [("Détail par catégorie", tab, "Ventes")]
    if len(tv):
        tv2 = tv.copy()
        tv2["note moyenne"] = tv2["note moyenne"].round(2)
        tv2["CA (R$)"] = tv2["CA (R$)"].round(2)
        tv2["part du CA"] = (tv2["part du CA"] * 100).round(2)
        tables.append(("10 premiers vendeurs", tv2.rename(columns={"seller_id": "vendeur", "seller_state": "État du vendeur", "part du CA": "part du CA (%)"}), "Paiement et vendeurs"))
    if len(pay):
        pp = pay.reset_index().rename(columns={"payment_type": "moyen de paiement", "commandes": "commandes livrées", "panier_moyen": "panier moyen (R$)", "echeances_moyennes": "échéances moyennes", "part_commandes": "part des commandes (%)"})
        pp["panier moyen (R$)"], pp["échéances moyennes"], pp["part des commandes (%)"] = pp["panier moyen (R$)"].round(2), pp["échéances moyennes"].round(2), (pp["part des commandes (%)"] * 100).round(1)
        tables.append(("Moyens de paiement", pp, "Paiement et vendeurs"))
    if len(nc):
        nn = nc.reset_index().rename(columns={"categorie": "catégorie", "note_moyenne": "note moyenne", "part_notes_1_2": "part des notes 1-2 (%)"})
        nn["note moyenne"], nn["part des notes 1-2 (%)"] = nn["note moyenne"].round(2), (nn["part des notes 1-2 (%)"] * 100).round(1)
        tables.append(("Satisfaction par catégorie", nn, "Satisfaction"))

    avert.append("Le CA est la somme du prix des articles des commandes livrées (hors transport), par date d'achat.")
    if f["categorie"] != socle.TOUTES_CATEGORIES:
        avert.append(f"Avec le filtre catégorie, le CA et le panier ne comptent que les articles de « {f['categorie']} » ; les clients, les notes et les annulations concernent les commandes qui contiennent cette catégorie.")
    if incomplets:
        avert.append("Mois incomplet(s) détecté(s) automatiquement dans la période : " + ", ".join(incomplets) + ". Ils sont tracés en pointillé et exclus des moyennes mobiles, des variations et de la croissance.")
    if k["commandes_total"] < MIN_COMMANDES_CONSTATS:
        avert.append(f"Échantillon faible : {k['commandes_total']} commande(s) seulement ; lire les chiffres avec prudence.")
    if f["statut"] not in (socle.TOUS_STATUTS, "delivered"):
        avert.append(f"Statut « {f['statut']} » : les indicateurs de vente (CA, panier, clients, note) ne comptent que des commandes livrées et sont donc vides ; seul le taux d'annulation a un sens.")
    syn = synthese_manager(t, sel, cur if cur is not None else k, old, message)
    constats, recos = generer_constats(syn)
    return {"kpis": kpis, "kpi_extras": extras, "kpi_themes": list(themes.items()), "comparaison": comparaison, "graphiques": g, "tables": tables, "avertissements": avert,
            "constats": constats, "recommandations": recos, "resume_filtres": socle.resume_filtres(f, k["commandes_total"]), "vide": False, "synthese": syn}
