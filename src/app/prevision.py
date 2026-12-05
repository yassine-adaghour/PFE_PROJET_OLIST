"""Prévision du CA mensuel et tests statistiques (page Analyste, A4).

Prévision : l'historique est court (une vingtaine de mois complets). Aucun modèle saisonnier n'est estimable avec moins de deux ans :
on compare donc quatre modèles simples par rétro-test (backtesting) et on garde celui qui se trompe le moins.
- naïf : le mois suivant = le dernier mois observé ;
- moyenne mobile : moyenne des 3 derniers mois ;
- tendance linéaire : droite ajustée par moindres carrés sur toute la série d'entraînement ;
- Holt : lissage exponentiel avec tendance (paramètres choisis sur la série d'entraînement).
Rétro-test (« rolling origin ») : pour chacun des derniers mois, on entraîne sur les mois précédents seulement, on prévoit ce mois, puis on compare
à la valeur réelle. L'erreur est le MAPE (erreur absolue moyenne en %). L'intervalle d'incertitude est approximatif (± 1,96 écart-type des erreurs
du rétro-test, qui grandit avec l'horizon).

Tests : différence de note entre livraisons à l'heure et en retard (Mann-Whitney, taille d'effet, intervalle bootstrap), corrélations de rang.
"""
import numpy as np
import pandas as pd

MIN_HISTORIQUE = 14       # mois complets minimum pour prévoir
N_RETRO = 6               # nombre de mois utilisés pour le rétro-test
Z95 = 1.96


# ---------------------------------------------------------------- modèles : prévoient h mois à partir d'un historique (tableau numpy)
def prevoir_naif(y, h=1):
    return np.repeat(y[-1], h)


def prevoir_moyenne_mobile(y, h=1, fenetre=3):
    return np.repeat(np.mean(y[-fenetre:]), h)


def prevoir_tendance(y, h=1):
    x = np.arange(len(y))
    pente, ord_ = np.polyfit(x, y, 1)
    return ord_ + pente * np.arange(len(y), len(y) + h)


def _holt_ajuste(y, alpha, beta):
    niveau, tendance = y[0], y[1] - y[0]
    sse = 0.0
    for v in y[1:]:
        prev = niveau + tendance
        sse += (v - prev) ** 2
        nouveau = alpha * v + (1 - alpha) * prev
        tendance = beta * (nouveau - niveau) + (1 - beta) * tendance
        niveau = nouveau
    return niveau, tendance, sse


def prevoir_holt(y, h=1):
    """Lissage exponentiel double (Holt), alpha et beta choisis sur une grille (erreur quadratique à un pas sur l'entraînement)."""
    meilleur = None
    for a in (0.2, 0.4, 0.6, 0.8):
        for b in (0.1, 0.3, 0.5):
            n, tr, sse = _holt_ajuste(y, a, b)
            if meilleur is None or sse < meilleur[0]:
                meilleur = (sse, n, tr)
    _, n, tr = meilleur
    return n + tr * np.arange(1, h + 1)


MODELES = {"Naïf (dernier mois)": prevoir_naif, "Moyenne mobile 3 mois": prevoir_moyenne_mobile, "Tendance linéaire": prevoir_tendance, "Holt (lissage avec tendance)": prevoir_holt}


def retro_test(y, n_test=N_RETRO):
    """Prévisions à 1 mois des ``n_test`` derniers mois par chaque modèle, entraînés uniquement sur le passé.

    Retourne (tableau des prévisions, tableau des erreurs en % par mois, MAPE par modèle).
    """
    y = np.asarray(y, dtype=float)
    n = len(y)
    prev = {nom: [] for nom in MODELES}
    for k in range(n - n_test, n):
        passe = y[:k]
        for nom, f in MODELES.items():
            prev[nom].append(float(f(passe, 1)[0]))
    reel = y[n - n_test:]
    prev = pd.DataFrame(prev)
    ape = prev.sub(reel, axis=0).abs().div(reel, axis=0) * 100
    return prev, ape, ape.mean()


