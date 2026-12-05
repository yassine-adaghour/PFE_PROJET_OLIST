"""Page Logisticien : « Livrons-nous à l'heure, où et pourquoi perd-on du temps, et quel est l'effet sur la satisfaction ? » (L1 à L5).

Les règles de calcul sont celles de ``src/kpi/logistics.py`` (semaine 3) :
- population des délais et retards : commandes livrées avec une date de livraison ;
- délai = livraison - achat ; retard = livraison - date estimée (> 0 : en retard) ; écart estimé/réel = date estimée - date réelle (positif = en avance) ;
- délai d'expédition vendeur = remise au transporteur - achat.
Le filtre « statut » est sans effet ici (une livraison est une commande livrée) ; les autres filtres s'appliquent.
"""
import numpy as np
import pandas as pd

from src.app import formats as fm
from src.app import socle
from src.app.socle import TOUS
from src.kpi import logistics as lg

SEUIL_MIN_COMMANDES = 100        # commandes minimales pour afficher un État dans un classement
MIN_COMMANDES_CONSTATS = 300
MIN_CELLULE = 30                 # commandes minimales par case de la matrice État vendeur x État client
MIN_ARTICLES_CATEGORIE = 100


def selection_logistique(t, debut=socle.DEBUT, fin=socle.FIN, etat=TOUS, categorie=socle.TOUTES_CATEGORIES, paiement=socle.TOUS_PAIEMENTS, **_ignore):
    """Sélection pour la logistique : le filtre statut est ignoré."""
    return socle.selectionner(t, debut, fin, etat, categorie, paiement, socle.TOUS_STATUTS)


def commandes_logistique(t, sel):
    """Commandes préparées (délais, retards, étapes, note) de la sélection."""
    f = sel.filtres
    o = socle.commandes_preparees(t, f["debut"], f["fin"])
    return o[o["order_id"].isin(sel.commandes["order_id"])]


def donnees_logistique(t, debut=socle.DEBUT, fin=socle.FIN, etat=TOUS, **autres):
    """Commandes préparées pour une période et des filtres (compatibilité semaine 5)."""
    return commandes_logistique(t, selection_logistique(t, debut, fin, etat, **autres))


# ---------------------------------------------------------------- indicateurs
def kpis_logistique(t, sel):
    """Indicateurs logistiques d'une sélection (dict). NaN quand la sélection ne contient aucune livraison."""
    o = commandes_logistique(t, sel)
    l = lg.livraisons(o)
    nan = float("nan")
    if not len(l):
        return {k: nan for k in ("a_l_heure", "retard", "delai_moyen", "delai_median", "delai_p90", "expedition", "ecart", "frais_port", "ratio_port")} | {"livraisons": 0}
    lig = sel.lignes[sel.lignes["order_id"].isin(l["order_id"])]
    port_cmd = lig.groupby("order_id")["freight_value"].sum()
    v = l[l["etape_vendeur_ok"]]
    return {
        "livraisons": int(len(l)),
        "a_l_heure": float(l["a_l_heure"].mean()),
        "retard": float(1 - l["a_l_heure"].mean()),
        "delai_moyen": float(l["delai_jours"].mean()),
        "delai_median": float(l["delai_jours"].median()),
        "delai_p90": float(l["delai_jours"].quantile(0.9)),
        "expedition": float(v["etape_vendeur_jours"].mean()) if len(v) else nan,
        "ecart": float((-l["retard_jours"]).mean()),
        "frais_port": float(port_cmd.mean()) if len(port_cmd) else nan,
        "ratio_port": float(lig["freight_value"].sum() / lig["price"].sum()) if lig["price"].sum() else nan,
    }


