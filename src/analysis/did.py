"""
Pipeline Difference-in-Differences (DiD) pour le projet PFE Olist.

Exécution depuis la racine du projet :
    python -m src.analysis.did
ou, si le fichier est placé dans src/analysis :
    python src/analysis/did.py

Le script utilise les fonctions ETL existantes : lire_toutes() et lignes_articles().
Les données brutes ne sont jamais modifiées.
"""

from pathlib import Path
import sys
import warnings

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

# Permet l'import depuis la racine du projet même si le script est lancé directement.
CANDIDATS = [Path.cwd(), *Path.cwd().parents]
ROOT = next(
    (p for p in CANDIDATS if (p / "src" / "etl" / "join.py").exists()),
    None
)
if ROOT is None:
    raise FileNotFoundError(
        "Racine du projet introuvable. Lancez ce script depuis le dossier "
        "PFE_PROJET_OLIST ou placez-le dans src/analysis/."
    )

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.etl.join import lire_toutes, lignes_articles

# Import compatible avec les deux modes de lancement.
try:
    from .simulate_promo import simuler_promotion
except ImportError:
    from simulate_promo import simuler_promotion

warnings.filterwarnings("ignore", category=FutureWarning)

# ----------------------------- Paramètres ---------------------------------
CATEGORIE_TEST_SOUHAITEE = "health_beauty"
N_CONTROLES = 4
EFFET_PROMO = 0.20
BRUIT = 0.05
SEED = 42

EFFETS_A_TESTER = [0.05, 0.10, 0.20, 0.30]
BRUITS_A_TESTER = [0.00, 0.05, 0.10]
N_REPETITIONS = 20
SEUIL_SIGNIFICATIVITE = 0.05

DOSSIER_SORTIE = ROOT / "results" / "did"


def preparer_donnees():
    """Charge les données via l'ETL du projet et prépare le panel hebdomadaire."""
    tables = lire_toutes()
    df = lignes_articles(tables)

    colonnes_requises = {
        "order_status", "categorie", "order_purchase_timestamp", "price"
    }
    manquantes = colonnes_requises - set(df.columns)
    if manquantes:
        raise ValueError(f"Colonnes nécessaires absentes : {sorted(manquantes)}")

    df = df.copy()
    df["order_purchase_timestamp"] = pd.to_datetime(
        df["order_purchase_timestamp"], errors="coerce"
    )
    df["price"] = pd.to_numeric(df["price"], errors="coerce")

    df_did = df.loc[
        (df["order_status"] == "delivered")
        & df["categorie"].notna()
        & (df["categorie"].astype(str).str.lower() != "unknown")
        & df["order_purchase_timestamp"].notna()
        & df["price"].notna()
        & (df["price"] >= 0)
    ].copy()

    if df_did.empty:
        raise ValueError("Aucune ligne exploitable après le filtrage des données.")

    # Semaine commençant le lundi (période W-SUN).
    df_did["semaine"] = (
        df_did["order_purchase_timestamp"].dt.to_period("W-SUN").dt.start_time
    )

    panel_brut = (
        df_did.groupby(["semaine", "categorie"], as_index=False)["price"]
        .sum()
        .rename(columns={"price": "CA"})
    )

    semaines = pd.date_range(
        panel_brut["semaine"].min(),
        panel_brut["semaine"].max(),
        freq="7D"
    )
    categories = sorted(panel_brut["categorie"].unique())
    index_complet = pd.MultiIndex.from_product(
        [semaines, categories], names=["semaine", "categorie"]
    )

    panel = (
        panel_brut.set_index(["semaine", "categorie"])
        .reindex(index_complet, fill_value=0)
        .reset_index()
        .sort_values(["semaine", "categorie"])
    )

    semaines_uniques = np.array(sorted(panel["semaine"].unique()))
    if len(semaines_uniques) < 20:
        raise ValueError(
            "Il faut idéalement au moins 20 semaines de données pour cette analyse."
        )

    position_coupure = int(len(semaines_uniques) * 0.70)
    date_promo = pd.Timestamp(semaines_uniques[position_coupure])
    panel["post"] = (panel["semaine"] >= date_promo).astype(int)

    return panel, date_promo


