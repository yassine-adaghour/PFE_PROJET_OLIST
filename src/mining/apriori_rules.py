"""Règles d'association (semaine 4, Personne 2) : Apriori écrit à la main, support, confiance, lift, filtre et lecture des règles.

Dépend uniquement de ``src.etl.join`` (jointures de la semaine 2) ; aucune bibliothèque externe de fouille de règles.
Les paniers peuvent aussi venir de ``prepare_transactions.py`` (Personne 1) : toutes les fonctions acceptent une
``pd.Series`` de frozenset (un panier = un ensemble d'éléments).

Définitions (N = nombre de paniers) :
- support(A)        = n(A) / N               : part des paniers qui contiennent A ;
- confiance(A -> B) = n(A et B) / n(A)       : parmi les paniers avec A, part qui contiennent aussi B ;
- lift(A -> B)      = confiance / support(B) : > 1 : A et B apparaissent ensemble plus que si l'on tirait au hasard.

Deux dénominateurs possibles pour N, qui répondent à deux questions différentes :
- population : tous les paniers (y compris ceux à un seul élément) -> « achat conjoint plus fréquent que le hasard ? » ;
- conditionnel : seulement les paniers à 2 éléments ou plus -> « parmi les paniers mixtes ». Il gonfle le lift.
"""
import itertools
from collections import Counter

import numpy as np
import pandas as pd

from src.etl import join

STATUT_LIVRE = "delivered"
COLONNES_REGLES = ["antecedent", "consequent", "n", "n_a", "n_b", "support", "confiance", "lift", "levier"]


# ---------------------------------------------------------------- paniers
def construire_paniers(t, niveau="categorie", statut=STATUT_LIVRE, exclure=("unknown",)):
    """Un panier par commande livrée : ensemble des catégories (ou des produits) achetés.

    ``t`` : dictionnaire de tables (``join.lire_toutes``). ``exclure`` retire des éléments (« unknown » n'est pas une
    vraie catégorie). Une commande dont tous les articles sont exclus disparaît.
    """
    colonne = {"categorie": "categorie", "produit": "product_id"}[niveau]
    l = join.lignes_articles(t)
    l = l[l["order_status"] == statut]
    if exclure:
        l = l[~l[colonne].isin(exclure)]
    return l.groupby("order_id")[colonne].agg(frozenset)


def resume_paniers(paniers):
    """Nombre de paniers, nombre de paniers à 2 éléments ou plus, part, taille moyenne."""
    n = len(paniers)
    tailles = paniers.map(len)
    multi = int((tailles >= 2).sum())
    return {"paniers": n, "multi": multi, "part_multi": multi / n if n else 0.0,
            "taille_moyenne": float(tailles.mean()) if n else 0.0}


# ---------------------------------------------------------------- Apriori
def min_support_abs(min_support, n_paniers):
    """Convertit un support minimal (fraction) en nombre minimal de paniers (arrondi au-dessus, au moins 1)."""
    import math
    return max(1, math.ceil(min_support * n_paniers - 1e-12))


def apriori(paniers, min_support=None, min_n=None, taille_max=3):
    """Itemsets fréquents par niveaux. Donner ``min_support`` (fraction) OU ``min_n`` (nombre de paniers).

    Retourne (itemset, taille, n, support) trié par n décroissant. Règle d'élagage d'Apriori : un ensemble n'est
    candidat que si tous ses sous-ensembles de taille inférieure sont fréquents.
    """
    liste = [frozenset(b) for b in paniers]
    n_total = len(liste)
    if (min_support is None) == (min_n is None):
        raise ValueError("donner exactement un des deux : min_support ou min_n")
    seuil = min_n if min_n is not None else min_support_abs(min_support, n_total)
    compte = Counter(i for b in liste for i in b)
    niveau = {frozenset([i]): v for i, v in compte.items() if v >= seuil}
    resultat = dict(niveau)
    taille = 1
    while niveau and taille < taille_max:
        taille += 1
        candidats = set()
        for a, b in itertools.combinations(list(niveau), 2):
            u = a | b
            if len(u) == taille and all(frozenset(s) in niveau for s in itertools.combinations(u, taille - 1)):
                candidats.add(u)
        if not candidats:
            break
        cnt = Counter()
        for b in liste:
            if len(b) >= taille:
                for c in candidats:
                    if c <= b:
                        cnt[c] += 1
        niveau = {c: v for c, v in cnt.items() if v >= seuil}
        resultat.update(niveau)
    df = pd.DataFrame({"itemset": list(resultat.keys()), "n": list(resultat.values())})
    df["taille"] = df["itemset"].map(len)
    df["support"] = df["n"] / n_total if n_total else 0.0
    return df.sort_values(["n", "taille"], ascending=[False, True]).reset_index(drop=True)


