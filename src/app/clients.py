"""Analyse des clients (page Analyste, A2 et A3) : segmentation RFM et rétention par cohortes.

Un client = ``customer_unique_id`` (un même client réel peut avoir plusieurs ``customer_id``). On ne compte que les commandes livrées.

RFM (Récence, Fréquence, Montant) :
- Récence : jours entre le dernier achat du client et la fin de la période choisie ;
- Fréquence : nombre de commandes livrées de la période ;
- Montant : somme du prix des articles (hors transport) de ses commandes livrées.
Dans Olist, 97 % des clients n'achètent qu'une fois : la fréquence ne peut pas être découpée en quintiles (ils seraient tous égaux).
On utilise donc des RANGS pour la récence et le montant (quintiles calculés sur le rang, pour gérer les ex æquo) et des SEUILS pour la fréquence
(1 commande, 2 commandes, 3 ou plus). Les segments sont ensuite définis par des règles lisibles (voir ``SEGMENTS``).
"""
import numpy as np
import pandas as pd

from src.app import socle

SEGMENTS = {  # nom : (règle lisible, action marketing associée)
    "Champions": ("2 commandes ou plus, dernier achat récent (récence 4 ou 5)", "Programme de fidélité, accès anticipé aux nouveautés, demande d'avis et de parrainage."),
    "Fidèles": ("2 commandes ou plus, dernier achat plus ancien (récence 1 à 3)", "Relance régulière, offre de réactivation avant qu'ils ne deviennent inactifs."),
    "Nouveaux": ("1 seule commande, la plus récente (récence 5)", "Message de bienvenue, suggestion d'une catégorie complémentaire pour déclencher le 2e achat."),
    "À risque": ("1 seule commande, ancienne de quelques mois (récence 3 ou 4)", "Relance personnalisée avec une offre limitée dans le temps : c'est la dernière fenêtre où le réachat est probable."),
    "Perdus": ("1 seule commande, la plus ancienne (récence 1 ou 2)", "Campagne de réactivation à faible coût ; ne pas y consacrer le budget principal."),
}
ORDRE_SEGMENTS = list(SEGMENTS)


def _quintile_par_rang(serie, croissant_meilleur=True):
    """Score de 1 à 5 par quintile de rang (les ex æquo sont départagés par l'ordre d'apparition). 5 = meilleur."""
    r = serie.rank(method="first", ascending=croissant_meilleur)
    return pd.qcut(r, 5, labels=[1, 2, 3, 4, 5]).astype(int)


def rfm(sel, fin=None):
    """Tableau RFM par client (une ligne par customer_unique_id) avec scores et segment. Vide si la sélection n'a aucune commande livrée."""
    liv = socle.livrees(sel.commandes)
    lignes = socle.livrees(sel)
    if not len(liv):
        return pd.DataFrame(columns=["customer_unique_id", "recence_jours", "frequence", "montant", "R", "F", "M", "segment"])
    fin = pd.Timestamp(socle.fin_exclusive(fin or sel.filtres["fin"]))
    g = liv.groupby("customer_unique_id").agg(dernier_achat=("order_purchase_timestamp", "max"), frequence=("order_id", "nunique"))
    g["montant"] = lignes.groupby("customer_unique_id")["price"].sum().reindex(g.index).fillna(0.0)
    g["recence_jours"] = (fin - g["dernier_achat"]).dt.days
    if len(g) >= 5:
        g["R"] = _quintile_par_rang(g["recence_jours"], croissant_meilleur=False)    # récent = score 5
        g["M"] = _quintile_par_rang(g["montant"], croissant_meilleur=True)
    else:
        g["R"], g["M"] = 3, 3
    g["F"] = np.minimum(g["frequence"], 3)
    g["segment"] = segment(g["R"], g["F"])
    return g.reset_index()[["customer_unique_id", "recence_jours", "frequence", "montant", "R", "F", "M", "segment"]]


def segment(R, F):
    """Segment à partir des scores R (1 à 5) et F (1 à 3) : règles de ``SEGMENTS``. Accepte des valeurs seules ou des séries."""
    R, F = pd.Series(R), pd.Series(F)
    out = pd.Series("Perdus", index=R.index)
    out[(F == 1) & R.isin([3, 4])] = "À risque"
    out[(F == 1) & (R == 5)] = "Nouveaux"
    out[(F >= 2) & (R <= 3)] = "Fidèles"
    out[(F >= 2) & (R >= 4)] = "Champions"
    return out.values if len(out) > 1 else out


def resume_segments(r, lignes_par_client=None):
    """Taille, part, CA, panier moyen, récence moyenne et action de chaque segment (dans l'ordre de ``ORDRE_SEGMENTS``)."""
    if not len(r):
        return pd.DataFrame()
    g = r.groupby("segment").agg(clients=("customer_unique_id", "size"), commandes=("frequence", "sum"), ca=("montant", "sum"), recence_moyenne=("recence_jours", "mean"))
    g = g.reindex([s for s in ORDRE_SEGMENTS if s in g.index])
    g["part_clients"] = g["clients"] / g["clients"].sum()
    g["part_ca"] = g["ca"] / g["ca"].sum() if g["ca"].sum() else np.nan
    g["panier_moyen"] = g["ca"] / g["commandes"]
    g["regle"] = [SEGMENTS[s][0] for s in g.index]
    g["action"] = [SEGMENTS[s][1] for s in g.index]
    return g