def selectionner_groupes(panel, date_promo):
    """Choisit la catégorie test et les contrôles les plus proches avant promotion."""
    ca_large = panel.pivot(
        index="semaine", columns="categorie", values="CA"
    ).sort_index()
    semaines_pre = ca_large.index[ca_large.index < date_promo]
    totaux = ca_large.loc[semaines_pre].sum()

    if CATEGORIE_TEST_SOUHAITEE in ca_large.columns:
        categorie_test = CATEGORIE_TEST_SOUHAITEE
    else:
        categorie_test = totaux.idxmax()
        print(
            f"'{CATEGORIE_TEST_SOUHAITEE}' absente : "
            f"catégorie test choisie automatiquement = '{categorie_test}'."
        )

    serie_test = ca_large.loc[semaines_pre, categorie_test]
    moyenne_test = serie_test.mean()
    if moyenne_test <= 0:
        raise ValueError(
            "La catégorie test n'a pas de CA moyen positif avant la promotion."
        )
    indice_test = serie_test / moyenne_test

    scores = []
    for categorie in ca_large.columns:
        if categorie == categorie_test:
            continue
        serie = ca_large.loc[semaines_pre, categorie]
        moyenne = serie.mean()
        if moyenne <= 0:
            continue

        indice_controle = serie / moyenne
        correlation = indice_test.corr(indice_controle)
        rmse = np.sqrt(
            np.mean((indice_test.to_numpy() - indice_controle.to_numpy()) ** 2)
        )
        if pd.notna(correlation):
            score = correlation - 0.25 * rmse
            scores.append({
                "categorie": categorie,
                "correlation_pre": correlation,
                "rmse_normalise": rmse,
                "score_similarite": score
            })

    classement = pd.DataFrame(scores)
    if classement.empty:
        raise ValueError("Impossible de calculer la similarité des catégories contrôle.")

    classement = classement.sort_values(
        "score_similarite", ascending=False
    ).reset_index(drop=True)
    categories_controle = classement.head(N_CONTROLES)["categorie"].tolist()

    if len(categories_controle) < 2:
        raise ValueError("Pas assez de catégories contrôle exploitables.")

    return categorie_test, categories_controle, classement


def construire_analyse(panel, categorie_test, categories_controle):
    """Construit les groupes, le contrefactuel commun et le test de pré-tendance."""
    categories_analyse = [categorie_test] + categories_controle
    analyse = panel[panel["categorie"].isin(categories_analyse)].copy()
    analyse["treated"] = (analyse["categorie"] == categorie_test).astype(int)
    analyse["temps"] = analyse.groupby("categorie").cumcount()

    moyennes_pre = (
        analyse[analyse["post"] == 0]
        .groupby("categorie")["CA"].mean()
    )
    analyse["CA_normalise"] = analyse.apply(
        lambda ligne: (
            ligne["CA"] / moyennes_pre[ligne["categorie"]]
            if moyennes_pre[ligne["categorie"]] > 0 else np.nan
        ),
        axis=1
    )

    controle = analyse[analyse["treated"] == 0].copy()
    moyenne_controle_pre = controle.loc[
        controle["post"] == 0, "CA"
    ].mean()
    choc_hebdomadaire = (
        controle.groupby("semaine")["CA"].mean() - moyenne_controle_pre
    )

    choc_min = choc_hebdomadaire.min()
    niveau_min = moyennes_pre.min()
    facteur_echelle = 1.0
    if pd.notna(choc_min) and choc_min < 0:
        facteur_echelle = min(
            1.0, 0.95 * niveau_min / abs(choc_min)
        )
    choc_hebdomadaire = choc_hebdomadaire * facteur_echelle

    analyse["niveau_pre"] = analyse["categorie"].map(moyennes_pre)
    analyse["choc_commun"] = analyse["semaine"].map(choc_hebdomadaire)
    analyse["CA_contrefactuel"] = (
        analyse["niveau_pre"] + analyse["choc_commun"]
    )
    if (analyse["CA_contrefactuel"] < 0).any():
        raise ValueError("Le scénario contrefactuel contient des CA négatifs.")

    pre = analyse[analyse["post"] == 0].dropna(
        subset=["CA_normalise"]
    ).copy()
    modele_tendances = smf.ols(
        "CA_normalise ~ temps + treated + temps:treated",
        data=pre
    ).fit(cov_type="HC3")

    coef_pente = modele_tendances.params.get("temps:treated", np.nan)
    pvalue_pente = modele_tendances.pvalues.get("temps:treated", np.nan)

    return analyse, pre, coef_pente, pvalue_pente, facteur_echelle


