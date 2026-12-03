"""Indicateurs logistiques (Personne 2, semaine 3) : délais, retards, taux de service, notes par vendeur.

Le module ne dépend que de ``src/etl/join.py`` (lecture des CSV nettoyés) : il s'utilise avec ``join.lire_toutes()``.

RÈGLES (provisoires : à aligner avec les définitions de ``indicators.py`` / ``03_kpi.ipynb`` de la Personne 1) :
- période : commandes achetées de janvier 2017 à août 2018 (les autres mois ont trop peu de commandes) ;
- population des délais et des retards : commandes au statut « delivered » AVEC une date de livraison (8 commandes livrées sans date sont exclues) ;
- délai total = date de livraison - date d'achat (jours) ;
- retard = date de livraison - date estimée ; une commande est « en retard » si ce nombre est strictement positif ;
- taux de service = part des commandes livrées arrivées à l'heure ou en avance ;
- étapes : préparation vendeur = remise au transporteur - achat ; transport = livraison - remise au transporteur. Une étape négative
  (date incohérente) est exclue du calcul de CETTE étape seulement, pas du délai total ;
- note : un seul avis par commande (le plus récent) ; une commande à plusieurs vendeurs compte pour chacun d'eux.
"""
import numpy as np
import pandas as pd

from src.etl import join

DEBUT_PERIODE = "2017-01-01"
FIN_PERIODE = "2018-09-01"          # borne exclue : on garde jusqu'à fin août 2018
MIN_COMMANDES_ETAT = 100
MIN_COMMANDES_VENDEUR = 30
FORCE_A_PRIORI = 20                 # « poids » de la note moyenne générale dans la note lissée (en nombre de commandes)

TRANCHES = ["À l'heure ou en avance", "Retard de 0 à 3 jours", "Retard de 3 à 7 jours", "Retard de plus de 7 jours"]


# --------------------------------------------------------------------------------------------- préparation
def preparer(t, debut=DEBUT_PERIODE, fin=FIN_PERIODE):
    """Une ligne par commande de la période, avec délais, retard, étapes, drapeaux de qualité et note.

    ``t`` : dict de DataFrames (``join.lire_toutes()``).
    """
    o = t["orders"].merge(t["customers"][["customer_id", "customer_unique_id", "customer_state"]], on="customer_id", how="left")
    o = o[(o["order_purchase_timestamp"] >= debut) & (o["order_purchase_timestamp"] < fin)].copy()
    j = 86400.0
    o["mois"] = o["order_purchase_timestamp"].dt.to_period("M").astype(str)
    o["livree"] = o["order_status"] == "delivered"
    o["livree_avec_date"] = o["livree"] & o["order_delivered_customer_date"].notna()
    o["delai_jours"] = (o["order_delivered_customer_date"] - o["order_purchase_timestamp"]).dt.total_seconds() / j
    o["delai_promis_jours"] = (o["order_estimated_delivery_date"] - o["order_purchase_timestamp"]).dt.total_seconds() / j
    o["retard_jours"] = (o["order_delivered_customer_date"] - o["order_estimated_delivery_date"]).dt.total_seconds() / j
    o["a_l_heure"] = o["retard_jours"] <= 0
    o["etape_vendeur_jours"] = (o["order_delivered_carrier_date"] - o["order_purchase_timestamp"]).dt.total_seconds() / j
    o["etape_transport_jours"] = (o["order_delivered_customer_date"] - o["order_delivered_carrier_date"]).dt.total_seconds() / j
    o["etape_vendeur_ok"] = o["etape_vendeur_jours"] >= 0
    o["etape_transport_ok"] = o["etape_transport_jours"] >= 0
    o = o.merge(join.avis_unique(t["order_reviews"]), on="order_id", how="left")
    return o.reset_index(drop=True)


def livraisons(o):
    """Commandes livrées avec une date de livraison : la population des délais et des retards."""
    return o[o["livree_avec_date"]].copy()


def tranche_retard(retard_jours):
    return pd.cut(retard_jours, bins=[-np.inf, 0, 3, 7, np.inf], labels=TRANCHES)


