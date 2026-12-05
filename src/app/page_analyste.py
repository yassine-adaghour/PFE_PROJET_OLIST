"""Page Analyste : « Qui sont nos clients, restent-ils, que s'achète-t-il ensemble, et que peut-on prévoir ? » (A1 à A4 + DiD).

Sections : paniers d'achat (Apriori, semaine 4), segmentation RFM, rétention par cohortes, prévision et test statistique, effet de la promotion (DiD de la Personne 1).
Filtres : la période et l'État s'appliquent au RFM, aux cohortes et au test ; le seuil de paniers et l'IC règlent la section Apriori ; la prévision utilise tout
l'historique jusqu'à la fin de la période choisie.
"""
import numpy as np
import pandas as pd

from src.app import clients as cl
from src.app import formats as fm
from src.app import page_logisticien as pl
from src.app import prevision as pv
from src.app import socle
from src.app.socle import TOUS
from src.mining import apriori_rules as ar

MIN_PAIRE_PANIERS = 10
EXPLICATION_DID = ("La différence de différences (DiD) compare l'évolution des ventes d'une catégorie autour du Black Friday à l'évolution d'un groupe de référence "
                   "sur les mêmes dates ; la différence entre les deux évolutions est l'effet attribué à la promotion. Une p-value corrigée élevée signifie que l'effet "
                   "n'est pas distinguable du hasard.")


# ---------------------------------------------------------------- Apriori (semaine 4) : lecture des résultats
def lire_apriori(dossier=None, t=None):
    """Tableau des paires (n, lifts, IC) : lu dans apriori_paires_lifts.csv (semaine 4) ; recalculé s'il manque."""
    from src.etl import config
    d = config.RESULTS if dossier is None else dossier
    f = d / "apriori_paires_lifts.csv"
    if f.exists():
        return pd.read_csv(f)
    if t is None:
        from src.app import donnees_app
        t = donnees_app.charger()
    p = paniers(t)
    return ar.comparer_lifts(p, min_n=10, n_boot=500)


def paniers(t):
    """Paniers de catégories (calculés une fois par chargement)."""
    if "_paniers" not in t:
        t["_paniers"] = ar.construire_paniers(t)
    return t["_paniers"]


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
    return (f"Sur {fm.nombre(n_paniers)} paniers, {fm.nombre(ligne['n'])} contiennent « {a} » et « {b} ». Parmi les {fm.nombre(n_a)} paniers avec « {a} », "
            f"{fm.nombre(ligne['n'] / n_a * 100, 1, ' %')} contiennent aussi « {b} » : la confiance est faible. Dans les {fm.nombre(n_mixtes)} paniers à plusieurs catégories, "
            f"les deux catégories sont ensemble {fm.nombre(ligne['lift_cond'], 1)} fois plus souvent que si les catégories s'associaient au hasard "
            f"(lift conditionnel, IC 95 % de {fm.nombre(ligne['ic_bas'], 1)} à {fm.nombre(ligne['ic_haut'], 1)}). Cela décrit des achats observés ensemble, pas une cause.")


def couverture_paniers(t):
    """Part des commandes livrées à 1 article, à plusieurs articles d'une seule catégorie, et à plusieurs catégories. Retourne (dict, commandes livrées avec articles)."""
    l = t["_lignes"]
    l = l[(l["order_status"] == "delivered") & (l["categorie"] != "unknown")]      # même base que les paniers Apriori
    g = l.groupby("order_id").agg(articles=("order_item_id", "size"), categories=("categorie", "nunique"))
    n = len(g)
    return {"1 article": float((g["articles"] == 1).mean()), "plusieurs articles, 1 catégorie": float(((g["articles"] > 1) & (g["categories"] == 1)).mean()),
            "2 catégories ou plus": float((g["categories"] > 1).mean())}, n


