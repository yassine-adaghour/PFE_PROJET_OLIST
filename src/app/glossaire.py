"""Glossaire des indicateurs : un seul endroit de référence (page Accueil, infobulles, README).

Chaque entrée : indicateur, définition (formule, filtre, période), unité, colonnes utilisées, page. Les définitions sont celles du code
(``page_manager.py``, ``page_logisticien.py``, ``clients.py``, ``prevision.py``, ``src/kpi/logistics.py``) ; un test vérifie qu'aucun libellé de KPI affiché n'en manque.
"""
import pandas as pd

GLOSSAIRE = [
    # (indicateur, définition, unité, colonnes, page)
    ("Chiffre d'affaires", "Somme du prix des articles des commandes livrées, hors transport, par date d'achat de la commande. Suit tous les filtres actifs.", "R$", "order_items.price, orders.order_status, orders.order_purchase_timestamp", "Manager"),
    ("Commandes livrées", "Nombre de commandes dont le statut est « delivered » dans la sélection.", "commandes", "orders.order_status", "Manager"),
    ("Panier moyen", "CA divisé par le nombre de commandes livrées qui ont au moins un article.", "R$", "order_items.price, order_id", "Manager"),
    ("Clients distincts", "Nombre de clients uniques (customer_unique_id) ayant au moins une commande livrée dans la sélection. Un client peut avoir plusieurs customer_id.", "clients", "customers.customer_unique_id", "Manager"),
    ("Clients récurrents", "Part des clients uniques ayant au moins 2 commandes livrées dans la période choisie. Plus la période est courte, plus ce taux est bas. Environ 30 % des deuxièmes commandes ont lieu le jour même de la première (commandes scindées).", "%", "customers.customer_unique_id", "Manager"),
    ("Vendeurs actifs", "Nombre de vendeurs (seller_id) ayant vendu au moins un article livré dans la période.", "vendeurs", "order_items.seller_id", "Manager"),
    ("Note moyenne", "Moyenne des notes (1 à 5) des commandes livrées ; un seul avis par commande (le plus récent).", "points sur 5", "order_reviews.review_score", "Manager"),
    ("Taux d'annulation", "Commandes « canceled » ou « unavailable » divisées par toutes les commandes de la sélection.", "%", "orders.order_status", "Manager"),
    ("Variation vs période précédente", "(valeur actuelle - valeur précédente) / valeur précédente, sur une période de même durée juste avant. Seuls les mois complets entrent dans le calcul ; n/a si la période précédente n'existe pas ou est incomplète. Pour une note : écart en points ; pour un taux : écart en points de pourcentage (pp).", "% / pt / pp", "calcul sur les filtres actifs", "Toutes"),
    ("Moyenne mobile 3 mois", "Moyenne de 3 mois complets consécutifs ; vide dès qu'un des 3 mois est incomplet.", "R$", "CA mensuel", "Manager"),
    ("Croissance mensuelle", "(CA du mois - CA du mois précédent) / CA du mois précédent ; vide si l'un des deux mois est incomplet.", "%", "CA mensuel", "Manager"),
    ("Part cumulée (Pareto)", "Somme des parts de CA des catégories classées par CA décroissant.", "%", "order_items.price, categorie", "Manager"),
    ("Concentration des vendeurs", "CA des 10 premiers vendeurs divisé par le CA total.", "%", "order_items.seller_id, price", "Manager"),
    ("Livraisons à l'heure", "Part des commandes livrées dont la date de livraison est inférieure ou égale à la date estimée (taux de service).", "%", "order_delivered_customer_date, order_estimated_delivery_date", "Logisticien"),
    ("Taux de retard", "Part des commandes livrées après la date estimée (= 100 % - livraisons à l'heure).", "%", "order_delivered_customer_date, order_estimated_delivery_date", "Logisticien"),
    ("Délai moyen de livraison", "Jours entre la date d'achat et la date de livraison au client (moyenne, médiane, P90). P90 : 90 % des commandes arrivent plus vite.", "jours", "order_purchase_timestamp, order_delivered_customer_date", "Logisticien"),
    ("Délai d'expédition vendeur", "Jours entre la date d'achat et la remise au transporteur (étapes négatives exclues).", "jours", "order_purchase_timestamp, order_delivered_carrier_date", "Logisticien"),
    ("Écart estimé / réel", "Date estimée de livraison moins date réelle ; positif = livré en avance.", "jours", "order_estimated_delivery_date, order_delivered_customer_date", "Logisticien"),
    ("Frais de port moyens", "Somme des frais de port des articles d'une commande, moyennée sur les commandes livrées.", "R$", "order_items.freight_value", "Logisticien"),
    ("Ratio frais de port / prix", "Somme des frais de port divisée par la somme des prix des articles (agrégée, pas moyenne de ratios).", "%", "order_items.freight_value, price", "Logisticien"),
    ("Décomposition du délai", "Approbation (approbation du paiement - achat), préparation vendeur (remise au transporteur - approbation), transport (livraison - remise). Commandes avec une étape négative exclues.", "jours", "order_approved_at, order_delivered_carrier_date", "Logisticien"),
    ("Note lissée d'un vendeur", "(n × note moyenne + 20 × note générale) / (n + 20) : ramène vers la moyenne les vendeurs avec peu d'avis.", "points sur 5", "order_reviews.review_score", "Logisticien"),
    ("Paniers", "Un panier = l'ensemble des catégories d'une commande livrée (catégorie « unknown » exclue). Paniers mixtes : paniers qui contiennent au moins 2 catégories.", "paniers", "order_items, products, category_translation", "Analyste"),
    ("Paniers mixtes", "Paniers qui contiennent au moins 2 catégories : seule base de calcul du lift conditionnel.", "paniers", "order_items", "Analyste"),
    ("Support", "n(A et B) / N : part des paniers qui contiennent A et B (N = nombre de paniers).", "%", "order_items (paires par commande)", "Analyste"),
    ("Confiance", "n(A et B) / n(A) : parmi les paniers avec A, part de ceux qui contiennent aussi B.", "%", "order_items", "Analyste"),
    ("Lift", "Support(A et B) / (Support(A) × Support(B)). 1 = hasard ; supérieur à 1 = achetés ensemble plus souvent que le hasard. Lift conditionnel : calculé sur les paniers à 2 catégories ou plus.", "ratio", "order_items (paires par commande)", "Analyste"),
    ("IC à 95 % du lift", "Intervalle de bootstrap (500 tirages de paniers avec remise) entre le 2,5e et le 97,5e centile des lifts.", "ratio", "bootstrap", "Analyste"),
    ("RFM", "Récence (jours depuis le dernier achat), Fréquence (commandes livrées), Montant (prix des articles) par client unique ; scores par rangs et seuils, segments par règles lisibles.", "-", "customer_unique_id, order_purchase_timestamp, price", "Analyste"),
    ("Cohorte et rétention", "Cohorte = clients dont le premier achat a lieu un mois donné ; rétention M+k = part de la cohorte qui achète à nouveau le k-ième mois suivant.", "%", "customer_unique_id, order_purchase_timestamp", "Analyste"),
    ("MAPE", "Erreur absolue moyenne en pourcentage : moyenne de |réel - prévu| / réel, mesurée par rétro-test à 1 mois.", "%", "CA mensuel", "Analyste"),
    ("Mann-Whitney et delta de Cliff", "Test non paramétrique de la différence entre deux distributions de notes ; delta de Cliff = P(note à l'heure > note en retard) - P(note à l'heure < note en retard), entre -1 et 1.", "-", "review_score, retard", "Analyste"),
    ("Mois incomplet", "Mois détecté automatiquement : volume inférieur à 50 % de celui des mois voisins, beaucoup de commandes encore en cours, ou dernière commande avant la fin du mois. Tracé en pointillé, exclu des moyennes mobiles, variations et croissances.", "-", "orders.order_purchase_timestamp, order_status", "Toutes"),
]


# libellés de KPI affichés dont le nom diffère de l'entrée du glossaire
ALIAS = {"Paires affichées": "Lift", "Plus fort lift": "Lift", "Clients segmentés": "RFM", "Retour à M+1": "Cohorte et rétention",
         "Erreur de prévision (MAPE)": "MAPE", "Note : à l'heure - en retard": "Mann-Whitney et delta de Cliff"}


def definition_kpi(libelle):
    """Définition du glossaire pour un libellé de KPI affiché (directement ou par alias) ; None si absent."""
    return definition(ALIAS.get(libelle, libelle))


def tableau():
    """Glossaire en DataFrame (pour l'affichage et l'export)."""
    return pd.DataFrame(GLOSSAIRE, columns=["indicateur", "définition", "unité", "colonnes utilisées", "page"])


def definition(nom):
    """Définition d'un indicateur (None s'il n'existe pas)."""
    for n, d, *_ in GLOSSAIRE:
        if n == nom:
            return d
    return None
