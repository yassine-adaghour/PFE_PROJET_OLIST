"""
Simulation d'une promotion pour l'analyse Difference-in-Differences (DiD).

Ce module construit la variable CA_simule à partir du scénario contrefactuel
préparé par did.py. Il ne modifie pas les données Olist d'origine.
"""

import numpy as np
import pandas as pd


def simuler_promotion(data, effet=0.20, bruit=0.05, seed=42):
    """
    Simule une promotion sur le groupe traité après la date de coupure.

    Paramètres
    ----------
    data : pandas.DataFrame
        Doit contenir CA_contrefactuel, treated et post.
    effet : float
        Effet simulé (0.20 = +20 %).
    bruit : float
        Écart-type du bruit multiplicatif (0.05 = 5 %).
    seed : int
        Graine aléatoire pour rendre la simulation reproductible.

    Retour
    ------
    pandas.DataFrame
        Copie des données avec CA_simule.
    """
    colonnes = {"CA_contrefactuel", "treated", "post"}
    manquantes = colonnes - set(data.columns)
    if manquantes:
        raise ValueError(
            "Colonnes manquantes pour la simulation : "
            + ", ".join(sorted(manquantes))
        )
    if effet < -1:
        raise ValueError("L'effet doit être supérieur ou égal à -100 %.")
    if bruit < 0:
        raise ValueError("Le bruit doit être positif ou nul.")

    resultat = data.copy()
    rng = np.random.default_rng(seed)

    bruit_aleatoire = rng.normal(0.0, bruit, size=len(resultat))
    facteur_bruit = np.maximum(0, 1 + bruit_aleatoire)

    resultat["CA_simule"] = (
        resultat["CA_contrefactuel"].to_numpy() * facteur_bruit
    )

    masque_promotion = (
        (resultat["treated"] == 1) & (resultat["post"] == 1)
    )
    resultat.loc[masque_promotion, "CA_simule"] *= (1 + effet)

    return resultat