def methodologie_apriori(c, res, n_min=MIN_PAIRE_PANIERS):
    """Texte (markdown) de l'encart méthodologie : définitions, formules, seuil, exemples de lecture calculés sur les résultats, limites."""
    f = filtrer_apriori(c, n_min, True)
    n, m = res["paniers"], res["multi"]
    lignes = [
        "**Définitions** (A et B : deux catégories ; N : nombre de paniers = commandes livrées ; n(A) : paniers contenant A)",
        "- **Support** de A et B = n(A et B) / N : part des paniers qui contiennent les deux.",
        "- **Confiance** A → B = n(A et B) / n(A) : parmi les paniers avec A, part de ceux qui contiennent aussi B.",
        "- **Lift** = Support(A et B) / (Support(A) × Support(B)) = n(A et B) × N / (n(A) × n(B)). Lift = 1 : association due au hasard ; lift > 1 : achetés ensemble plus souvent que le hasard ; lift < 1 : moins souvent.",
        f"- **Lift conditionnel** : même formule, mais calculée seulement sur les {fm.nombre(m)} paniers qui contiennent au moins 2 catégories. Avec une très grande majorité de paniers à une seule catégorie, le lift calculé sur tous les paniers est écrasé vers le bas pour une raison mécanique ; le lift conditionnel répond à la bonne question : « parmi les clients qui ont acheté plusieurs catégories, lesquelles vont ensemble ? ».",
        f"- **IC à 95 % du lift** : intervalle de bootstrap. On retire au hasard, avec remise, {fm.nombre(m)} paniers mixtes, on recalcule le lift, on recommence 500 fois ; l'intervalle va du 2,5e au 97,5e centile des lifts obtenus. Une paire est retenue si la borne basse est supérieure à 1 (association distincte du hasard).",
        f"**Seuil minimal** : au moins {n_min} paniers par paire. En dessous, un lift peut venir de quelques clients isolés ; on préfère ne pas l'afficher.",
    ]
    if len(f):
        a = f.iloc[0]
        lignes.append(f"**Exemple 1** : « {a['a']} » et « {a['b']} » ont un lift conditionnel de {fm.nombre(a['lift_cond'], 1)} : dans les paniers à plusieurs catégories, ces deux catégories sont achetées ensemble {fm.nombre(a['lift_cond'], 1)} fois plus souvent que si les choix étaient indépendants "
                      f"(IC 95 % de {fm.nombre(a['ic_bas'], 1)} à {fm.nombre(a['ic_haut'], 1)}, sur {fm.nombre(a['n'])} paniers).")
    ns = c[(c["n"] >= n_min) & (c["ic_bas"] <= 1)].sort_values("n", ascending=False)
    if len(ns):
        b = ns.iloc[0]
        lignes.append(f"**Exemple 2 (paire écartée)** : « {b['a']} » et « {b['b']} » ont un lift conditionnel de {fm.nombre(b['lift_cond'], 1)}, mais l'IC 95 % ({fm.nombre(b['ic_bas'], 1)} à {fm.nombre(b['ic_haut'], 1)}) contient 1 : on ne peut pas distinguer cette association du hasard, elle n'est pas affichée.")
    lignes.append(f"**Limite assumée** : seuls {fm.nombre(m)} paniers sur {fm.nombre(n)} ({fm.nombre(m / n * 100, 2, ' %')}) contiennent plusieurs catégories. Les règles reposent donc sur quelques dizaines de commandes : elles décrivent des achats observés ensemble, pas une cause, et doivent être testées avant toute décision commerciale.")
    return "\n".join(lignes)


def lire_did(dossier=None):
    """Résultat DiD de la Personne 1 : reports/results/did_resultats.csv.

    Colonnes attendues : categorie, effet (hausse relative, 0,40 = +40 %), p_value (idéalement corrigée) ; optionnelles : ic_bas, ic_haut.
    À défaut, repli sur ``bf_reaction.csv`` (version précédente de l'analyse, p corrigée de Benjamini-Hochberg).
    Retourne (DataFrame normalisé ou None, source ou message).
    """
    from src.etl import config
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