# --------------------------------------------------------------------------------------------- indicateurs globaux
def indicateurs(o):
    """Indicateurs logistiques globaux (dict)."""
    l = livraisons(o)
    v, tr = l[l["etape_vendeur_ok"]], l[l["etape_transport_ok"]]
    return {
        "commandes_periode": int(len(o)),
        "commandes_livrees": int(o["livree"].sum()),
        "taux_livraison": float(o["livree"].mean()),
        "livrees_sans_date": int((o["livree"] & ~o["livree_avec_date"]).sum()),
        "commandes_analysees": int(len(l)),
        "delai_moyen_jours": float(l["delai_jours"].mean()),
        "delai_median_jours": float(l["delai_jours"].median()),
        "delai_p90_jours": float(l["delai_jours"].quantile(0.9)),
        "delai_promis_moyen_jours": float(l["delai_promis_jours"].mean()),
        "avance_moyenne_jours": float((l["delai_promis_jours"] - l["delai_jours"]).mean()),
        "taux_retard": float((~l["a_l_heure"]).mean()),
        "taux_service": float(l["a_l_heure"].mean()),
        "taux_service_global": float((l["a_l_heure"].sum()) / len(o)),
        "retard_moyen_des_retards_jours": float(l.loc[~l["a_l_heure"], "retard_jours"].mean()),
        "part_retard_plus_7_jours": float((l["retard_jours"] > 7).mean()),
        "etape_vendeur_moyenne_jours": float(v["etape_vendeur_jours"].mean()),
        "etape_transport_moyenne_jours": float(tr["etape_transport_jours"].mean()),
        "etape_vendeur_exclues": int((~l["etape_vendeur_ok"]).sum()),
        "etape_transport_exclues": int((~l["etape_transport_ok"]).sum()),
        "note_moyenne": float(o["review_score"].mean()),
    }


def par_mois(o):
    l = livraisons(o)
    g = l.groupby("mois").agg(commandes=("order_id", "size"), delai_moyen=("delai_jours", "mean"), taux_retard=("a_l_heure", lambda s: 1 - s.mean()))
    return g.reset_index()


def par_etat(o, min_commandes=MIN_COMMANDES_ETAT):
    """Délai, retard, taux de service et note par État du client (États avec assez de livraisons)."""
    l = livraisons(o)
    g = l.groupby("customer_state").agg(commandes=("order_id", "size"), delai_moyen=("delai_jours", "mean"), delai_median=("delai_jours", "median"),
                                        taux_retard=("a_l_heure", lambda s: 1 - s.mean()), note_moyenne=("review_score", "mean"))
    g["taux_service"] = 1 - g["taux_retard"]
    v = l[l["etape_vendeur_ok"]].groupby("customer_state")["etape_vendeur_jours"].mean().rename("etape_vendeur")
    tr = l[l["etape_transport_ok"]].groupby("customer_state")["etape_transport_jours"].mean().rename("etape_transport")
    g = g.join(v).join(tr)
    return g[g["commandes"] >= min_commandes].sort_values("delai_moyen", ascending=False).reset_index()


def note_selon_retard(o):
    """Note moyenne et nombre d'avis selon l'importance du retard."""
    l = livraisons(o).dropna(subset=["review_score"])
    l["tranche"] = tranche_retard(l["retard_jours"])
    g = l.groupby("tranche", observed=True)["review_score"].agg(["mean", "count"]).reindex(TRANCHES)
    g["part_notes_1_2"] = l.groupby("tranche", observed=True)["review_score"].apply(lambda s: (s <= 2).mean()).reindex(TRANCHES)
    return g.rename(columns={"mean": "note_moyenne", "count": "avis"}).reset_index()


