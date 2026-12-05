"""Page « Qualité des données » (T2) : volumétrie, valeurs manquantes, doublons, incohérences, traitements appliqués, périodes incomplètes.

Tous les chiffres sont calculés sur les tables lues dans ``data/processed`` (données nettoyées). Cette page CONTRÔLE ; elle ne modifie rien.
Le journal de nettoyage de la Personne 1 (``journal_nettoyage.csv``) est affiché s'il existe ; sinon la page le signale.
"""
import pandas as pd

from src.app import formats as fm
from src.app import socle
from src.etl import config
from src.kpi import logistics as lg


def volumetrie(t):
    """Une ligne par table : lignes, colonnes, valeurs manquantes (%)."""
    rows = []
    for nom in config.TABLES:
        d = t[nom]
        rows.append({"table": nom, "lignes": int(len(d)), "colonnes": int(d.shape[1]), "valeurs manquantes (%)": round(float(d.isna().sum().sum() / max(d.size, 1) * 100), 2)})
    return pd.DataFrame(rows)


def manquants(t):
    """Colonnes ayant des valeurs manquantes : table, colonne, nombre, part (%)."""
    rows = []
    for nom in config.TABLES:
        d = t[nom]
        for col, n in d.isna().sum().items():
            if n:
                rows.append({"table": nom, "colonne": col, "manquantes": int(n), "part (%)": round(n / len(d) * 100, 2)})
    return pd.DataFrame(rows, columns=["table", "colonne", "manquantes", "part (%)"]).sort_values("part (%)", ascending=False).reset_index(drop=True)


def doublons(t):
    """Doublons de clé primaire (clé de config.CLES_PRIMAIRES) et de lignes entières, par table."""
    rows = []
    for nom in config.TABLES:
        d = t[nom]
        cle = config.CLES_PRIMAIRES.get(nom)
        rows.append({"table": nom, "clé": ", ".join(cle) if cle else "(aucune : clé artificielle)", "doublons de clé": int(d.duplicated(cle).sum()) if cle else 0,
                     "lignes identiques": int(d.duplicated().sum())})
    return pd.DataFrame(rows)