def decomposition_delai(o):
    """Durée moyenne de chaque étape (jours) sur les commandes dont les trois étapes sont cohérentes (aucune étape négative).

    approbation = approbation du paiement - achat ; préparation vendeur = remise au transporteur - approbation ; transport = livraison - remise.
    Retourne (tableau, nombre de commandes utilisées).
    """
    l = lg.livraisons(o)
    j = 86400.0
    d = pd.DataFrame({
        "approbation": (l["order_approved_at"] - l["order_purchase_timestamp"]).dt.total_seconds() / j,
        "préparation vendeur": (l["order_delivered_carrier_date"] - l["order_approved_at"]).dt.total_seconds() / j,
        "transport": (l["order_delivered_customer_date"] - l["order_delivered_carrier_date"]).dt.total_seconds() / j})
    d = d.dropna()
    d = d[(d >= 0).all(axis=1)]
    return d.mean().rename("jours moyens").to_frame(), int(len(d))


def retard_mensuel(o):
    m = lg.par_mois(o).set_index("mois")
    m["taux_retard_pct"] = m["taux_retard"] * 100
    return m


def pics_de_retard(m, incomplet):
    """Mois complets dont le taux de retard dépasse la moyenne + 1 écart-type (retourne la liste triée du plus fort au plus faible)."""
    s = m["taux_retard_pct"].where(~incomplet.reindex(m.index, fill_value=True))
    s = s.dropna()
    if len(s) < 4:
        return []
    seuil = s.mean() + s.std()
    return list(s[s > seuil].sort_values(ascending=False).index)


def matrice_etats(t, o, n_vendeur=6, n_client=10):
    """Délai moyen (jours) par couple (État du vendeur, État du client) ; cases de moins de MIN_CELLULE commandes laissées vides."""
    p = lg.paires_commande_vendeur(t, o)
    s = t["sellers"][["seller_id", "seller_state"]]
    p = p.merge(s, on="seller_id", how="left").merge(o[["order_id", "customer_state"]], on="order_id", how="left")
    top_v = p["seller_state"].value_counts().head(n_vendeur).index
    top_c = p["customer_state"].value_counts().head(n_client).index
    q = p[p["seller_state"].isin(top_v) & p["customer_state"].isin(top_c)]
    g = q.groupby(["seller_state", "customer_state"])["delai_jours"].agg(["mean", "size"])
    m = g["mean"].where(g["size"] >= MIN_CELLULE).unstack()
    n = g["size"].unstack()
    return m.reindex(index=list(top_v), columns=list(top_c)), n.reindex(index=list(top_v), columns=list(top_c))


def frais_et_delais_par_categorie(sel, o, min_articles=MIN_ARTICLES_CATEGORIE):
    """Par catégorie : articles livrés, ratio frais de port / prix, délai moyen, taux de retard (catégories avec assez d'articles)."""
    l = lg.livraisons(o)[["order_id", "delai_jours", "a_l_heure"]]
    lig = sel.lignes[sel.lignes["order_id"].isin(l["order_id"])].merge(l, on="order_id")
    g = lig.groupby("categorie").agg(articles=("order_id", "size"), prix=("price", "sum"), port=("freight_value", "sum"),
                                     delai_moyen=("delai_jours", "mean"), taux_retard=("a_l_heure", lambda s: 1 - s.mean()))
    g["ratio_port_prix"] = g["port"] / g["prix"]
    return g[g["articles"] >= min_articles].drop(columns=["prix", "port"])


def commandes_anormales(sel, t):
    """Commandes à traiter : expédiées sans livraison, annulées, indisponibles, livrées sans date de livraison. Retourne (résumé, détail)."""
    c = sel.commandes
    ref = t["_commandes"]["order_purchase_timestamp"].max()
    cas = {"Expédiées mais jamais livrées (statut shipped)": c["order_status"] == "shipped",
           "Annulées (canceled)": c["order_status"] == "canceled",
           "Indisponibles (unavailable)": c["order_status"] == "unavailable",
           "Livrées sans date de livraison": (c["order_status"] == "delivered") & c["order_delivered_customer_date"].isna()}
    lignes, detail = [], []
    for nom, masque in cas.items():
        x = c[masque]
        anc = (ref - x["order_purchase_timestamp"]).dt.days
        lignes.append({"cas": nom, "commandes": int(len(x)), "part des commandes (%)": round(len(x) / len(c) * 100, 2) if len(c) else float("nan"),
                       "ancienneté médiane (jours)": float(anc.median()) if len(x) else float("nan")})
        if len(x):
            d = x[["order_id", "order_status", "customer_state", "order_purchase_timestamp", "order_delivered_carrier_date"]].copy()
            d.insert(1, "cas", nom)
            detail.append(d)
    det = pd.concat(detail) if detail else pd.DataFrame(columns=["order_id", "cas", "order_status", "customer_state", "order_purchase_timestamp", "order_delivered_carrier_date"])
    return pd.DataFrame(lignes), det.reset_index(drop=True)