# ---------------------------------------------------------------- page
def page_analyste(t, n_min=10, seulement_ic=True, dossier=None, debut=socle.DEBUT, fin=socle.FIN, etat=TOUS,
                  categorie=socle.TOUTES_CATEGORIES, paiement=socle.TOUS_PAIEMENTS, statut=socle.TOUS_STATUTS):
    f0 = socle.normaliser_filtres(debut=debut, fin=fin, etat=etat, categorie=categorie, paiement=paiement, statut=statut)
    c = lire_apriori(dossier, t)
    f = filtrer_apriori(c, n_min, seulement_ic).copy()
    res = ar.resume_paniers(paniers(t))
    f["paire"] = f["a"] + " + " + f["b"]
    N = res["paniers"]
    f["support"] = f["n"] / N * 100
    f["confiance"] = f["n"] / f[["n_a", "n_b"]].min(axis=1) * 100
    tab = f[["paire", "n", "support", "confiance", "lift_cond", "ic_bas", "ic_haut"]].round(2).rename(
        columns={"n": "paniers", "support": "support (%)", "confiance": "confiance (%)", "lift_cond": "lift", "ic_bas": "IC bas", "ic_haut": "IC haut"})
    avert = [f"Seuls {res['multi']} paniers sur {fm.nombre(N)} ({fm.nombre(res['part_multi'] * 100, 2, ' %')}) contiennent deux catégories ou plus : les règles reposent sur quelques dizaines de commandes.",
             "Une règle décrit des achats observés ensemble, pas une cause ; la confiance reste faible (11 % au plus sur tous les paniers).",
             "Le lift affiché est le lift conditionnel (paniers mixtes) ; le lift de population est presque toujours sous 1 pour une raison mécanique."]
    g, tables, blocs, exports = [], [], [], []
    S1, S2, S3, S4, S5 = "Paniers d'achat", "Segmentation RFM", "Rétention", "Prévision et test", "Effet promotion (DiD)"
    # --- A1 : paniers
    blocs.append({"section": S1, "titre": "Méthodologie : support, confiance, lift, IC 95 %", "texte": methodologie_apriori(c, res, MIN_PAIRE_PANIERS), "ouvert": False})
    cov, n_cov = couverture_paniers(t)
    g.append({"section": S1, "titre": "Couverture : part des commandes selon le nombre d'articles", "type": "barres", "df": pd.DataFrame({"Part des commandes livrées (%)": [v * 100 for v in cov.values()]}, index=list(cov)),
              "x_label": "Type de commande", "y_label": "Part des commandes livrées (%)", "unite": "%",
              "lecture": f"Sur {fm.nombre(n_cov)} commandes livrées, {fm.pourcent(1 - cov['1 article'])} ont plusieurs articles mais seulement {fm.pourcent(cov['2 catégories ou plus'], 2)} plusieurs catégories : la base d'analyse des paniers est très étroite.",
              "definition": "Commandes livrées dont la catégorie est connue (la catégorie « unknown » est exclue, comme dans l'analyse Apriori)."})
    tables.append(("Paires de catégories achetées ensemble", tab, S1))
    if len(f):
        g.append({"section": S1, "titre": "Lift conditionnel des paires retenues", "type": "barres_h", "df": f.set_index("paire")[["lift_cond"]].rename(columns={"lift_cond": "Lift conditionnel"}).sort_values("Lift conditionnel"),
                  "x_label": "Lift conditionnel (1 = hasard)", "y_label": "Paire de catégories", "unite": "", "reference": ("Hasard (lift = 1)", 1.0), "lecture": "Lift > 1 : achetées ensemble plus souvent que dans les autres paniers mixtes.",
                  "definition": "Lift calculé sur les paniers contenant au moins deux catégories ; paires avec le nombre de paniers minimal choisi."})
        blocs.append({"section": S1, "titre": "Lecture de la première paire", "texte": phrase_paire(f.iloc[0], N, res["multi"]), "ouvert": True})
    # --- A2 : RFM
    sel = socle.selectionner(t, f0["debut"], f0["fin"], f0["etat"], f0["categorie"], f0["paiement"], f0["statut"])
    r = cl.rfm(sel)
    seg = cl.resume_segments(r)
    if len(seg):
        sh = seg[["clients"]].rename(columns={"clients": "Clients"})
        g.append({"section": S2, "titre": "Taille des segments de clients", "type": "barres", "df": sh, "x_label": "Segment", "y_label": "Nombre de clients", "unite": "",
                  "lecture": f"« {seg['clients'].idxmax()} » est le plus grand segment ({fm.pourcent(seg['part_clients'].max())} des clients). Champions et Fidèles (clients qui ont recommandé) ne font que {fm.pourcent(seg.reindex(['Champions', 'Fidèles'])['part_clients'].sum())} des clients.",
                  "definition": "Segments définis par les scores de récence (R) et de fréquence (F) : voir l'encart sur les règles."})
        dd = seg[["ca", "panier_moyen"]].rename(columns={"ca": "CA (R$)", "panier_moyen": "Panier moyen (R$)"})
        g.append({"section": S2, "titre": "CA et panier moyen par segment", "type": "double_axe", "df": dd, "x_label": "Segment", "y_label": "CA (R$)", "y2_label": "Panier moyen (R$)", "unite": "R$", "marqueurs": True,
                  "lecture": f"Le segment « {seg['ca'].idxmax()} » apporte {fm.pourcent(seg['part_ca'].max())} du CA ; les paniers moyens sont proches d'un segment à l'autre ({fm.nombre(seg['panier_moyen'].min(), 0)} à {fm.nombre(seg['panier_moyen'].max(), 0)} R$) : la valeur d'un segment vient surtout de sa taille.",
                  "definition": "CA = prix des articles des commandes livrées ; panier moyen = CA / commandes livrées du segment."})
        sev = cl.seuils_recence(r)
        txt = ["**Scores** : la récence (R) et le montant (M) sont notés de 1 à 5 par quintile de RANG (5 = meilleur : achat le plus récent, montant le plus élevé) ; la fréquence (F) vaut 1, 2 ou 3 (3 = 3 commandes ou plus). "
               "On n'utilise pas de quintiles pour F : 97 % des clients Olist n'achètent qu'une fois, les quintiles seraient tous égaux.",
               "**Récence en jours** (par score) : " + ", ".join(f"R{s} = {a} à {b} jours" for s, (a, b) in sorted(sev.items(), reverse=True)) + ".",
               "**Règles des segments** :"] + [f"- **{nom}** : {seg.loc[nom, 'regle']}. Action : {seg.loc[nom, 'action']}" for nom in seg.index]
        blocs.append({"section": S2, "titre": "Définition des segments et actions marketing", "texte": "\n".join(txt), "ouvert": True})
        tt = seg.reset_index().rename(columns={"segment": "segment", "clients": "clients", "commandes": "commandes", "ca": "CA (R$)", "recence_moyenne": "récence moyenne (j)", "part_clients": "part des clients (%)",
                                                "part_ca": "part du CA (%)", "panier_moyen": "panier moyen (R$)", "regle": "règle", "action": "action marketing"})
        tt["CA (R$)"], tt["récence moyenne (j)"], tt["panier moyen (R$)"] = tt["CA (R$)"].round(0), tt["récence moyenne (j)"].round(0), tt["panier moyen (R$)"].round(2)
        tt["part des clients (%)"], tt["part du CA (%)"] = (tt["part des clients (%)"] * 100).round(1), (tt["part du CA (%)"] * 100).round(1)
        tables.append(("Segments RFM", tt, S2))
        exports.append(("Clients par segment (CSV)", r.assign(montant=r["montant"].round(2)).rename(columns={"recence_jours": "recence_jours", "frequence": "frequence_commandes", "R": "score_R", "F": "score_F", "M": "score_M"}), "clients_par_segment.csv", S2))
    else:
        avert.append("RFM : aucune commande livrée avec ces filtres.")
    # --- A3 : cohortes
    taux, tailles, meme = cl.cohortes(t, f0["debut"], f0["fin"], f0["etat"])
    second = cl.delai_second_achat(t, f0["etat"])
    k = {}
    if len(taux) and taux.notna().any().any():
        moyens = taux.mean(skipna=True)
        k = {"M+1": float(moyens.get("M+1", np.nan)), "M+3": float(moyens.get("M+3", np.nan)), "M+6": float(moyens.get("M+6", np.nan))}
        hm = (taux * 100).dropna(how="all")
        hm.index = [f"{i} (n={fm.nombre(tailles[i])})" for i in hm.index]
        g.append({"section": S3, "titre": "Rétention par cohorte : part des clients qui rachètent k mois après leur premier achat", "type": "heatmap", "df": hm, "format": "{:.2f}", "x_label": "Mois après le premier achat",
                  "y_label": "Cohorte (mois du premier achat, taille)", "unite": "%",
                  "lecture": f"Le taux de retour moyen est de {fm.nombre(k['M+1'] * 100, 2, ' %')} à M+1, {fm.nombre(k['M+3'] * 100, 2, ' %')} à M+3 et {fm.nombre(k['M+6'] * 100, 2, ' %')} à M+6 : moins d'un client sur cent revient dans un mois donné. Cases vides : mois pas encore complet dans les données.",
                  "definition": "Cohorte = clients dont le premier achat livré a lieu ce mois-là. Case = part de la cohorte ayant au moins une commande livrée le mois indiqué."})
        moy = (moyens * 100).to_frame("Taux de retour moyen (%)")
        g.append({"section": S3, "titre": "Taux de retour moyen selon le nombre de mois écoulés", "type": "barres", "df": moy, "x_label": "Mois après le premier achat", "y_label": "Part des clients qui rachètent (%)", "unite": "%",
                  "lecture": "La courbe est plate et très basse : il n'y a pas de rythme de réachat identifiable. Moyenne des cohortes pour lesquelles le mois est observable.", "definition": "Moyenne simple des cohortes observables à chaque horizon."})
        tt = taux.mul(100).round(2).reset_index().rename(columns={"index": "cohorte"})
        tt.insert(1, "clients", [int(tailles[i]) for i in taux.index])
        tt.insert(2, "rachat le même mois (%)", (meme.reindex(taux.index) * 100).round(2).values)
        tables.append(("Rétention par cohorte (%)", tt, S3))
        txt = [f"**Conclusion** : le taux de clients récurrents d'Olist est très bas ({fm.pourcent(((t['_commandes'].query('order_status == \"delivered\"').groupby('customer_unique_id').size() >= 2).mean()))} des clients ont plus d'une commande livrée). C'est un résultat en soi : sur cette place de marché, la plupart des clients achètent une fois ; la fidélisation est le principal levier de croissance non exploité.",
               f"**Nuance importante** : parmi les {fm.nombre(second['clients'])} clients qui ont recommandé, {fm.pourcent(second['part_meme_jour'], 0)} ont passé leur deuxième commande le MÊME JOUR que la première. Il s'agit probablement de commandes scindées (panier réparti en plusieurs commandes), pas d'un vrai réachat : le vrai taux de réachat est plus bas que le taux de clients récurrents. Délai médian entre la première et la deuxième commande : {fm.nombre(second['mediane_jours'], 0)} jours."]
        blocs.append({"section": S3, "titre": "Interprétation", "texte": "\n\n".join(txt), "ouvert": True})
    else:
        avert.append("Cohortes : pas assez de mois complets dans la période choisie.")
    # --- A4 : prévision et test
    f_prev = {**f0, "debut": socle.DEBUT, "categorie": socle.TOUTES_CATEGORIES, "paiement": socle.TOUS_PAIEMENTS, "statut": socle.TOUS_STATUTS}
    from src.app import page_manager as pm
    sel_prev = socle.selectionner(t, f_prev["debut"], f_prev["fin"], f_prev["etat"])
    ser = pm.serie_mensuelle(t, sel_prev)
    hist = ser.loc[~ser["incomplet"], "ca"]
    pr = pv.prevoir_ca(hist, 3)
    mape = None
    if pr["ok"]:
        mape = pr["mape"]
        obs = pr["historique"].rename("Observé").to_frame()
        full = pd.concat([obs, pr["prevision"].rename(columns={"prévu": "Prévu", "bas": "Intervalle bas", "haut": "Intervalle haut"})])
        full["Rétro-test (prévu à 1 mois)"] = pr["retro"]["prévu"].reindex(full.index)
        mp = pr["mape_par_modele"].sort_values()
        simple = pr["modele"].startswith("Naïf")
        lect = (f"Modèle retenu : {pr['modele']} (MAPE de {fm.nombre(pr['mape'], 1, ' %')} sur les {pr['n_test']} derniers mois" + ("" if simple else f" ; le modèle naïf fait {fm.nombre(pr['mape_naif'], 1, ' %')}") + "). "
                f"Prévision : environ {fm.monnaie_courte(pr['prevision']['prévu'].iloc[0])} le mois prochain, intervalle approximatif de {fm.monnaie_courte(pr['prevision']['bas'].iloc[0])} à {fm.monnaie_courte(pr['prevision']['haut'].iloc[0])}. "
                + ("Aucun modèle plus élaboré ne fait mieux : depuis début 2018, le CA mensuel s'est stabilisé. " if simple else "") +
                f"Historique court ({len(pr['historique'])} mois complets) : pas de saisonnalité estimable, donc le pic de novembre (Black Friday) ne peut pas être prévu.")
        g.append({"section": S4, "titre": "Prévision du CA mensuel avec intervalle d'incertitude", "type": "prevision", "df": full, "x_label": "Mois d'achat", "y_label": "CA (R$)", "unite": "R$", "lecture": lect,
                  "definition": "Rétro-test : pour chacun des derniers mois, le modèle est entraîné sur les mois précédents seulement, puis comparé à la valeur réelle. MAPE = erreur absolue moyenne en %. Intervalle approximatif : ± 1,96 écart-type des erreurs du rétro-test, élargi avec l'horizon."})
        tables.append(("Erreur de prévision par modèle (MAPE, %)", mp.round(2).rename("MAPE (%)").reset_index().rename(columns={"index": "modèle"}), S4))
        blocs.append({"section": S4, "titre": "La prévision en langage clair", "texte": (
            f"On a prévu le CA de chaque mois récent en n'utilisant que les mois précédents, puis comparé à la réalité. L'erreur moyenne du meilleur modèle est de {fm.nombre(pr['mape'], 1, ' %')} : "
            f"la prévision du mois suivant se trompe en moyenne de ce pourcentage. L'intervalle donne une fourchette plausible, pas une garantie. "
            f"Avec seulement {len(pr['historique'])} mois d'historique, on ne peut pas apprendre la saisonnalité : toute prévision pour novembre sous-estimerait le Black Friday."), "ouvert": False})
    else:
        avert.append(pr["message"])
    o = pl.commandes_logistique(t, pl.selection_logistique(t, f0["debut"], f0["fin"], f0["etat"], f0["categorie"], f0["paiement"]))
    l = o[o["livree_avec_date"]]
    dn = pv.difference_notes(l)
    ecart = None
    if dn:
        ecart = dn["difference"]
        a = l.dropna(subset=["review_score"])
        dist = pd.DataFrame({"À l'heure (%)": a[a["a_l_heure"]]["review_score"].round().astype(int).value_counts(normalize=True).reindex(range(1, 6)).fillna(0) * 100,
                             "En retard (%)": a[~a["a_l_heure"]]["review_score"].round().astype(int).value_counts(normalize=True).reindex(range(1, 6)).fillna(0) * 100})
        dist.index = [f"{i} ★" for i in dist.index]
        p_txt = "p < 0,001" if dn["p_value"] < 0.001 else f"p = {fm.nombre(dn['p_value'], 3)}"
        g.append({"section": S4, "titre": "Distribution des notes : livraisons à l'heure et en retard", "type": "barres", "df": dist, "x_label": "Note", "y_label": "Part des commandes du groupe (%)", "unite": "%",
                  "lecture": f"Livrées à l'heure : note moyenne {fm.nombre(dn['moyenne_heure'], 2)} (n = {fm.nombre(dn['n_heure'])}) ; en retard : {fm.nombre(dn['moyenne_retard'], 2)} (n = {fm.nombre(dn['n_retard'])}). Différence de {fm.nombre(dn['difference'], 2)} point(s), IC 95 % de {fm.nombre(dn['ic_bas'], 2)} à {fm.nombre(dn['ic_haut'], 2)} ; test de Mann-Whitney {p_txt} ; taille d'effet {pv.taille_effet_texte(dn['cliff'])} (delta de Cliff = {fm.nombre(dn['cliff'], 2)}).",
                  "definition": "Mann-Whitney : test non paramétrique de la différence entre deux distributions de notes (adapté à des notes ordinales). Delta de Cliff : probabilité qu'une note à l'heure soit plus haute qu'une note en retard, moins la probabilité inverse (entre -1 et 1). IC : bootstrap à 95 % de la différence de moyennes."})
        tt = pd.DataFrame([("Commandes livrées à l'heure (avec note)", fm.nombre(dn["n_heure"])), ("Commandes en retard (avec note)", fm.nombre(dn["n_retard"])),
                           ("Note moyenne à l'heure", fm.nombre(dn["moyenne_heure"], 2)), ("Note moyenne en retard", fm.nombre(dn["moyenne_retard"], 2)),
                           ("Médiane à l'heure / en retard", f"{fm.nombre(dn['mediane_heure'], 0)} / {fm.nombre(dn['mediane_retard'], 0)}"),
                           ("Différence de moyennes (IC 95 %)", f"{fm.nombre(dn['difference'], 2)} ({fm.nombre(dn['ic_bas'], 2)} à {fm.nombre(dn['ic_haut'], 2)})"),
                           ("p-value de Mann-Whitney", "< 0,001" if dn["p_value"] < 0.001 else fm.nombre(dn["p_value"], 3)),
                           ("Taille d'effet (delta de Cliff)", f"{fm.nombre(dn['cliff'], 2)} ({pv.taille_effet_texte(dn['cliff'])})")], columns=["mesure", "valeur"])
        tables.append(("Test statistique : note selon le retard", tt, S4))
        lignes_cmd = sel.lignes[sel.lignes["order_id"].isin(o["order_id"])]
        cor = pv.correlations(o, lignes_cmd)
        if len(cor):
            cor2 = cor.copy()
            cor2["rho de Spearman"] = cor2["rho de Spearman"].round(3)
            cor2["p-value"] = cor2["p-value"].map(lambda p: "< 0,001" if p < 0.001 else fm.nombre(p, 3))
            tables.append(("Corrélations de rang avec la note", cor2, S4))
        blocs.append({"section": S4, "titre": "Le test en langage clair", "texte": (
            f"Question : les clients livrés en retard notent-ils moins bien ? Réponse : oui, nettement. En moyenne {fm.nombre(dn['difference'], 2)} point(s) de moins sur 5, et la différence est très peu probablement due au hasard ({p_txt}). "
            f"L'effet est {pv.taille_effet_texte(dn['cliff'])} : dans {fm.pourcent((1 + dn['cliff']) / 2, 0)} des comparaisons deux à deux, la note de la livraison à l'heure est supérieure ou égale (en comptant les égalités pour moitié). "
            f"Attention : c'est une association observée ; d'autres facteurs (produit, vendeur) peuvent jouer. Les corrélations de rang montrent que le retard est de loin le facteur le plus lié à la note parmi ceux testés (prix et frais de port ont une relation très faible)."), "ouvert": False})
    else:
        avert.append("Test statistique : trop peu de commandes à l'heure ou en retard avec une note pour les filtres choisis.")
    # --- DiD
    did, source = lire_did(dossier)
    if did is not None:
        d = did.copy()
        d["effet (%)"] = d["effet"] * 100
        g.append({"section": S5, "titre": "DiD : réaction relative des ventes autour du Black Friday (%)", "type": "barres_h", "df": d.set_index("categorie")[["effet (%)"]].sort_values("effet (%)"), "x_label": "Effet estimé (%)", "y_label": "Catégorie", "unite": "%",
                  "lecture": "Effet estimé par catégorie ; à lire avec la p-value corrigée.", "definition": EXPLICATION_DID})
        td = did.copy()
        td["effet"] = (td["effet"] * 100).round(1).map(lambda v: f"{v:+.1f} %")
        td["p_value"] = td["p_value"].round(3)
        tables.append(("Résultat DiD par catégorie", td, S5))
        blocs.append({"section": S5, "titre": "Comment lire le DiD", "texte": EXPLICATION_DID, "ouvert": False})
        avert.append(f"DiD : source {source}. Une p-value corrigée élevée = effet non distinguable du hasard ; vérifier la puissance avant de conclure.")
    else:
        avert.append(f"DiD non affiché : {source}.")
    kpis = [("Paniers", fm.nombre(N), "commandes livrées, unknown exclue"),
            ("Paniers mixtes", fm.nombre(res["multi"]), "2 catégories ou plus"),
            ("Paires affichées", str(len(f)), f"au moins {n_min} paniers" + (", IC 95 % > 1" if seulement_ic else "")),
            ("Plus fort lift", fm.nombre(f["lift_cond"].max(), 1) if len(f) else "-", "lift conditionnel"),
            ("Clients segmentés", fm.nombre(len(r)), "clients uniques avec au moins une commande livrée dans la période"),
            ("Retour à M+1", fm.nombre(k["M+1"] * 100, 2, " %") if k else "n/a", "part des clients qui rachètent le mois suivant leur premier achat (moyenne des cohortes)"),
            ("Erreur de prévision (MAPE)", fm.nombre(mape, 1, " %") if mape is not None else "n/a", "erreur moyenne du rétro-test à 1 mois, modèle retenu"),
            ("Note : à l'heure - en retard", (f"+{fm.nombre(ecart, 2)} pt") if ecart is not None else "n/a", "note moyenne des livraisons à l'heure moins celle des livraisons en retard (sur 5)")]
    themes = [("Paniers d'achat", kpis[:4]), ("Clients", kpis[4:6]), ("Prévision et test", kpis[6:])]
    sections = [S1, S2, S3, S4] + ([S5] if did is not None else [])
    resume = (f"Filtres actifs : période {f0['debut']} à {f0['fin']}" + (f" ; clients de l'État {socle.nom_etat(f0['etat'])}" if f0["etat"] != TOUS else "") +
              f". {fm.nombre(len(sel.commandes))} commandes concernées. Paniers et DiD : toutes les commandes livrées (période et État sans effet) ; "
              f"prévision : historique complet jusqu'à {f0['fin']}.")
    return {"kpis": kpis, "kpi_extras": {}, "kpi_themes": themes, "comparaison": "", "graphiques": g, "tables": tables, "avertissements": avert, "blocs": blocs, "exports": exports,
            "sections": sections, "constats": [], "recommandations": [], "resume_filtres": resume, "vide": False}