def incoherences(t):
    """Contrôles de cohérence : (contrôle, lignes concernées, base, part %, décision). La décision décrit ce que fait le tableau de bord."""
    o, it, pay, rev = t["orders"], t["order_items"], t["order_payments"], t["order_reviews"]
    a, ap, tr, li, es = (o["order_purchase_timestamp"], o["order_approved_at"], o["order_delivered_carrier_date"], o["order_delivered_customer_date"], o["order_estimated_delivery_date"])
    liv = o["order_status"] == "delivered"
    q3, q1 = it["price"].quantile(0.75), it["price"].quantile(0.25)
    f3, f1 = it["freight_value"].quantile(0.75), it["freight_value"].quantile(0.25)
    totaux = it.groupby("order_id").agg(p=("price", "sum"), f=("freight_value", "sum")).join(pay.groupby("order_id")["payment_value"].sum(), how="inner")
    cas = [
        ("Livraison avant l'achat", int((li < a).sum()), len(o), "Délai négatif : la commande reste comptée dans le CA, exclue des délais si le délai est négatif."),
        ("Remise au transporteur avant l'achat", int((tr < a).sum()), len(o), "Étape « expédition vendeur » exclue pour ces commandes."),
        ("Approbation avant l'achat", int((ap < a).sum()), len(o), "Étape « approbation » exclue de la décomposition du délai."),
        ("Livraison avant la remise au transporteur", int((li < tr).sum()), len(o), "Étape « transport » exclue pour ces commandes."),
        ("Commande livrée sans date de livraison", int((liv & li.isna()).sum()), int(liv.sum()), "Comptée dans le CA, exclue des délais et des retards."),
        ("Commande non livrée avec une date de livraison", int((~liv & li.notna()).sum()), len(o), "Ignorée pour les délais (seules les commandes livrées comptent)."),
        ("Date estimée avant l'achat", int((es < a).sum()), len(o), "Aucun traitement : aucun cas attendu."),
        ("Prix nul ou négatif", int((it["price"] <= 0).sum()), len(it), "Aucun traitement : aucun cas attendu."),
        ("Prix très élevé (au-dessus de Q3 + 3 × l'écart interquartile)", int((it["price"] > q3 + 3 * (q3 - q1)).sum()), len(it), "Conservé (produits chers réels) ; signalé car il pèse sur le CA."),
        ("Frais de port très élevés (au-dessus de Q3 + 3 × l'écart interquartile)", int((it["freight_value"] > f3 + 3 * (f3 - f1)).sum()), len(it), "Conservé ; visible dans l'analyse des frais de port."),
        ("Frais de port supérieurs au prix de l'article", int((it["freight_value"] > it["price"]).sum()), len(it), "Conservé ; signalé dans la page Logisticien (ratio frais de port / prix)."),
        ("Commande dont le total payé diffère de prix + transport de plus de 1 R$", int(((totaux["payment_value"] - totaux["p"] - totaux["f"]).abs() > 1).sum()), len(totaux), "Aucun traitement : le CA est basé sur le prix des articles, pas sur les paiements."),
        ("Article dont la commande n'existe pas", int((~it["order_id"].isin(o["order_id"])).sum()), len(it), "Jointure impossible : aucune ligne perdue constatée si 0."),
        ("Commande sans article", int((~o["order_id"].isin(it["order_id"])).sum()), len(o), "Comptée dans les commandes, absente du CA et du panier."),
        ("Commande sans paiement", int((~o["order_id"].isin(pay["order_id"])).sum()), len(o), "Aucun traitement."),
        ("Avis dont la commande n'existe pas", int((~rev["order_id"].isin(o["order_id"])).sum()), len(rev), "Avis ignoré."),
        ("Commande avec plusieurs avis", int((rev.groupby("order_id").size() > 1).sum()), int(rev["order_id"].nunique()), "On garde l'avis le plus récent (un seul avis par commande)."),
        ("Délai de livraison de plus de 100 jours", int(((li - a).dt.days > 100).sum()), int(li.notna().sum()), "Conservé (cas extrêmes réels) ; visible dans la distribution des délais."),
    ]
    out = pd.DataFrame(cas, columns=["contrôle", "lignes concernées", "base", "décision"])
    extremes = ("Prix très élevé", "Frais de port très élevés", "Frais de port supérieurs", "Délai de livraison de plus")
    out["nature"] = ["valeur extrême (conservée)" if c.startswith(extremes) else "règle de gestion" if c.startswith("Commande avec plusieurs avis") else "incohérence" for c in out["contrôle"]]
    out["part (%)"] = (out["lignes concernées"] / out["base"].where(out["base"] > 0) * 100).round(2)
    return out[["contrôle", "nature", "lignes concernées", "base", "part (%)", "décision"]]


