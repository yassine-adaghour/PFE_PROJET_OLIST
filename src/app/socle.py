"""Socle commun du tableau de bord : filtres, sélection des données, mois incomplets, périodes de comparaison.

Les pages (Manager, Logisticien, Analyste, Qualité) appellent ce module pour savoir QUELLES lignes elles doivent analyser ;
aucun calcul d'indicateur n'est fait ici. Aucun appel à Streamlit.

Filtres (dict) : debut, fin ("AAAA-MM", inclus), etat (État du client), categorie, paiement (moyen de paiement), statut (statut de commande).
- période / État / statut : filtrent les commandes ;
- paiement : garde les commandes qui ont au moins un paiement de ce type ;
- catégorie : garde les commandes qui ont au moins un article de cette catégorie, ET les lignes d'articles de cette catégorie
  (le CA et le panier d'une catégorie ne comptent que ses propres articles).
"""
from collections import namedtuple

import pandas as pd

DEBUT, FIN = "2017-01", "2018-08"          # période d'analyse (mois d'achat, inclus)
TOUS = "Tous les États"
TOUTES_CATEGORIES = "Toutes les catégories"
TOUS_PAIEMENTS = "Tous les moyens de paiement"
TOUS_STATUTS = "Tous les statuts"

NOMS_ETATS = {
    "AC": "Acre", "AL": "Alagoas", "AM": "Amazonas", "AP": "Amapá", "BA": "Bahia", "CE": "Ceará", "DF": "District fédéral",
    "ES": "Espírito Santo", "GO": "Goiás", "MA": "Maranhão", "MG": "Minas Gerais", "MS": "Mato Grosso do Sul", "MT": "Mato Grosso",
    "PA": "Pará", "PB": "Paraíba", "PE": "Pernambuco", "PI": "Piauí", "PR": "Paraná", "RJ": "Rio de Janeiro", "RN": "Rio Grande do Norte",
    "RO": "Rondônia", "RR": "Roraima", "RS": "Rio Grande do Sul", "SC": "Santa Catarina", "SE": "Sergipe", "SP": "São Paulo", "TO": "Tocantins",
}
STATUTS_NON_LIVRES = ("canceled", "unavailable")
STATUTS_EN_COURS = ("created", "approved", "invoiced", "processing", "shipped")

Selection = namedtuple("Selection", "commandes lignes filtres")


def nom_etat(code):
    """'SP' -> 'São Paulo (SP)'."""
    return f"{NOMS_ETATS[code]} ({code})" if code in NOMS_ETATS else str(code)


def filtres_defaut():
    return {"debut": DEBUT, "fin": FIN, "etat": TOUS, "categorie": TOUTES_CATEGORIES, "paiement": TOUS_PAIEMENTS, "statut": TOUS_STATUTS}


def normaliser_filtres(**f):
    """Complète les filtres manquants avec les valeurs par défaut (et ignore les clés inconnues)."""
    d = filtres_defaut()
    d.update({k: v for k, v in f.items() if k in d and v is not None})
    return d


def fin_exclusive(fin_mois):
    return (pd.Period(fin_mois, "M") + 1).strftime("%Y-%m-01")


def liste_mois(debut, fin):
    return [str(p) for p in pd.period_range(debut, fin, freq="M")]


# ---------------------------------------------------------------- listes pour les filtres
def mois_disponibles(t):
    c = t["_commandes"]
    p = c["order_purchase_timestamp"]
    return sorted(p[(p >= f"{DEBUT}-01") & (p < fin_exclusive(FIN))].dt.strftime("%Y-%m").unique())


def etats_disponibles(t):
    return [TOUS] + sorted(t["customers"]["customer_state"].dropna().unique())


def categories_disponibles(t):
    return [TOUTES_CATEGORIES] + sorted(t["_lignes"]["categorie"].dropna().unique())


def paiements_disponibles(t):
    return [TOUS_PAIEMENTS] + sorted(t["order_payments"]["payment_type"].dropna().unique())


def statuts_disponibles(t):
    return [TOUS_STATUTS] + sorted(t["_commandes"]["order_status"].dropna().unique())