def regles(itemsets, n_paniers, min_confiance=0.0, min_lift=0.0):
    """Règles A -> B (A et B disjoints) depuis les itemsets fréquents. ``n_paniers`` = dénominateur du support."""
    nb = dict(zip(itemsets["itemset"], itemsets["n"]))
    lignes = []
    for s, n_ab in nb.items():
        if len(s) < 2:
            continue
        for r in range(1, len(s)):
            for a in itertools.combinations(sorted(s), r):
                a = frozenset(a)
                b = s - a
                n_a, n_b = nb.get(a), nb.get(b)
                if not n_a or not n_b:
                    continue
                sup_ab, sup_a, sup_b = n_ab / n_paniers, n_a / n_paniers, n_b / n_paniers
                conf = sup_ab / sup_a
                lignes.append({"antecedent": ", ".join(sorted(a)), "consequent": ", ".join(sorted(b)), "n": n_ab, "n_a": n_a, "n_b": n_b,
                               "support": sup_ab, "confiance": conf, "lift": conf / sup_b,
                               "levier": sup_ab - sup_a * sup_b})
    df = pd.DataFrame(lignes, columns=COLONNES_REGLES)
    df = df[(df["confiance"] >= min_confiance) & (df["lift"] >= min_lift)]
    return df.sort_values(["lift", "n"], ascending=False).reset_index(drop=True)


def regles_population(paniers, min_n=30, min_confiance=0.0, min_lift=0.0, taille_max=2):
    """Règles avec le dénominateur POPULATION (tous les paniers). Les itemsets sont cherchés dans tous les paniers
    (les singletons servent au support de A et de B), puis les règles sont filtrées."""
    its = apriori(paniers, min_n=min_n, taille_max=taille_max)
    return regles(its, len(paniers), min_confiance=min_confiance, min_lift=min_lift)


def regles_conditionnelles(paniers, min_n=30, min_confiance=0.0, min_lift=0.0, taille_max=2):
    """Règles avec le dénominateur CONDITIONNEL (paniers à 2 éléments ou plus seulement). À ne pas confondre."""
    multi = paniers[paniers.map(len) >= 2]
    its = apriori(multi, min_n=min_n, taille_max=taille_max)
    return regles(its, len(multi), min_confiance=min_confiance, min_lift=min_lift)


# ---------------------------------------------------------------- filtre et lecture
def filtrer(r, n_min=30, lift_min=1.0, confiance_min=0.0, symetrique=True):
    """Garde les règles avec assez de paniers (n), un lift et une confiance suffisants.

    ``symetrique`` : pour une règle d'un seul élément de chaque côté, A -> B et B -> A ont le même lift ; on ne
    garde que l'une des deux (celle de plus forte confiance) pour ne pas compter deux fois la même association.
    """
    f = r[(r["n"] >= n_min) & (r["lift"] >= lift_min) & (r["confiance"] >= confiance_min)].copy()
    if symetrique and len(f):
        f["_cle"] = f.apply(lambda x: frozenset((x["antecedent"], x["consequent"])), axis=1)
        f = f.sort_values(["confiance"], ascending=False).drop_duplicates("_cle").drop(columns="_cle")
    return f.sort_values(["lift", "n"], ascending=False).reset_index(drop=True)


def _espaces(n):
    return f"{int(n):,}".replace(",", " ")


def interpreter(regle, n_paniers):
    """Phrase en français pour une règle (une ligne de ``regles``), avec la nuance qui s'impose."""
    r = regle
    sens = "plus" if r["lift"] > 1 else "moins"
    return (f"Parmi {_espaces(n_paniers)} paniers, {_espaces(r['n'])} contiennent « {r['antecedent']} » et « {r['consequent']} » "
            f"(support {r['support']:.3%}). Quand « {r['antecedent']} » est acheté, « {r['consequent']} » l'est aussi "
            f"dans {r['confiance']:.1%} des cas, soit {r['lift']:.1f} fois {sens} souvent que dans l'ensemble des paniers (lift). "
            f"Cela décrit des achats observés ensemble, pas une cause.")