def seuils_recence(r):
    """Bornes (jours) des quintiles de récence : {score: (min, max)} pour expliquer les scores dans l'interface."""
    if not len(r) or "R" not in r:
        return {}
    return {int(s): (int(x["recence_jours"].min()), int(x["recence_jours"].max())) for s, x in r.groupby("R")}


# ---------------------------------------------------------------- cohortes
def cohortes(t, debut, fin, etat=socle.TOUS, horizon=6):
    """Rétention par cohorte de mois du premier achat.

    - cohorte : mois du premier achat (commande livrée) du client ; seuls les mois COMPLETS de la période [debut, fin] sont des cohortes ;
    - M+k : part des clients de la cohorte qui ont acheté à nouveau (au moins une commande livrée) le k-ième mois après le premier achat ;
    - une case est vide tant que le mois M+k n'est pas complet dans les données (on ne conclut pas sur une période incomplète) ;
    - le rachat du même mois (M+0) est compté à part.
    Retourne (taux : DataFrame cohortes x M+1..M+horizon, tailles : Série, rachat_meme_mois : Série).
    """
    c = t["_commandes"]
    c = c[c["order_status"] == "delivered"]
    if etat and etat != socle.TOUS:
        c = c[c["customer_state"] == etat]
    e = socle.etat_des_mois(t)
    complets = [m for m in e.index if not e.loc[m, "incomplet"]]
    dernier = complets[-1] if complets else None
    mois = c["order_purchase_timestamp"].dt.to_period("M")
    d = pd.DataFrame({"client": c["customer_unique_id"].values, "mois": mois.values})
    premier = d.groupby("client")["mois"].min().rename("cohorte")
    d = d.join(premier, on="client").drop_duplicates(["client", "mois"])
    d["k"] = (d["mois"] - d["cohorte"]).apply(lambda x: x.n)
    liste = [m for m in socle.liste_mois(debut, fin) if m in e.index and not e.loc[m, "incomplet"]]
    cohs = [pd.Period(m, "M") for m in liste]
    tailles = d[d["k"] == 0].groupby("cohorte").size().reindex(cohs).fillna(0).astype(int)
    taux = pd.DataFrame(index=[str(p) for p in cohs], columns=[f"M+{k}" for k in range(1, horizon + 1)], dtype=float)
    for p in cohs:
        n = tailles[p]
        if n == 0:
            continue
        x = d[d["cohorte"] == p]
        for k in range(1, horizon + 1):
            if dernier is not None and (p + k) <= pd.Period(dernier, "M"):
                taux.loc[str(p), f"M+{k}"] = (x["k"] == k).sum() / n
    # rachat dans le même mois : clients de la cohorte avec 2 commandes distinctes le mois du premier achat
    cc = c.assign(_m=mois.values).merge(premier, left_on="customer_unique_id", right_index=True)
    cc = cc[cc["_m"] == cc["cohorte"]]
    nb = cc.groupby(["cohorte", "customer_unique_id"]).size()
    sm = (nb >= 2).groupby("cohorte").mean().reindex(cohs)
    meme = pd.Series(sm.values, index=[str(p) for p in cohs])
    tailles.index = [str(p) for p in tailles.index]
    return taux, tailles, meme


def delai_second_achat(t, etat=socle.TOUS):
    """Délai entre la première et la deuxième commande livrée, pour les clients qui ont recommandé.

    Retourne un dict : clients (nombre), mediane_jours, part_meme_jour (2e commande le même jour calendaire : souvent une commande scindée,
    pas un vrai réachat), part_meme_jour_ou_moins_d_une_heure.
    """
    c = t["_commandes"]
    c = c[c["order_status"] == "delivered"]
    if etat and etat != socle.TOUS:
        c = c[c["customer_state"] == etat]
    c = c.sort_values("order_purchase_timestamp")
    rang = c.groupby("customer_unique_id").cumcount()
    prem = c[rang == 0].set_index("customer_unique_id")["order_purchase_timestamp"]
    sec = c[rang == 1].set_index("customer_unique_id")["order_purchase_timestamp"]
    j = pd.concat([prem.rename("p"), sec.rename("s")], axis=1, join="inner")
    if not len(j):
        return {"clients": 0, "mediane_jours": float("nan"), "part_meme_jour": float("nan")}
    ecart = j["s"] - j["p"]
    return {"clients": int(len(j)), "mediane_jours": float(ecart.dt.total_seconds().median() / 86400),
            "part_meme_jour": float((j["p"].dt.normalize() == j["s"].dt.normalize()).mean())}