# ---------------------------------------------------------------- sélection
def selectionner(t, debut=DEBUT, fin=FIN, etat=TOUS, categorie=TOUTES_CATEGORIES, paiement=TOUS_PAIEMENTS, statut=TOUS_STATUTS):
    """Commandes (une ligne par commande) et lignes d'articles qui respectent les filtres."""
    c, l = t["_commandes"], t["_lignes"]
    a, b = f"{debut}-01", fin_exclusive(fin)
    c = c[(c["order_purchase_timestamp"] >= a) & (c["order_purchase_timestamp"] < b)]
    l = l[(l["order_purchase_timestamp"] >= a) & (l["order_purchase_timestamp"] < b)]
    if etat and etat != TOUS:
        c, l = c[c["customer_state"] == etat], l[l["customer_state"] == etat]
    if statut and statut != TOUS_STATUTS:
        c, l = c[c["order_status"] == statut], l[l["order_status"] == statut]
    if paiement and paiement != TOUS_PAIEMENTS:
        ids = t["order_payments"].loc[t["order_payments"]["payment_type"] == paiement, "order_id"].unique()
        c, l = c[c["order_id"].isin(ids)], l[l["order_id"].isin(ids)]
    if categorie and categorie != TOUTES_CATEGORIES:
        l = l[l["categorie"] == categorie]
        c = c[c["order_id"].isin(l["order_id"].unique())]
    return Selection(c, l, normaliser_filtres(debut=debut, fin=fin, etat=etat, categorie=categorie, paiement=paiement, statut=statut))


def livrees(sel_ou_df):
    """Lignes (ou commandes) au statut delivered."""
    d = sel_ou_df.lignes if isinstance(sel_ou_df, Selection) else sel_ou_df
    return d[d["order_status"] == "delivered"]


def resume_filtres(f, n_commandes, appliques=("debut", "fin", "etat", "categorie", "paiement", "statut")):
    """Phrase qui rappelle les filtres actifs et le nombre de commandes concernées (affichée en haut de page)."""
    f = normaliser_filtres(**f)
    morceaux = [f"période {f['debut']} à {f['fin']}"]
    if f["etat"] != TOUS and "etat" in appliques:
        morceaux.append(f"clients de l'État {nom_etat(f['etat'])}")
    if f["categorie"] != TOUTES_CATEGORIES and "categorie" in appliques:
        morceaux.append(f"catégorie « {f['categorie']} »")
    if f["paiement"] != TOUS_PAIEMENTS and "paiement" in appliques:
        morceaux.append(f"paiement « {f['paiement']} »")
    if f["statut"] != TOUS_STATUTS and "statut" in appliques:
        morceaux.append(f"statut « {f['statut']} »")
    ignores = [n for n, cle, defaut in (("État", "etat", TOUS), ("catégorie", "categorie", TOUTES_CATEGORIES), ("moyen de paiement", "paiement", TOUS_PAIEMENTS),
                                        ("statut", "statut", TOUS_STATUTS)) if cle not in appliques and f[cle] != defaut]
    txt = "Filtres actifs : " + " ; ".join(morceaux) + f". {n_commandes:,} commandes concernées.".replace(",", " ")
    if ignores:
        txt += " Filtre(s) sans effet sur cette page : " + ", ".join(ignores) + "."
    return txt


# ---------------------------------------------------------------- mois incomplets
def etat_des_mois(t):
    """Détecte automatiquement les mois d'achat incomplets (aucune date en dur).

    Un mois est incomplet si au moins un de ces signes est présent :
    1. volume : moins de 50 % de la médiane des 3 mois qui précèdent, ou des 3 mois qui suivent (on prend la plus élevée des deux) ;
    2. commandes encore en cours (créée, approuvée, facturée, en préparation, expédiée) : part supérieure à 3 fois la médiane des mois à plus de 1 000 commandes ;
    3. couverture : pour un mois de plus de 1 000 commandes, dernière commande avant l'avant-dernier jour du mois.
    Retourne un DataFrame indexé par mois : commandes, part_en_cours, derniere_commande, incomplet, raison.
    """
    if "_etat_mois" in t:
        return t["_etat_mois"]
    c = t["_commandes"]
    m = c["order_purchase_timestamp"].dt.to_period("M")
    g = c.assign(_m=m, _cours=c["order_status"].isin(STATUTS_EN_COURS)).groupby("_m").agg(
        commandes=("order_id", "size"), part_en_cours=("_cours", "mean"), derniere_commande=("order_purchase_timestamp", "max"))
    vol = g["commandes"]
    mediane_cours = g.loc[g["commandes"] > 1000, "part_en_cours"].median()
    incomplet, raison = [], []
    for i, mois in enumerate(g.index):
        avant = vol.iloc[max(0, i - 3):i]
        apres = vol.iloc[i + 1:i + 4]
        ref = max(avant.median() if len(avant) else 0, apres.median() if len(apres) else 0)
        why = []
        if ref > 0 and vol.iloc[i] < 0.5 * ref:
            why.append(f"volume très bas ({vol.iloc[i]:,} commande{'s' if vol.iloc[i] > 1 else ''} contre environ {ref:,.0f} dans les mois voisins)".replace(",", " "))
        if vol.iloc[i] > 1000 and g["part_en_cours"].iloc[i] > 3 * mediane_cours:
            why.append("beaucoup de commandes encore en cours")
        d = g["derniere_commande"].iloc[i]
        if vol.iloc[i] > 1000 and d.day < mois.days_in_month - 1:
            why.append(f"dernière commande le {d.day}")
        incomplet.append(bool(why))
        raison.append(" ; ".join(why))
    g.index = g.index.astype(str)
    g["incomplet"], g["raison"] = incomplet, raison
    t["_etat_mois"] = g
    return g


