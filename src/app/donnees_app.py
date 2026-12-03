"""Données et contenu des pages du tableau de bord (semaine 5, Personne 2).

Aucun appel à Streamlit ici : ce module calcule ce que chaque profil affiche (KPI, graphiques, tableaux, avertissements)
et ``app/main.py`` ne fait que l'afficher. On peut donc tout tester sans serveur.

Dépendances : ``src.etl.join`` (semaine 2), ``src.kpi.logistics`` (semaine 3), ``src.mining.apriori_rules`` (semaine 4), et
les exports CSV de ``reports/results/``. Le résultat DiD vient de la Personne 1 (``did_resultats.csv``, voir ``lire_did``).

Contenu d'une page (dict) : {"kpis": [(libellé, valeur, aide)], "graphiques": [{"titre", "type", "df", "lecture"}],
"tables": [(titre, DataFrame)], "avertissements": [str]}.  ``type`` : "ligne", "barres" ou "barres_h" ; ``df`` est indexé par
l'axe des x (ou des catégories) et ses colonnes sont les séries.
"""
from functools import lru_cache

import pandas as pd

from src.etl import config, join
from src.kpi import logistics as lg
from src.mining import apriori_rules as ar

PROFILS = ("Manager", "Logisticien", "Analyste")
DEBUT, FIN = "2017-01", "2018-08"          # période d'analyse (mois d'achat, inclus)
TOUS = "Tous les États"


def _espaces(v, decimales=0):
    return f"{v:,.{decimales}f}".replace(",", " ")


def _fr(v, decimales=1, suffixe=""):
    """Nombre au format français : virgule décimale, espace avant l'unité."""
    return f"{v:.{decimales}f}".replace(".", ",") + suffixe


def _fin_exclusive(fin_mois):
    return (pd.Period(fin_mois, "M") + 1).strftime("%Y-%m-01")


# ---------------------------------------------------------------- chargement
@lru_cache(maxsize=2)
def charger(dossier=None):
    """Lit les tables nettoyées une seule fois (dossier = None : data/processed)."""
    t = join.lire_toutes(dossier)
    t["_lignes"] = join.lignes_articles(t)
    t["_commandes"] = join.commandes_enrichies(t)
    return t


def mois_disponibles(t):
    c = t["_commandes"]
    p = c["order_purchase_timestamp"]
    m = p[(p >= f"{DEBUT}-01") & (p < _fin_exclusive(FIN))].dt.strftime("%Y-%m")
    return sorted(m.unique())


def etats_disponibles(t):
    return [TOUS] + sorted(t["customers"]["customer_state"].dropna().unique())


def _filtre(df, colonne_date, debut, fin, etat):
    d = df[(df[colonne_date] >= f"{debut}-01") & (df[colonne_date] < _fin_exclusive(fin))]
    if etat and etat != TOUS:
        d = d[d["customer_state"] == etat]
    return d


# ---------------------------------------------------------------- Manager
def kpi_manager(t, debut=DEBUT, fin=FIN, etat=TOUS):
    """CA (prix des articles, commandes livrées, hors transport), commandes livrées, panier moyen, clients, note moyenne."""
    c = _filtre(t["_commandes"], "order_purchase_timestamp", debut, fin, etat)
    liv = c[c["order_status"] == "delivered"]
    l = _filtre(t["_lignes"], "order_purchase_timestamp", debut, fin, etat)
    l = l[l["order_status"] == "delivered"]
    ca = float(l["price"].sum())
    avec_articles = l["order_id"].nunique()
    return {"ca": ca, "commandes_livrees": len(liv), "panier_moyen": ca / avec_articles if avec_articles else float("nan"),
            "clients": int(liv["customer_unique_id"].nunique()), "note_moyenne": float(liv["review_score"].mean()),
            "commandes_avec_articles": avec_articles}


def ca_mensuel(t, debut=DEBUT, fin=FIN, etat=TOUS):
    l = _filtre(t["_lignes"], "order_purchase_timestamp", debut, fin, etat)
    l = l[l["order_status"] == "delivered"]
    m = l.groupby(l["order_purchase_timestamp"].dt.strftime("%Y-%m"))["price"].sum().rename("CA (R$)")
    return m.to_frame()