# --------------------------------------------------------------------------------------------- vendeurs
def paires_commande_vendeur(t, o):
    """Une ligne par couple (commande, vendeur) pour les commandes livrées avec date de la période.

    Une commande qui contient des articles de plusieurs vendeurs compte une fois pour chacun d'eux ; ``nb_vendeurs`` permet de les repérer.
    """
    l = livraisons(o)
    p = t["order_items"][["order_id", "seller_id"]].drop_duplicates()
    p = p.merge(l[["order_id", "delai_jours", "retard_jours", "a_l_heure", "review_score", "etape_vendeur_jours", "etape_vendeur_ok"]], on="order_id", how="inner")
    p["nb_vendeurs"] = p.groupby("order_id")["seller_id"].transform("nunique")
    return p


def note_lissee(n, moyenne, moyenne_generale, force=FORCE_A_PRIORI):
    """Note moyenne ramenée vers la moyenne générale quand le vendeur a peu de commandes (estimation bayésienne simple).

    note_lissee = (n x moyenne + force x moyenne_generale) / (n + force). Pour n grand, elle est égale à la note observée ;
    pour n petit, elle se rapproche de la moyenne générale.
    """
    return (n * moyenne + force * moyenne_generale) / (n + force)


def vendeurs(t, o, min_commandes=MIN_COMMANDES_VENDEUR, force=FORCE_A_PRIORI):
    """Tableau par vendeur : commandes, note moyenne (brute et lissée), retard, délais, part de notes 1-2."""
    p = paires_commande_vendeur(t, o)
    s = t["sellers"][["seller_id", "seller_state"]]
    notes = p.dropna(subset=["review_score"])
    mu = float(notes["review_score"].mean())
    g = p.groupby("seller_id").agg(commandes=("order_id", "size"), delai_moyen=("delai_jours", "mean"), taux_retard=("a_l_heure", lambda x: 1 - x.mean()),
                                   preparation_moyenne=("etape_vendeur_jours", lambda x: x[x >= 0].mean()), part_multi_vendeurs=("nb_vendeurs", lambda x: (x > 1).mean()))
    n = notes.groupby("seller_id")["review_score"].agg(avis="count", note_moyenne="mean", part_notes_1_2=lambda x: (x <= 2).mean())
    g = g.join(n).merge(s, on="seller_id", how="left")
    g["note_lissee"] = note_lissee(g["avis"].fillna(0), g["note_moyenne"].fillna(mu), mu, force)
    g["assez_de_commandes"] = g["commandes"] >= min_commandes
    return g.sort_values("commandes", ascending=False).reset_index(drop=True)


def classement(v, n=10, colonne="note_lissee"):
    """Meilleurs et moins bons vendeurs (parmi ceux qui ont assez de commandes)."""
    ok = v[v["assez_de_commandes"]].sort_values(colonne, ascending=False)
    return ok.head(n), ok.tail(n).iloc[::-1]


def correlation_retard_note(v):
    """Corrélation de rang (Spearman) entre taux de retard et note moyenne, vendeurs avec assez de commandes."""
    from scipy import stats
    ok = v[v["assez_de_commandes"]].dropna(subset=["note_moyenne", "taux_retard"])
    r, p = stats.spearmanr(ok["taux_retard"], ok["note_moyenne"])
    return {"rho": float(r), "p": float(p), "vendeurs": int(len(ok))}


# --------------------------------------------------------------------------------------------- export
def exporter(t, dossier, debut=DEBUT_PERIODE, fin=FIN_PERIODE):
    """Écrit les tableaux logistiques en CSV (entrées du tableau de bord, sans recalcul). Retourne la liste des fichiers."""
    from pathlib import Path
    dossier = Path(dossier)
    dossier.mkdir(parents=True, exist_ok=True)
    o = preparer(t, debut, fin)
    sorties = {
        "logistique_indicateurs.csv": pd.DataFrame(list(indicateurs(o).items()), columns=["indicateur", "valeur"]),
        "logistique_mois.csv": par_mois(o),
        "logistique_etat.csv": par_etat(o),
        "logistique_note_retard.csv": note_selon_retard(o),
        "logistique_vendeurs.csv": vendeurs(t, o),
    }
    for nom, df in sorties.items():
        df.to_csv(dossier / nom, index=False)
    return sorted(sorties)