def prevoir_ca(serie, horizon=3):
    """Prévoit le CA des ``horizon`` prochains mois depuis une Série mensuelle (index « AAAA-MM », mois complets seulement).

    Retourne un dict : ok, message, modele, mape, mape_naif, mape_par_modele, rmse, historique, prevision (DataFrame prevu, bas, haut), retro (DataFrame réel / prévu).
    """
    s = serie.dropna()
    if len(s) < MIN_HISTORIQUE:
        return {"ok": False, "message": f"Historique insuffisant : {len(s)} mois complets (minimum {MIN_HISTORIQUE}) pour prévoir et valider la prévision."}
    y = s.values.astype(float)
    n_test = min(N_RETRO, len(y) - 8)
    prev, ape, mape = retro_test(y, n_test)
    meilleur = mape.idxmin()
    reel = y[len(y) - n_test:]
    erreurs = prev[meilleur].values - reel
    rmse = float(np.sqrt(np.mean(erreurs ** 2)))
    f = MODELES[meilleur](y, horizon)
    mois = [str(pd.Period(s.index[-1], "M") + i) for i in range(1, horizon + 1)]
    marge = Z95 * rmse * np.sqrt(np.arange(1, horizon + 1))
    out = pd.DataFrame({"prévu": f, "bas": np.maximum(f - marge, 0), "haut": f + marge}, index=mois)
    retro = pd.DataFrame({"réel": reel, "prévu": prev[meilleur].values}, index=s.index[len(y) - n_test:])
    return {"ok": True, "message": "", "modele": meilleur, "mape": float(mape[meilleur]), "mape_naif": float(mape["Naïf (dernier mois)"]), "mape_par_modele": mape,
            "rmse": rmse, "historique": s, "prevision": out, "retro": retro, "n_test": n_test}


# ---------------------------------------------------------------- tests statistiques
def difference_notes(l, n_boot=2000, seed=0):
    """Compare la note des commandes livrées à l'heure et en retard.

    ``l`` : commandes livrées avec date, colonnes ``a_l_heure`` (bool) et ``review_score``. Retourne un dict (ou None s'il manque un groupe) :
    effectifs, notes moyennes et médianes, différence de moyennes avec intervalle bootstrap à 95 %, p-value de Mann-Whitney (bilatéral),
    taille d'effet (delta de Cliff : P(note à l'heure > note en retard) - P(note à l'heure < note en retard), entre -1 et 1).
    Le bootstrap utilise le fait que les notes sont des entiers de 1 à 5 : on tire les effectifs par note (loi multinomiale), ce qui est exact et rapide.
    """
    from scipy import stats
    d = l.dropna(subset=["review_score"])
    a = d.loc[d["a_l_heure"], "review_score"].astype(int).values
    b = d.loc[~d["a_l_heure"], "review_score"].astype(int).values
    if len(a) < 30 or len(b) < 30:
        return None
    u, p = stats.mannwhitneyu(a, b, alternative="two-sided")
    cliff = 2 * u / (len(a) * len(b)) - 1
    rng = np.random.default_rng(seed)
    notes = np.arange(1, 6)
    pa = np.bincount(a, minlength=6)[1:] / len(a)
    pb = np.bincount(b, minlength=6)[1:] / len(b)
    ma = rng.multinomial(len(a), pa, size=n_boot) @ notes / len(a)
    mb = rng.multinomial(len(b), pb, size=n_boot) @ notes / len(b)
    diff = ma - mb
    return {"n_heure": int(len(a)), "n_retard": int(len(b)), "moyenne_heure": float(a.mean()), "moyenne_retard": float(b.mean()),
            "mediane_heure": float(np.median(a)), "mediane_retard": float(np.median(b)), "difference": float(a.mean() - b.mean()),
            "ic_bas": float(np.quantile(diff, 0.025)), "ic_haut": float(np.quantile(diff, 0.975)), "p_value": float(p), "cliff": float(cliff)}


def taille_effet_texte(cliff):
    """Mot pour la taille d'effet (seuils usuels de Romano et al. pour le delta de Cliff : 0,147 / 0,33 / 0,474)."""
    a = abs(cliff)
    return "négligeable" if a < 0.147 else "faible" if a < 0.33 else "moyenne" if a < 0.474 else "forte"


def correlations(o, lignes):
    """Corrélations de rang (Spearman) avec la note : retard (jours), prix de la commande, frais de port / prix.

    ``o`` : commandes préparées (retard_jours, review_score) ; ``lignes`` : lignes d'articles des mêmes commandes. Retourne un DataFrame.
    """
    from scipy import stats
    l = o[o["livree_avec_date"]].dropna(subset=["review_score"])
    par_cmd = lignes.groupby("order_id").agg(prix=("price", "sum"), port=("freight_value", "sum"))
    par_cmd["ratio_port"] = par_cmd["port"] / par_cmd["prix"]
    j = l.merge(par_cmd, left_on="order_id", right_index=True, how="inner")
    out = []
    for nom, col in (("Retard de livraison (jours)", "retard_jours"), ("Prix des articles de la commande", "prix"), ("Frais de port / prix", "ratio_port")):
        x = j[[col, "review_score"]].replace([np.inf, -np.inf], np.nan).dropna()
        if len(x) < 30:
            continue
        rho, p = stats.spearmanr(x[col], x["review_score"])
        out.append({"variable": nom, "rho de Spearman": float(rho), "p-value": float(p), "commandes": int(len(x))})
    return pd.DataFrame(out)