def gain_potentiel(nr):
    """Estimation du gain de note si les commandes en retard avaient la note des commandes à l'heure.

    nr : tableau de ``logistics.note_selon_retard`` (tranches, note moyenne, avis). Retourne un dict ou None.
    Hypothèse forte : la note plus basse en cas de retard est entièrement due au retard (borne haute). Le gain réel est plus faible.
    """
    if nr is None or len(nr) < 2 or nr["avis"].fillna(0).sum() == 0:
        return None
    a = nr.set_index("tranche")
    heure = a.iloc[0]
    retard = a.iloc[1:]
    n_retard = float(retard["avis"].sum())
    n_total = float(a["avis"].sum())
    if n_retard == 0 or pd.isna(heure["note_moyenne"]):
        return None
    note_retard = float((retard["note_moyenne"] * retard["avis"]).sum() / n_retard)
    note_actuelle = float((a["note_moyenne"] * a["avis"]).sum() / n_total)
    haut = n_retard / n_total * (heure["note_moyenne"] - note_retard)
    return {"note_actuelle": note_actuelle, "note_a_l_heure": float(heure["note_moyenne"]), "note_retard": note_retard, "part_retard": n_retard / n_total,
            "gain_borne_haute": float(haut), "gain_moitie": float(haut / 2), "note_si_zero_retard": note_actuelle + float(haut)}


# ---------------------------------------------------------------- constats
def generer_constats(s):
    """Constats et recommandations logistiques à partir d'une synthèse (dict) ; fonction pure.

    Clés : livraisons, etat_retards (code, part des retards, part du volume), etats_a_ajuster (liste de codes), vendeurs_a_risque (nombre),
    vendeurs_total, couloir_lent (etat_vendeur, etat_client, delai), etape_lente (nom, jours, part), gain (dict de ``gain_potentiel``),
    nr_chiffres (note à l'heure, note > 7 jours).
    """
    n = s["livraisons"]
    if n < MIN_COMMANDES_CONSTATS:
        return [f"Seulement {n} livraison(s) correspondent aux filtres : trop peu pour tirer des constats fiables."], []
    c, r = [], []
    if s.get("etat_retards"):
        code, part_r, part_v = s["etat_retards"]
        c.append(f"{socle.nom_etat(code)} cumule {fm.pourcent(part_r)} des retards pour {fm.pourcent(part_v)} du volume de livraisons.")
    if s.get("etape_lente"):
        nom, j, part = s["etape_lente"]
        c.append(f"L'étape la plus lente est « {nom} » : {fm.nombre(j, 1)} jours en moyenne, soit {fm.pourcent(part)} du délai total.")
    if s.get("nr_chiffres"):
        a, b = s["nr_chiffres"]
        c.append(f"La note moyenne passe de {fm.nombre(a, 2)} (à l'heure) à {fm.nombre(b, 2)} (plus de 7 jours de retard).")
    if s.get("gain"):
        g = s["gain"]
        c.append(f"Si les retards disparaissaient et que les clients notaient comme ceux livrés à l'heure, la note moyenne passerait de {fm.nombre(g['note_actuelle'], 2)} à {fm.nombre(g['note_si_zero_retard'], 2)} (+{fm.nombre(g['gain_borne_haute'], 2)} ; borne haute, hypothèse forte).")
    if s.get("etats_a_ajuster"):
        r.append("Ajuster la date de livraison estimée pour les États qui dépassent le plus souvent cette date : " + fm.liste_phrase([socle.nom_etat(x) for x in s["etats_a_ajuster"]]) + ".")
    if s.get("vendeurs_a_risque"):
        r.append(f"Suivre les {fm.nombre(s['vendeurs_a_risque'])} vendeurs à risque (30 commandes ou plus et plus de 20 % de livraisons en retard) : alerte mensuelle et plan d'action.")
    if s.get("couloir_lent"):
        ev, ec, d = s["couloir_lent"]
        r.append(f"Renégocier le transport sur le couloir le plus lent : vendeurs de {socle.nom_etat(ev)} vers clients de {socle.nom_etat(ec)} ({fm.nombre(d, 1)} jours en moyenne).")
    return c, r[:3]