def ca_par(t, colonne, debut=DEBUT, fin=FIN, etat=TOUS, n=10):
    """CA par catégorie (colonne='categorie') ou par État du client (colonne='customer_state'), les n premiers."""
    l = _filtre(t["_lignes"], "order_purchase_timestamp", debut, fin, etat)
    l = l[l["order_status"] == "delivered"]
    g = l.groupby(colonne)["price"].sum().sort_values(ascending=False)
    top = g.head(n).to_frame("CA (R$)")
    top["part du CA"] = top["CA (R$)"] / g.sum() if g.sum() else float("nan")
    return top


def page_manager(t, debut=DEBUT, fin=FIN, etat=TOUS):
    k = kpi_manager(t, debut, fin, etat)
    cats = ca_par(t, "categorie", debut, fin, etat)
    etats = ca_par(t, "customer_state", debut, fin, etat)
    tab = cats.reset_index().rename(columns={"categorie": "catégorie"})
    tab["CA (R$)"] = tab["CA (R$)"].map(lambda v: _espaces(v))
    tab["part du CA"] = tab["part du CA"].map(lambda v: f"{v:.1%}")
    avert = ["Le CA est la somme du prix des articles des commandes livrées (hors transport), par date d'achat.",
             "Le dernier mois de l'extraction (août 2018) peut être incomplet ; ne pas conclure à une baisse sur ce seul mois."]
    if etat != TOUS:
        avert.append(f"Filtre actif : clients de l'État {etat}.")
    return {"kpis": [("Chiffre d'affaires", f"{_espaces(k['ca'])} R$", "prix des articles, commandes livrées, hors transport"),
                     ("Commandes livrées", _espaces(k["commandes_livrees"]), "statut delivered"),
                     ("Panier moyen", f"{_espaces(k['panier_moyen'], 2).replace('.', ',')} R$", "CA / commandes livrées avec articles"),
                     ("Clients distincts", _espaces(k["clients"]), "customer_unique_id"),
                     ("Note moyenne", _fr(k["note_moyenne"], 2, " / 5"), "un avis par commande (le plus récent)")],
            "graphiques": [{"titre": "CA mensuel", "type": "ligne", "df": ca_mensuel(t, debut, fin, etat), "lecture": "CA livré par mois d'achat."},
                           {"titre": "CA par catégorie (10 premières)", "type": "barres_h", "df": cats[["CA (R$)"]], "lecture": "Poids des catégories dans le CA."},
                           {"titre": "CA par État du client (10 premiers)", "type": "barres_h", "df": etats[["CA (R$)"]], "lecture": "Concentration géographique du CA."}],
            "tables": [("Détail par catégorie", tab)], "avertissements": avert}


# ---------------------------------------------------------------- Logisticien
def donnees_logistique(t, debut=DEBUT, fin=FIN, etat=TOUS):
    o = lg.preparer(t, f"{debut}-01", _fin_exclusive(fin))
    if etat and etat != TOUS:
        o = o[o["customer_state"] == etat]
    return o