def ajouter_lift_taille(r, paniers):
    """Ajoute le lift « ajusté à la taille des paniers » à un tableau de règles calculé sur TOUS les paniers.

    Le lift de population est écrasé par un fait mécanique : un panier à un seul élément ne peut pas contenir de paire.
    On compare le nombre observé de paniers contenant A et B à celui attendu si les éléments étaient répartis au hasard
    en respectant la taille de chaque panier et la popularité de chaque élément :
        attendu(A,B) = somme sur les paniers de s(s-1) * n_A * n_B / T^2   (s = taille du panier, T = total d'éléments),
    approximation valable pour de petits paniers. Colonnes ajoutées : attendu_taille, lift_taille = n / attendu_taille.
    """
    tailles = paniers.map(len).to_numpy(dtype=float)
    T = tailles.sum()
    somme = float((tailles * (tailles - 1)).sum())
    out = r.copy()
    out["attendu_taille"] = somme * out["n_a"] * out["n_b"] / T ** 2
    out["lift_taille"] = out["n"] / out["attendu_taille"]
    return out


def comparer_lifts(paniers, min_n=10, n_boot=500, seed=0):
    """Tableau des paires d'éléments (au moins ``min_n`` paniers) avec les trois lifts et l'intervalle bootstrap.

    Colonnes : n, n_a, n_b (tous paniers), lift_pop (tous les paniers), lift_cond (paniers à 2 éléments ou plus
    seulement, avec IC95 % bootstrap ic_bas / ic_haut), lift_taille (voir ``ajouter_lift_taille``). Ces trois nombres ne
    répondent pas à la même question : ils ne sont pas comparables entre eux, seul leur accord ou désaccord renseigne.
    """
    pop = ajouter_lift_taille(regles_population(paniers, min_n=min_n), paniers)
    pop = pop[pop["antecedent"] < pop["consequent"]].copy()          # une ligne par paire (a < b)
    multi = paniers[paniers.map(len) >= 2]
    lignes = []
    for _, x in pop.iterrows():
        a, b = x["antecedent"], x["consequent"]
        lift_c, bas, haut = ic_lift_bootstrap(multi, a, b, n_boot=n_boot, seed=seed)
        lignes.append({"a": a, "b": b, "n": int(x["n"]), "n_a": int(x["n_a"]), "n_b": int(x["n_b"]), "lift_pop": x["lift"],
                       "lift_cond": lift_c, "ic_bas": bas, "ic_haut": haut, "lift_taille": x["lift_taille"]})
    return pd.DataFrame(lignes, columns=["a", "b", "n", "n_a", "n_b", "lift_pop", "lift_cond", "ic_bas", "ic_haut", "lift_taille"]) \
        .sort_values("n", ascending=False).reset_index(drop=True)


def lift_paire(paniers, a, b):
    """Lift de population (tous les paniers) de la paire d'éléments a, b ; ``nan`` si l'un des deux est absent."""
    n = len(paniers)
    ia = paniers.map(lambda s: a in s).to_numpy()
    ib = paniers.map(lambda s: b in s).to_numpy()
    if not ia.any() or not ib.any():
        return float("nan")
    return float((ia & ib).mean() / (ia.mean() * ib.mean()))


def ic_lift_bootstrap(paniers, a, b, n_boot=1000, seed=0, niveau=0.95):
    """Intervalle bootstrap (paniers retirés avec remise) du lift de population de la paire (a, b).

    Retourne (lift, borne basse, borne haute). Un intervalle qui contient 1 : l'association n'est pas distinguable
    du hasard avec ces données. Les petites paires donnent des intervalles très larges.
    """
    ia = paniers.map(lambda s: a in s).to_numpy()
    ib = paniers.map(lambda s: b in s).to_numpy()
    n = len(ia)
    rng = np.random.default_rng(seed)
    lifts = []
    for _ in range(n_boot):
        idx = rng.integers(0, n, n)
        x, y = ia[idx], ib[idx]
        mx, my = x.mean(), y.mean()
        if mx > 0 and my > 0 and (x & y).any():
            lifts.append((x & y).mean() / (mx * my))
    lifts = np.array(lifts)
    alpha = (1 - niveau) / 2
    lift = (ia & ib).mean() / (ia.mean() * ib.mean())
    return float(lift), float(np.quantile(lifts, alpha)), float(np.quantile(lifts, 1 - alpha))


def exporter(r, chemin):
    """Écrit les règles dans un CSV (utf-8, séparateur virgule)."""
    r.to_csv(chemin, index=False)
    return chemin