# ---------------------------------------------------------------- page
def page_logisticien(t, debut=socle.DEBUT, fin=socle.FIN, etat=TOUS, categorie=socle.TOUTES_CATEGORIES, paiement=socle.TOUS_PAIEMENTS, statut=socle.TOUS_STATUTS):
    sel = selection_logistique(t, debut, fin, etat, categorie, paiement)
    f = sel.filtres
    o = commandes_logistique(t, sel)
    l = lg.livraisons(o)
    base = {"kpi_extras": {}, "kpi_themes": [], "comparaison": "", "constats": [], "recommandations": [], "graphiques": [], "tables": [], "kpis": []}
    appliques = ("debut", "fin", "etat", "categorie", "paiement")
    if len(l) == 0:
        return base | {"avertissements": ["Aucune livraison ne correspond aux filtres choisis : modifier la période ou retirer un filtre."], "resume_filtres": socle.resume_filtres(f, len(o), appliques), "vide": True}
    k = kpis_logistique(t, sel)
    cur, old, message = socle.comparer(t, {**f, "statut": socle.TOUS_STATUTS}, lambda s: kpis_logistique(t, s))
    defs = [  # (libellé, clé, formateur, aide, mode du delta, inverse)
        ("Livraisons à l'heure", "a_l_heure", lambda v: fm.pourcent(v), "Part des commandes livrées dont la date de livraison est inférieure ou égale à la date estimée (taux de service).", "pp", False),
        ("Taux de retard", "retard", lambda v: fm.pourcent(v), "Part des commandes livrées après la date estimée (= 100 % - livraisons à l'heure).", "pp", True),
        ("Délai moyen de livraison", "delai_moyen", lambda v: fm.jours(v), f"Jours entre l'achat et la livraison au client. Médiane : {fm.jours(k['delai_median'])} ; P90 : {fm.jours(k['delai_p90'])}.", "j", True),
        ("Délai d'expédition vendeur", "expedition", lambda v: fm.jours(v), "Jours entre l'achat et la remise au transporteur (étapes négatives exclues).", "j", True),
        ("Écart estimé / réel", "ecart", lambda v: fm.nombre(v, 1, " jours"), "Date estimée moins date réelle de livraison : positif = livré en avance.", "j", False),
        ("Frais de port moyens", "frais_port", lambda v: fm.nombre(v, 2, " R$"), f"Transport moyen par commande livrée. Ratio frais de port / prix des articles : {fm.pourcent(k['ratio_port'])}.", "rel", True),
    ]
    kpis, extras = [], {}
    ok_delta = cur is not None and old is not None
    for lib, cle, fmt, aide, mode, inverse in defs:
        kpis.append((lib, fmt(k[cle]), aide))
        d = None
        if ok_delta and not pd.isna(cur[cle]) and not pd.isna(old[cle]):
            if mode == "pp":
                d = fm.texte_ecart((cur[cle] - old[cle]) * 100, 1, " pp")
            elif mode == "j":
                d = fm.texte_ecart(cur[cle] - old[cle], 1, " j")
            else:
                d = fm.texte_variation(fm.variation(cur[cle], old[cle]))
        extras[lib] = {"delta": d, "inverse": inverse, "theme": "Livraison", "serie": None}
    m = retard_mensuel(o)
    inc = socle.etat_des_mois(t)["incomplet"]
    partiels = [x for x in m.index if x in inc.index and inc[x]]
    etats = lg.par_etat(o, min_commandes=SEUIL_MIN_COMMANDES)
    nr = lg.note_selon_retard(o)
    v = lg.vendeurs(t, o)
    g = []
    # L2 : distribution, géographie, temps
    d = l["delai_jours"]
    haut = float(d.quantile(0.99))
    bins = np.linspace(0, max(haut, 10), 41)
    cnt, edges = np.histogram(d.clip(upper=haut), bins=bins)
    dfh = pd.DataFrame({"Commandes": cnt}, index=[f"{a:.0f}" for a in edges[:-1]])
    dfh["_gauche"] = edges[:-1]
    g.append({"section": "Distribution et géographie", "titre": "Distribution des délais de livraison", "type": "histogramme", "df": dfh, "largeur_bin": float(edges[1] - edges[0]),
              "reperes": [("Médiane", k["delai_median"]), ("P90", k["delai_p90"])], "x_label": "Délai achat → livraison (jours)", "y_label": "Nombre de commandes", "unite": "jours",
              "lecture": f"La moitié des commandes arrivent en {fm.jours(k['delai_median'], 0)} ou moins ; 10 % attendent plus de {fm.jours(k['delai_p90'], 0)} (P90). La moyenne ({fm.jours(k['delai_moyen'])}) est tirée par ces cas extrêmes. Les délais au-delà du 99e centile ({fm.jours(haut, 0)}) sont regroupés dans la dernière barre.",
              "definition": "Délai = date de livraison - date d'achat. P90 : 90 % des commandes sont livrées plus vite."})
    if len(etats) >= 2:
        e = etats.sort_values("taux_retard", ascending=False).head(15)
        pire = e.iloc[0]
        e2 = e.set_index("customer_state")[["taux_retard"]] * 100
        e2.index = [socle.nom_etat(x) for x in e2.index]
        g.append({"section": "Distribution et géographie", "titre": f"Taux de retard par État du client ({SEUIL_MIN_COMMANDES} livraisons minimum)", "type": "barres_h", "df": e2.rename(columns={"taux_retard": "Taux de retard (%)"}),
                  "x_label": "Taux de retard (%)", "y_label": "État du client", "unite": "%", "reference": ("National", k["retard"] * 100),
                  "lecture": f"{socle.nom_etat(pire['customer_state'])} a le taux de retard le plus élevé : {fm.pourcent(pire['taux_retard'])} contre {fm.pourcent(k['retard'])} au niveau national.",
                  "definition": "Retard = livraison après la date estimée. États avec au moins 100 livraisons ; la ligne verticale est le taux national."})
    if len(m) >= 3:
        pics = pics_de_retard(m, inc)
        vol = m["commandes"]
        fortes = [x for x in pics if vol[x] >= vol.quantile(0.75)]
        lect = "Le taux de retard est stable sur la période." if not pics else (
            f"Pics de retard (mois complets au-dessus de la moyenne + 1 écart-type) : " + ", ".join(f"{x} ({fm.nombre(m.loc[x, 'taux_retard_pct'], 1, ' %')})" for x in pics[:4]) + ". "
            + (f"{len(fortes)} de ces pics coïncident avec un mois de forte demande (volume parmi les 25 % les plus élevés)." if fortes else "Aucun de ces pics ne coïncide avec un mois de forte demande : la cause n'est pas seulement le volume."))
        g.append({"section": "Distribution et géographie", "titre": "Évolution mensuelle du taux de retard", "type": "ligne", "df": m[["taux_retard_pct"]].rename(columns={"taux_retard_pct": "Taux de retard (%)"}),
                  "partiels": partiels, "pics": pics[:4], "x_label": "Mois d'achat", "y_label": "Taux de retard (%)", "unite": "%", "lecture": lect,
                  "definition": "Part des commandes livrées après la date estimée, par mois d'achat. Pic : mois complet au-dessus de la moyenne + 1 écart-type."})
    mat, nmat = matrice_etats(t, o)
    if mat.notna().sum().sum() >= 4:
        flat = mat.stack()
        pire_c = flat.idxmax()
        meil_c = flat.idxmin()
        g.append({"section": "Distribution et géographie", "titre": "Délai moyen : État du vendeur → État du client (jours)", "type": "heatmap", "df": mat, "format": "{:.0f}",
                  "x_label": "État du client", "y_label": "État du vendeur", "unite": "jours",
                  "lecture": f"Le trajet le plus court est {meil_c[0]} → {meil_c[1]} ({fm.nombre(flat.min(), 1)} jours) ; le plus long {pire_c[0]} → {pire_c[1]} ({fm.nombre(flat.max(), 1)} jours) : la distance pèse lourd. Cases de moins de {MIN_CELLULE} commandes laissées vides.",
                  "definition": "Une commande à plusieurs vendeurs compte pour chacun. 6 États de vendeurs et 10 États de clients les plus fréquents."})
    # L3 : satisfaction
    if nr["avis"].sum() > 0 and nr["note_moyenne"].notna().sum() >= 2:
        dd = nr.set_index("tranche")[["note_moyenne", "part_notes_1_2"]].rename(columns={"note_moyenne": "Note moyenne (sur 5)", "part_notes_1_2": "Part des notes 1-2 (%)"})
        dd["Part des notes 1-2 (%)"] = dd["Part des notes 1-2 (%)"] * 100
        gain = gain_potentiel(nr)
        lect = (f"À l'heure, la note moyenne est {fm.nombre(nr.iloc[0]['note_moyenne'], 2)} ; avec plus de 7 jours de retard elle tombe à {fm.nombre(nr.iloc[-1]['note_moyenne'], 2)} et {fm.pourcent(nr.iloc[-1]['part_notes_1_2'], 0)} des clients mettent 1 ou 2. "
                + (f"Estimation : sans retard, la note moyenne passerait de {fm.nombre(gain['note_actuelle'], 2)} à {fm.nombre(gain['note_si_zero_retard'], 2)} (borne haute : on suppose que toute la différence de note vient du retard)." if gain else ""))
        g.append({"section": "Satisfaction", "titre": "Note moyenne et part de notes 1-2 selon le retard", "type": "double_axe", "df": dd, "x_label": "Retard de livraison", "y_label": "Note moyenne (sur 5)", "y2_label": "Part des notes 1-2 (%)",
                  "unite": "", "ylim": (0, 5), "y2lim": (0, 100), "lecture": lect, "definition": "Tranches : à l'heure ou en avance ; retard jusqu'à 3 jours ; de 3 à 7 jours ; plus de 7 jours. Association observée, pas cause démontrée."})
    else:
        gain = None
    # L4 : responsables
    tab_v = pd.DataFrame()
    if len(v):
        ok = v[v["assez_de_commandes"]].copy()
        ok["retards"] = (ok["taux_retard"] * ok["commandes"]).round().astype(int)
        top = ok.sort_values(["taux_retard", "commandes"], ascending=[False, False]).head(15)
        tab_v = top[["seller_id", "seller_state", "commandes", "retards", "taux_retard", "delai_moyen", "preparation_moyenne", "note_moyenne"]].copy()
        tab_v["taux_retard"] = (tab_v["taux_retard"] * 100).round(1)
        tab_v = tab_v.round(2).rename(columns={"seller_id": "vendeur", "seller_state": "État du vendeur", "taux_retard": "taux de retard (%)", "delai_moyen": "délai moyen (j)", "preparation_moyenne": "préparation moyenne (j)", "note_moyenne": "note moyenne"}).reset_index(drop=True)
        if len(top) >= 2:
            tv = top.copy()
            tv["vendeur"] = tv["seller_id"].str[:8]
            g.append({"section": "Responsables", "titre": f"15 vendeurs au taux de retard le plus élevé ({lg.MIN_COMMANDES_VENDEUR} commandes minimum)", "type": "barres_h",
                      "df": (tv.set_index("vendeur")[["taux_retard"]] * 100).rename(columns={"taux_retard": "Taux de retard (%)"}), "x_label": "Taux de retard (%)", "y_label": "Vendeur (8 premiers caractères)", "unite": "%",
                      "lecture": f"Le vendeur {tv['vendeur'].iloc[0]} ({tv['seller_state'].iloc[0]}) a {fm.pourcent(tv['taux_retard'].iloc[0])} de livraisons en retard sur {fm.nombre(tv['commandes'].iloc[0])} commandes. Le seuil de {lg.MIN_COMMANDES_VENDEUR} commandes évite de classer des vendeurs sur trop peu de données.",
                      "definition": "Une commande à plusieurs vendeurs compte pour chacun d'eux."})
    dec, n_dec = decomposition_delai(o)
    etape_lente = None
    if n_dec >= 30:
        tot = float(dec["jours moyens"].sum())
        nom = dec["jours moyens"].idxmax()
        etape_lente = (nom, float(dec.loc[nom, "jours moyens"]), float(dec.loc[nom, "jours moyens"]) / tot)
        g.append({"section": "Responsables", "titre": "Décomposition du délai total par étape", "type": "barres", "df": dec.rename(columns={"jours moyens": "Jours moyens"}), "x_label": "Étape", "y_label": "Durée moyenne (jours)", "unite": "jours",
                  "lecture": f"Sur {fm.nombre(n_dec)} commandes aux dates cohérentes, le délai moyen de {fm.nombre(tot, 1)} jours se décompose ainsi ; l'étape la plus lente est « {nom} » ({fm.pourcent(etape_lente[2], 0)} du délai).",
                  "definition": "Approbation du paiement, préparation par le vendeur (jusqu'à la remise au transporteur), transport (jusqu'au client). Commandes avec une étape négative exclues."})
    cat = frais_et_delais_par_categorie(sel, o)
    tab_c = pd.DataFrame()
    if len(cat) >= 3:
        port = cat.sort_values("ratio_port_prix", ascending=False).head(10)
        g.append({"section": "Responsables", "titre": "Catégories aux frais de port les plus élevés (rapport frais de port / prix)", "type": "barres_h", "df": (port[["ratio_port_prix"]] * 100).rename(columns={"ratio_port_prix": "Frais de port / prix (%)"}),
                  "x_label": "Frais de port / prix des articles (%)", "y_label": "Catégorie", "unite": "%",
                  "lecture": f"« {port.index[0]} » a des frais de port égaux à {fm.pourcent(port['ratio_port_prix'].iloc[0], 0)} du prix des articles (moyenne générale : {fm.pourcent(k['ratio_port'], 0)}). Catégories avec au moins {MIN_ARTICLES_CATEGORIE} articles livrés.",
                  "definition": "Ratio = somme des frais de port / somme des prix des articles de la catégorie."})
        tab_c = cat.reset_index().rename(columns={"categorie": "catégorie", "delai_moyen": "délai moyen (j)", "taux_retard": "taux de retard (%)", "ratio_port_prix": "frais de port / prix (%)"})
        tab_c["taux de retard (%)"] = (tab_c["taux de retard (%)"] * 100).round(1)
        tab_c["frais de port / prix (%)"] = (tab_c["frais de port / prix (%)"] * 100).round(1)
        tab_c["délai moyen (j)"] = tab_c["délai moyen (j)"].round(1)
        tab_c = tab_c.sort_values("frais de port / prix (%)", ascending=False).reset_index(drop=True)
    resume_ano, detail_ano = commandes_anormales(sel, t)
    tables = []
    if len(tab_v):
        tables.append(("Vendeurs au taux de retard le plus élevé", tab_v, "Responsables"))
    if len(tab_c):
        tables.append(("Catégories : frais de port, délai et retard", tab_c, "Responsables"))
    if len(dec):
        tables.append(("Décomposition du délai (jours moyens)", dec.reset_index().rename(columns={"index": "étape"}).round(2), "Responsables"))
    tables.append(("Commandes anormales (résumé)", resume_ano, "Responsables"))
    if len(detail_ano):
        tables.append(("Commandes anormales (liste à exporter)", detail_ano, "Responsables"))
    # synthèse, constats
    syn = {"livraisons": int(len(l)), "etape_lente": etape_lente, "gain": gain}
    if len(nr) and nr["note_moyenne"].notna().sum() >= 2 and nr.iloc[0]["avis"] and nr.iloc[-1]["avis"]:
        syn["nr_chiffres"] = (float(nr.iloc[0]["note_moyenne"]), float(nr.iloc[-1]["note_moyenne"]))
    if f["etat"] == TOUS:
        tous_etats = l.groupby("customer_state").agg(n=("order_id", "size"), r=("a_l_heure", lambda s: int((~s).sum())))
        tous_etats = tous_etats[tous_etats["n"] >= SEUIL_MIN_COMMANDES]
        if len(tous_etats) and tous_etats["r"].sum():
            tous_etats["part_r"], tous_etats["part_v"] = tous_etats["r"] / (~l["a_l_heure"]).sum(), tous_etats["n"] / len(l)
            tous_etats["surrisque"] = tous_etats["part_r"] / tous_etats["part_v"]
            top_e = tous_etats.sort_values("part_r", ascending=False).iloc[0]
            syn["etat_retards"] = (tous_etats["part_r"].sort_values(ascending=False).index[0], float(top_e["part_r"]), float(top_e["part_v"]))
            hauts = etats[etats["taux_retard"] > 1.5 * k["retard"]].sort_values("taux_retard", ascending=False)
            syn["etats_a_ajuster"] = list(hauts["customer_state"].head(3))
    if len(v):
        r = v[v["assez_de_commandes"]]
        syn["vendeurs_a_risque"] = int((r["taux_retard"] > 0.20).sum())
    if mat.notna().sum().sum() >= 4:
        pc = mat.stack().idxmax()
        syn["couloir_lent"] = (pc[0], pc[1], float(mat.stack().max()))
    constats, recos = generer_constats(syn)
    avert = ["Règles de calcul : délai = livraison - achat ; retard = livraison - date estimée (> 0) ; population = commandes livrées avec date de livraison.",
             "Un délai long n'est pas un retard : la date estimée tient déjà compte de la distance. Comparer le délai et le taux de retard.",
             "La note plus basse en cas de retard est une association, pas une cause démontrée.",
             "Le filtre « statut » est sans effet sur cette page (une livraison est une commande livrée)."]
    if fin >= socle.FIN:
        avert.append("Les commandes de la fin de période sont observées sur un temps plus court (livraisons encore en cours) : les délais des derniers jours peuvent être légèrement sous-estimés.")
    if len(l) < MIN_COMMANDES_CONSTATS:
        avert.append(f"Échantillon faible : {len(l)} livraison(s) ; lire les chiffres avec prudence.")
    if not len(tab_v):
        avert.append(f"Aucun vendeur n'atteint {lg.MIN_COMMANDES_VENDEUR} commandes avec ces filtres : classement des vendeurs non affiché.")
    if f["etat"] != TOUS:
        avert.append(f"Filtre actif : clients de l'État {socle.nom_etat(f['etat'])}.")
    if ok_delta:
        prec, _ = socle.periode_precedente(t, f["debut"], f["fin"])
        eff = socle.periode_effective(t, f["debut"], f["fin"])
        comparaison = f"Variations : mois complets {eff[0]} à {eff[1]} comparés à {prec[0]} à {prec[1]} (même durée)."
    else:
        comparaison = f"Variations non disponibles : {message}."
    resume = socle.resume_filtres(f, len(o), appliques) + f" {fm.nombre(len(l))} commandes analysées (livrées avec date de livraison)."
    return {"kpis": kpis, "kpi_extras": extras, "kpi_themes": [("Livraison", kpis)], "comparaison": comparaison, "graphiques": g, "tables": tables, "avertissements": avert,
            "constats": constats, "recommandations": recos, "resume_filtres": resume, "vide": False, "synthese": syn}