def page_logisticien(t, debut=DEBUT, fin=FIN, etat=TOUS):
    o = donnees_logistique(t, debut, fin, etat)
    ind = lg.indicateurs(o)
    mois = lg.par_mois(o).set_index("mois")
    etats = lg.par_etat(o, min_commandes=100)
    nr = lg.note_selon_retard(o)
    v = lg.vendeurs(t, o)
    avert = ["Règles provisoires : délai = livraison - achat ; retard = livraison - date estimée (> 0) ; livrées avec date de livraison.",
             "Un délai long n'est pas un retard : comparer le délai et le taux de retard par État.",
             "La note plus basse en cas de retard est une association, pas une cause démontrée."]
    if etat != TOUS:
        avert.append(f"Filtre actif : clients de l'État {etat}.")
    tables = []
    meil, pire = lg.classement(v, 10, "note_lissee") if len(v) else (v, v)
    if len(meil):
        cols = ["seller_id", "seller_state", "commandes", "note_moyenne", "note_lissee", "taux_retard"]
        tables += [("10 meilleurs vendeurs (note lissée, 30 commandes ou plus)", meil[cols].round(3).reset_index(drop=True)),
                   ("10 vendeurs les moins bien notés (note lissée, 30 commandes ou plus)", pire[cols].round(3).reset_index(drop=True))]
    else:
        avert.append("Aucun vendeur n'atteint 30 commandes avec ces filtres : classement non affiché.")
    graphiques = [{"titre": "Délai moyen par mois d'achat (jours)", "type": "ligne", "df": mois[["delai_moyen"]].rename(columns={"delai_moyen": "délai moyen (jours)"}), "lecture": "Évolution du délai de livraison."},
                  {"titre": "Taux de retard par mois", "type": "ligne", "df": (mois[["taux_retard"]] * 100).rename(columns={"taux_retard": "retard (%)"}), "lecture": "Part des livraisons après la date estimée."},
                  {"titre": "Note moyenne selon le retard", "type": "barres", "df": nr.set_index("tranche")[["note_moyenne"]].rename(columns={"note_moyenne": "note moyenne"}), "lecture": "Association entre retard et note."}]
    if len(etats):
        graphiques.insert(2, {"titre": "Délai moyen par État (jours, 100 commandes ou plus)", "type": "barres_h",
                              "df": etats.set_index("customer_state")[["delai_moyen"]].sort_values("delai_moyen", ascending=False).head(15).rename(columns={"delai_moyen": "délai moyen (jours)"}),
                              "lecture": "Les États du nord et du nord-est attendent le plus longtemps."})
    return {"kpis": [("Délai moyen", _fr(ind["delai_moyen_jours"], 1, " jours"), "livraison - achat"),
                     ("Taux de service", _fr(ind["taux_service"] * 100, 1, " %"), "à l'heure / livrées"),
                     ("Taux de retard", _fr(ind["taux_retard"] * 100, 1, " %"), "livraison après la date estimée"),
                     ("Retard moyen si retard", _fr(ind["retard_moyen_des_retards_jours"], 1, " jours"), "parmi les commandes en retard"),
                     ("Commandes analysées", _espaces(ind["commandes_analysees"]), "livrées avec date de livraison")],
            "graphiques": graphiques, "tables": tables, "avertissements": avert}


# ---------------------------------------------------------------- Analyste : Apriori et DiD
def lire_apriori(dossier=None):
    """Tableau des paires (n, lifts, IC) : lu dans apriori_paires_lifts.csv (semaine 4) ; recalculé s'il manque."""
    d = config.RESULTS if dossier is None else dossier
    f = d / "apriori_paires_lifts.csv"
    if f.exists():
        return pd.read_csv(f)
    t = charger()
    p = ar.construire_paniers(t)
    return ar.comparer_lifts(p, min_n=10, n_boot=500)


def filtrer_apriori(c, n_min=10, seulement_ic=True):
    """Garde les paires avec au moins n_min paniers (et, si demandé, un IC 95 % du lift conditionnel au-dessus de 1)."""
    f = c[c["n"] >= n_min]
    if seulement_ic:
        f = f[f["ic_bas"] > 1]
    return f.sort_values("lift_cond", ascending=False).reset_index(drop=True)


def phrase_paire(ligne, n_paniers, n_mixtes):
    """Phrase de lecture d'une paire : confiance sur tous les paniers (faible), lift et IC dans les paniers mixtes."""
    a, b = (ligne["a"], ligne["b"]) if ligne["n_a"] <= ligne["n_b"] else (ligne["b"], ligne["a"])
    n_a = min(ligne["n_a"], ligne["n_b"])
    return (f"Sur {_espaces(n_paniers)} paniers, {_espaces(ligne['n'])} contiennent « {a} » et « {b} ». Parmi les {_espaces(n_a)} paniers avec « {a} », "
            f"{_fr(ligne['n'] / n_a * 100, 1, ' %')} contiennent aussi « {b} » : la confiance est faible. Dans les {_espaces(n_mixtes)} paniers à plusieurs catégories, "
            f"les deux catégories sont ensemble {_fr(ligne['lift_cond'], 1)} fois plus souvent que si les catégories s'associaient au hasard "
            f"(lift conditionnel, IC 95 % de {_fr(ligne['ic_bas'], 1)} à {_fr(ligne['ic_haut'], 1)}). Cela décrit des achats observés ensemble, pas une cause.")