def mois_incomplets(t, debut=None, fin=None):
    e = etat_des_mois(t)
    m = e.index[e["incomplet"]]
    return [x for x in m if (debut is None or x >= debut) and (fin is None or x <= fin)]


def periode_effective(t, debut, fin):
    """Plus grande période de mois complets contenue dans [debut, fin] (bornes) ; None s'il n'y en a pas."""
    e = etat_des_mois(t)
    mois = [m for m in liste_mois(debut, fin) if m in e.index and not e.loc[m, "incomplet"]]
    return (mois[0], mois[-1]) if mois else None


def periode_precedente(t, debut, fin):
    """Période de même durée juste avant la période effective (mois complets).

    Retourne ((debut, fin), None) ou (None, message) quand la comparaison est impossible (début des données, mois incomplets).
    """
    eff = periode_effective(t, debut, fin)
    if eff is None:
        return None, "aucun mois complet dans la période choisie"
    n = len(liste_mois(*eff))
    fin_p = str(pd.Period(eff[0], "M") - 1)
    deb_p = str(pd.Period(fin_p, "M") - (n - 1))
    e = etat_des_mois(t)
    manque = [m for m in liste_mois(deb_p, fin_p) if m not in e.index or e.loc[m, "incomplet"]]
    if manque:
        complets = [m for m in liste_mois(DEBUT, FIN) if m in e.index and not e.loc[m, "incomplet"]]
        return None, (f"la période précédente de même durée ({deb_p} à {fin_p}) n'est pas complète dans les données" if deb_p >= "2016-09" else
                      "la période précédente de même durée commence avant le début des données") + f" ; choisir {len(complets) // 2} mois ou moins pour obtenir une comparaison"
    return (deb_p, fin_p), None


def comparer(t, filtres, calcul):
    """Calcule ``calcul(selection)`` sur la période effective et sur la période précédente de même durée.

    Retourne (valeurs_courantes, valeurs_precedentes, message). ``valeurs_precedentes`` vaut None si la comparaison est impossible.
    Les deux périodes ne contiennent que des mois complets : le mois incomplet n'entre jamais dans un delta.
    """
    f = normaliser_filtres(**filtres)
    eff = periode_effective(t, f["debut"], f["fin"])
    if eff is None:
        return None, None, "aucun mois complet dans la période choisie"
    prec, msg = periode_precedente(t, f["debut"], f["fin"])
    cur = calcul(selectionner(t, eff[0], eff[1], f["etat"], f["categorie"], f["paiement"], f["statut"]))
    if prec is None:
        return cur, None, msg
    old = calcul(selectionner(t, prec[0], prec[1], f["etat"], f["categorie"], f["paiement"], f["statut"]))
    return cur, old, None


def commandes_preparees(t, debut=DEBUT, fin=FIN):
    """Commandes avec délais et retards (``logistics.preparer``), calculées une seule fois pour toute la période d'analyse puis découpées par mois d'achat."""
    from src.kpi import logistics as lg
    if "_prep" not in t:
        t["_prep"] = lg.preparer(t, f"{DEBUT}-01", fin_exclusive(FIN))
    o = t["_prep"]
    return o[(o["mois"] >= debut) & (o["mois"] <= fin)]