def traitements(t):
    """Traitements appliqués PAR LE TABLEAU DE BORD (filtres et exclusions) avec le nombre de lignes concernées."""
    c = t["_commandes"]
    hors = ~((c["order_purchase_timestamp"] >= f"{socle.DEBUT}-01") & (c["order_purchase_timestamp"] < socle.fin_exclusive(socle.FIN)))
    o = socle.commandes_preparees(t)
    l = lg.livraisons(o)
    lig = t["_lignes"]
    rows = [
        ("Filtre", f"Période d'analyse {socle.DEBUT} à {socle.FIN} (autres mois trop peu fournis)", int(hors.sum()), "commandes"),
        ("Exclusion", "Commandes livrées sans date de livraison : exclues des délais et retards", int((o["livree"] & ~o["livree_avec_date"]).sum()), "commandes"),
        ("Exclusion", "Étape « expédition vendeur » négative : exclue de cette étape seulement", int((~l["etape_vendeur_ok"]).sum()), "commandes"),
        ("Exclusion", "Étape « transport » négative : exclue de cette étape seulement", int((~l["etape_transport_ok"]).sum()), "commandes"),
        ("Exclusion", "Commandes non livrées : exclues du CA, du panier, des clients et des notes", int((c["order_status"] != "delivered").sum()), "commandes"),
        ("Règle", "Un seul avis par commande : le plus récent", int((t["order_reviews"].groupby("order_id").size() > 1).sum()), "commandes avec plusieurs avis"),
        ("Imputation", "Catégorie manquante ou sans traduction : nom d'origine conservé, « inconnu » devient « unknown »", int((lig["categorie"] == "unknown").sum()), "lignes d'articles"),
        ("Exclusion", "Catégorie « unknown » : exclue de l'analyse des paniers (Apriori)", int((lig["categorie"] == "unknown").sum()), "lignes d'articles"),
        ("Exclusion", "Mois incomplets : tracés en pointillé, exclus des variations, de la croissance et de la prévision", len(socle.mois_incomplets(t)), "mois"),
    ]
    return pd.DataFrame(rows, columns=["type", "traitement", "lignes concernées", "unité"])


def journal_personne1():
    """Journal de nettoyage de la Personne 1 s'il est présent (reports/results, data/processed ou reports) ; retourne (DataFrame ou None, chemin ou message)."""
    for d in (config.RESULTS, config.DATA_PROCESSED, config.RACINE / "reports"):
        f = d / "journal_nettoyage.csv"
        if f.exists():
            return pd.read_csv(f), str(f.relative_to(config.RACINE))
    return None, "journal_nettoyage.csv de la Personne 1 introuvable (à placer dans reports/results/)"