def lire_did(dossier=None):
    """Résultat DiD de la Personne 1 : reports/results/did_resultats.csv.

    Colonnes attendues : categorie, effet (hausse relative, 0,40 = +40 %), p_value (idéalement corrigée) ; optionnelles :
    ic_bas, ic_haut. À défaut, repli sur ``bf_reaction.csv`` (version précédente de l'analyse, p corrigée de Benjamini-Hochberg).
    Retourne (DataFrame normalisé ou None, source ou message).
    """
    d = config.RESULTS if dossier is None else dossier
    f = d / "did_resultats.csv"
    if f.exists():
        df = pd.read_csv(f)
        manque = {"categorie", "effet", "p_value"} - set(df.columns)
        if manque:
            return None, f"did_resultats.csv : colonnes manquantes {sorted(manque)}"
        return df, "did_resultats.csv (Personne 1)"
    g = d / "bf_reaction.csv"
    if g.exists():
        b = pd.read_csv(g)
        df = pd.DataFrame({"categorie": b["categorie"], "effet": b["reaction_relative"], "p_value": b["p_BH"]})
        return df, "bf_reaction.csv (analyse précédente ; en attente de did_resultats.csv de la Personne 1)"
    return None, "aucun résultat DiD trouvé dans reports/results/"


def page_analyste(t, n_min=10, seulement_ic=True, dossier=None):
    c = lire_apriori(dossier)
    f = filtrer_apriori(c, n_min, seulement_ic)
    p = ar.construire_paniers(t)
    res = ar.resume_paniers(p)
    f = f.copy()
    f["paire"] = f["a"] + " + " + f["b"]
    tab = f[["paire", "n", "lift_cond", "ic_bas", "ic_haut"]].round(2).rename(columns={"n": "paniers", "lift_cond": "lift", "ic_bas": "IC bas", "ic_haut": "IC haut"})
    avert = [f"Seuls {res['multi']} paniers sur {_espaces(res['paniers'])} ({_fr(res['part_multi'] * 100, 2, ' %')}) contiennent deux catégories ou plus : les règles reposent sur quelques dizaines de commandes.",
             "Une règle décrit des achats observés ensemble, pas une cause ; la confiance reste faible (11 % au plus sur tous les paniers).",
             "Le lift affiché est le lift conditionnel (paniers mixtes) ; le lift de population est presque toujours sous 1 pour une raison mécanique."]
    tables = [("Paires de catégories achetées ensemble", tab)]
    if len(f):
        tables.append(("Lecture de la première paire", pd.DataFrame({"phrase": [phrase_paire(f.iloc[0], res["paniers"], res["multi"])]})))
    did, source = lire_did(dossier)
    graphiques = []
    if len(f):
        graphiques.append({"titre": "Lift conditionnel des paires retenues", "type": "barres_h", "df": f.set_index("paire")[["lift_cond"]].rename(columns={"lift_cond": "lift"}).sort_values("lift"), "lecture": "Lift > 1 : achetées ensemble plus souvent que dans les autres paniers mixtes."})
    if did is not None:
        d = did.copy()
        d["effet (%)"] = d["effet"] * 100
        graphiques.append({"titre": "DiD : réaction relative des ventes autour du Black Friday (%)", "type": "barres_h", "df": d.set_index("categorie")[["effet (%)"]].sort_values("effet (%)"), "lecture": "Effet estimé par catégorie ; à lire avec la p-value corrigée."})
        td = did.copy()
        td["effet"] = (td["effet"] * 100).round(1).map(lambda v: f"{v:+.1f} %")
        td["p_value"] = td["p_value"].round(3)
        tables.append(("Résultat DiD par catégorie", td))
        avert.append(f"DiD : source {source}. Une p-value corrigée élevée = effet non distinguable du hasard ; vérifier la puissance avant de conclure.")
    else:
        avert.append(f"DiD non affiché : {source}.")
    return {"kpis": [("Paniers", _espaces(res["paniers"]), "commandes livrées, unknown exclue"),
                     ("Paniers mixtes", _espaces(res["multi"]), "2 catégories ou plus"),
                     ("Paires affichées", str(len(f)), f"au moins {n_min} paniers" + (", IC 95 % > 1" if seulement_ic else "")),
                     ("Plus fort lift", _fr(f["lift_cond"].max(), 1) if len(f) else "-", "lift conditionnel")],
            "graphiques": graphiques, "tables": tables, "avertissements": avert}


def construire_page(profil, t, debut=DEBUT, fin=FIN, etat=TOUS, n_min=10, seulement_ic=True, dossier=None):
    if profil == "Manager":
        return page_manager(t, debut, fin, etat)
    if profil == "Logisticien":
        return page_logisticien(t, debut, fin, etat)
    if profil == "Analyste":
        return page_analyste(t, n_min, seulement_ic, dossier)
    raise ValueError(f"profil inconnu : {profil}")