def estimer_did(data):
    """Estime le coefficient DiD avec effets fixes de catégorie et de semaine."""
    modele = smf.ols(
        "CA_simule ~ treated:post + C(categorie) + C(semaine)",
        data=data
    ).fit(cov_type="HC1")

    terme = "treated:post"
    coef = modele.params[terme]
    pvalue = modele.pvalues[terme]
    ic_bas, ic_haut = modele.conf_int().loc[terme]

    ca_contrefactuel = data.loc[
        (data["treated"] == 1) & (data["post"] == 1),
        "CA_contrefactuel"
    ].mean()
    effet_relatif = coef / ca_contrefactuel if ca_contrefactuel > 0 else np.nan

    return modele, coef, pvalue, ic_bas, ic_haut, effet_relatif


def test_placebo(data, date_promo, pre):
    """Place un faux début de promotion au milieu de la période pré-promotion."""
    semaines_pre = np.array(sorted(pre["semaine"].unique()))
    if len(semaines_pre) < 8:
        raise ValueError("Pas assez de semaines avant promotion pour le placebo test.")

    date_placebo = pd.Timestamp(semaines_pre[len(semaines_pre) // 2])
    placebo = data[data["semaine"] < date_promo].copy()
    placebo["post_placebo"] = (
        placebo["semaine"] >= date_placebo
    ).astype(int)

    modele = smf.ols(
        "CA_simule ~ treated:post_placebo + C(categorie) + C(semaine)",
        data=placebo
    ).fit(cov_type="HC1")

    terme = "treated:post_placebo"
    return date_placebo, modele.params.get(terme, np.nan), modele.pvalues.get(terme, np.nan)


def analyser_robustesse(analyse):
    """Répète la simulation pour plusieurs effets et niveaux de bruit."""
    resultats = []
    for effet in EFFETS_A_TESTER:
        for bruit in BRUITS_A_TESTER:
            estimations = []
            pvalues = []
            for repetition in range(N_REPETITIONS):
                data_rep = simuler_promotion(
                    analyse,
                    effet=effet,
                    bruit=bruit,
                    seed=1000 + repetition
                )
                modele_rep = smf.ols(
                    "CA_simule ~ treated:post + C(categorie) + C(semaine)",
                    data=data_rep
                ).fit(cov_type="HC1")
                estimations.append(modele_rep.params["treated:post"])
                pvalues.append(modele_rep.pvalues["treated:post"])

            resultats.append({
                "effet_simule": effet,
                "bruit": bruit,
                "did_moyen": np.mean(estimations),
                "ecart_type_did": np.std(estimations, ddof=1),
                "taux_significativite": np.mean(
                    np.array(pvalues) < SEUIL_SIGNIFICATIVITE
                )
            })
    return pd.DataFrame(resultats)


def main():
    print("=== Analyse DiD — Projet Olist ===")
    print("Racine du projet :", ROOT)

    panel, date_promo = preparer_donnees()
    categorie_test, categories_controle, classement = selectionner_groupes(
        panel, date_promo
    )
    analyse, pre, coef_pente, pvalue_pente, facteur_echelle = construire_analyse(
        panel, categorie_test, categories_controle
    )

    analyse_simulee = simuler_promotion(
        analyse, effet=EFFET_PROMO, bruit=BRUIT, seed=SEED
    )

    moyennes = (
        analyse_simulee.groupby(["treated", "post"])["CA_simule"]
        .mean().unstack()
    )
    test_avant, test_apres = moyennes.loc[1, 0], moyennes.loc[1, 1]
    controle_avant, controle_apres = moyennes.loc[0, 0], moyennes.loc[0, 1]
    did_manuel = (
        (test_apres - test_avant) - (controle_apres - controle_avant)
    )

    modele_did, coef_did, pvalue_did, ic_bas, ic_haut, effet_relatif = (
        estimer_did(analyse_simulee)
    )
    date_placebo, coef_placebo, pvalue_placebo = test_placebo(
        analyse_simulee, date_promo, pre
    )
    robustesse = analyser_robustesse(analyse)

    synthese = pd.DataFrame([{
        "categorie_test": categorie_test,
        "categories_controle": ", ".join(categories_controle),
        "date_promotion_simulee": date_promo.date(),
        "effet_promotion_simule": EFFET_PROMO,
        "bruit_simule": BRUIT,
        "pvalue_tendances_paralleles": pvalue_pente,
        "did_estime": coef_did,
        "pvalue_did": pvalue_did,
        "intervalle_confiance_bas": ic_bas,
        "intervalle_confiance_haut": ic_haut,
        "coefficient_placebo": coef_placebo,
        "pvalue_placebo": pvalue_placebo
    }])

    DOSSIER_SORTIE.mkdir(parents=True, exist_ok=True)
    panel.to_csv(DOSSIER_SORTIE / "panel_hebdomadaire.csv", index=False)
    analyse_simulee.to_csv(
        DOSSIER_SORTIE / "panel_did_simule.csv", index=False
    )
    classement.to_csv(
        DOSSIER_SORTIE / "similarite_categories_controle.csv", index=False
    )
    robustesse.to_csv(DOSSIER_SORTIE / "robustesse_did.csv", index=False)
    synthese.to_csv(DOSSIER_SORTIE / "synthese_did.csv", index=False)

    print("\n--- Configuration ---")
    print("Catégorie test :", categorie_test)
    print("Catégories contrôle :", categories_controle)
    print("Date promotion simulée :", date_promo.date())
    print(f"Effet simulé : +{EFFET_PROMO:.0%} | Bruit : {BRUIT:.0%}")
    print("Facteur d'échelle des chocs :", round(facteur_echelle, 3))

    print("\n--- Tendances pré-promotion ---")
    print("Coefficient interaction temps:treated :", round(coef_pente, 4))
    print("P-value :", round(pvalue_pente, 6))

    print("\n--- DiD ---")
    print("DiD manuel :", round(did_manuel, 2))
    print("Coefficient DiD (régression) :", round(coef_did, 2))
    print("IC 95 % :", (round(ic_bas, 2), round(ic_haut, 2)))
    print("P-value :", f"{pvalue_did:.6g}")
    print("Effet relatif estimé :", f"{effet_relatif:.2%}")

    print("\n--- Placebo ---")
    print("Date placebo :", date_placebo.date())
    print("Coefficient :", round(coef_placebo, 2))
    print("P-value :", round(pvalue_placebo, 6))

    print("\n--- Robustesse ---")
    print(robustesse.to_string(index=False))

    print("\nExports enregistrés dans :", DOSSIER_SORTIE)
    print("Attention : la promotion est simulée. Ces résultats ne mesurent pas")
    print("l'effet causal d'une promotion réellement observée dans Olist.")


if __name__ == "__main__":
    main()