def page_qualite(t, **_filtres):
    vol, man, dou, inc, tra = volumetrie(t), manquants(t), doublons(t), incoherences(t), traitements(t)
    etat = socle.etat_des_mois(t)
    jour, src = journal_personne1()
    vraies = inc[inc["nature"] == "incohérence"]
    anomalies = vraies[vraies["lignes concernées"] > 0]
    kpis = [("Tables contrôlées", str(len(vol)), "tables lues dans data/processed"),
            ("Lignes au total", fm.nombre(int(vol["lignes"].sum())), "somme des lignes des 9 tables"),
            ("Doublons de clé", fm.nombre(int(dou["doublons de clé"].sum())), "lignes dont la clé primaire est déjà présente"),
            ("Contrôles sans incohérence", f"{int((vraies['lignes concernées'] == 0).sum())} / {len(vraies)}", "contrôles d'incohérence (dates, clés, montants) dont le résultat est 0 ligne ; les valeurs extrêmes conservées sont listées à part"),
            ("Mois incomplets", str(int(etat["incomplet"].sum())), "détectés automatiquement (volume, commandes en cours, couverture)")]
    g = []
    mm = man.head(15)
    if len(mm):
        g.append({"section": "Valeurs manquantes", "titre": "Valeurs manquantes par colonne (15 plus fortes)", "type": "barres_h", "df": mm.assign(c=mm["table"] + "." + mm["colonne"]).set_index("c")[["part (%)"]].rename(columns={"part (%)": "Part manquante (%)"}),
                  "x_label": "Part de valeurs manquantes (%)", "y_label": "table.colonne", "unite": "%",
                  "lecture": f"{len(man)} colonnes ont des valeurs manquantes ; la plus touchée est {mm['table'].iloc[0]}.{mm['colonne'].iloc[0]} ({fm.nombre(mm['part (%)'].iloc[0], 1, ' %')}). Les dates de livraison manquantes correspondent surtout à des commandes non livrées.",
                  "definition": "Part des lignes de la table dont la colonne est vide, après nettoyage."})
    e = etat.copy()
    e = e[e.index >= "2016-09"]
    g.append({"section": "Périodes incomplètes", "titre": "Commandes par mois d'achat et mois incomplets", "type": "barres", "df": e[["commandes"]].rename(columns={"commandes": "Commandes"}), "partiels": list(e.index[e["incomplet"]]),
              "x_label": "Mois d'achat", "y_label": "Commandes", "unite": "", "lecture": "Mois incomplets (barres hachurées) : " + (", ".join(e.index[e["incomplet"]]) or "aucun") + ". Début 2017 : montée en charge de la plateforme ; fin 2018 : extraction arrêtée.",
              "definition": "Détection automatique : volume inférieur à 50 % de la médiane des 3 mois voisins, part élevée de commandes en cours, ou couverture incomplète du dernier mois."})
    tables = [("Volumétrie par table", vol, "Volumétrie"), ("Valeurs manquantes par colonne", man, "Valeurs manquantes"), ("Doublons par table", dou, "Doublons et incohérences"),
              ("Contrôles de cohérence", inc, "Doublons et incohérences"), ("Traitements appliqués par le tableau de bord", tra, "Traitements")]
    periodes = e.reset_index().rename(columns={"_m": "mois", "index": "mois", "commandes": "commandes", "part_en_cours": "part en cours (%)", "derniere_commande": "dernière commande", "incomplet": "incomplet"})
    periodes["part en cours (%)"] = (periodes["part en cours (%)"] * 100).round(2)
    periodes["décision"] = ["Exclu des variations, de la croissance, de la prévision ; tracé en pointillé" if x else "Utilisé" for x in periodes["incomplet"]]
    tables.append(("Cartographie des mois (détection automatique)", periodes[["mois", "commandes", "part en cours (%)", "dernière commande", "incomplet", "raison", "décision"]], "Périodes incomplètes"))
    if jour is not None:
        tables.append((f"Journal de nettoyage de la Personne 1 ({src})", jour, "Traitements"))
    avert = ["Cette page contrôle les données lues dans data/processed ; elle ne corrige rien. Les corrections sont faites par le nettoyage (Personne 1)."]
    if jour is None:
        avert.append(f"Journal de nettoyage : {src}. Les traitements listés ici sont ceux du tableau de bord (filtres et exclusions), pas ceux du nettoyage.")
    constats = [f"{len(vraies) - len(anomalies)} contrôles d'incohérence sur {len(vraies)} ne trouvent aucune anomalie."]
    if len(anomalies):
        top = anomalies.sort_values("lignes concernées", ascending=False).head(3)
        constats.append("Anomalies les plus nombreuses : " + " ; ".join(f"{r['contrôle']} ({fm.nombre(r['lignes concernées'])})" for _, r in top.iterrows()) + ". Ces cas sont traités comme indiqué dans la colonne « décision ».")
    ext = inc[(inc["nature"] == "valeur extrême (conservée)")]
    constats.append(f"{len(ext)} contrôles repèrent des valeurs extrêmes (prix, frais de port, délais) : elles sont conservées car plausibles, et signalées dans les pages concernées.")
    constats.append(f"Doublons de clé primaire : {fm.nombre(int(dou['doublons de clé'].sum()))}. Lignes identiques (toutes colonnes) : {fm.nombre(int(dou['lignes identiques'].sum()))}.")
    return {"kpis": kpis, "kpi_extras": {}, "kpi_themes": [("Contrôles", kpis)], "comparaison": "", "graphiques": g, "tables": tables, "avertissements": avert, "constats": constats, "recommandations": [],
            "resume_filtres": "Cette page ne dépend d'aucun filtre : elle décrit les données complètes lues dans data/processed.", "vide": False,
            "sections": ["Volumétrie", "Valeurs manquantes", "Doublons et incohérences", "Traitements", "Périodes incomplètes"]}
