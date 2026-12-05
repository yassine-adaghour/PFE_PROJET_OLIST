"""Données et contenu des pages du tableau de bord (Personne 2).

Aucun appel à Streamlit ici : ce module calcule ce que chaque page affiche (KPI, graphiques, tableaux, constats) et ``app/main.py`` ne fait que l'afficher.
On peut donc tout tester sans serveur.

Organisation (un module par page) :
- ``socle``           filtres, sélection des données, mois incomplets, périodes de comparaison ;
- ``page_manager``    page Manager (M1 à M7) ;       ``page_logisticien``  page Logisticien (L1 à L5) ;
- ``page_analyste``   page Analyste (A1 à A4, DiD) ;  ``page_accueil`` / ``page_qualite``  pages Accueil (T1) et Qualité (T2) ;
- ``clients``         RFM et cohortes ;  ``prevision`` prévision et tests ;  ``glossaire`` définitions ;  ``formats`` mise en forme.

Contrat d'une page (dict retourné par ``construire_page``) :
  kpis            [(libellé, valeur, aide)]                                  (contrat de la semaine 5, inchangé)
  kpi_extras      {libellé: {"delta": "+4,2 %" ou None, "inverse": bool, "theme": str, "serie": [valeurs mensuelles] ou None}}
  kpi_themes      [(thème, [kpis])]                                         KPI regroupés par thème
  comparaison     phrase qui dit avec quelle période les variations sont calculées (ou pourquoi elles manquent)
  graphiques      [{"titre", "type", "df", "lecture", "x_label", "y_label", "unite", "definition", "section", ...}]   (voir app/graphiques.py)
  tables          [(titre, DataFrame)] ou [(titre, DataFrame, section)]     les valeurs sont numériques (export CSV exact)
  blocs           [{"section", "titre", "texte" (markdown), "ouvert"}]      encarts (méthodologie, interprétation)
  exports         [(libellé, DataFrame, nom_de_fichier.csv, section)]       téléchargements sans affichage
  constats, recommandations   [str]                                         calculés depuis les données filtrées
  avertissements  [str]                                                     limites connues
  resume_filtres  phrase : filtres actifs et nombre de commandes concernées
  sections        [str] ordre des sections (onglets)
  vide            True si les filtres ne laissent aucune donnée
"""
from functools import lru_cache

from src.app import page_accueil as _accueil
from src.app import page_analyste as _analyste
from src.app import page_logisticien as _logisticien
from src.app import page_manager as _manager
from src.app import page_qualite as _qualite
from src.app import socle
from src.app.socle import (DEBUT, FIN, TOUS, TOUS_PAIEMENTS, TOUS_STATUTS, TOUTES_CATEGORIES, categories_disponibles, etats_disponibles,  # noqa: F401
                           liste_mois, mois_disponibles, paiements_disponibles, statuts_disponibles)
from src.etl import join

PROFILS = ("Manager", "Logisticien", "Analyste")                 # les trois profils (semaine 5)
PAGES = ("Accueil",) + PROFILS + ("Qualité",)                    # toutes les pages, dans l'ordre de la barre latérale
PAGES_AVEC_FILTRES = PROFILS
QUESTIONS = {
    "Accueil": "Quel est ce projet, sur quelles données repose-t-il et comment lire le tableau de bord ?",
    "Manager": "Comment se porte l'activité, d'où vient la croissance, et où agir en priorité ?",
    "Logisticien": "Livrons-nous à l'heure, où et pourquoi perd-on du temps, et quel est l'effet sur la satisfaction ?",
    "Analyste": "Qui sont nos clients, restent-ils, que s'achète-t-il ensemble, et que peut-on prévoir ?",
    "Qualité": "Peut-on faire confiance aux chiffres affichés ? Quelles données ont été contrôlées, corrigées ou exclues ?",
}

# --- compatibilité avec la semaine 5 : mêmes noms, mêmes signatures (arguments en plus facultatifs)
kpi_manager = _manager.kpi_manager
ca_mensuel = _manager.ca_mensuel
ca_par = _manager.ca_par
donnees_logistique = _logisticien.donnees_logistique
lire_apriori = _analyste.lire_apriori
filtrer_apriori = _analyste.filtrer_apriori
phrase_paire = _analyste.phrase_paire
lire_did = _analyste.lire_did


@lru_cache(maxsize=2)
def charger(dossier=None):
    """Lit les tables nettoyées une seule fois (dossier = None : data/processed) et prépare les jointures."""
    t = join.lire_toutes(dossier)
    t["_lignes"] = join.lignes_articles(t)
    t["_commandes"] = join.commandes_enrichies(t)
    return t


def page_manager(t, debut=DEBUT, fin=FIN, etat=TOUS, categorie=TOUTES_CATEGORIES, paiement=TOUS_PAIEMENTS, statut=TOUS_STATUTS):
    return _manager.page_manager(t, debut, fin, etat, categorie, paiement, statut)


def page_logisticien(t, debut=DEBUT, fin=FIN, etat=TOUS, categorie=TOUTES_CATEGORIES, paiement=TOUS_PAIEMENTS, statut=TOUS_STATUTS):
    return _logisticien.page_logisticien(t, debut, fin, etat, categorie, paiement, statut)


def page_analyste(t, n_min=10, seulement_ic=True, dossier=None, **filtres):
    return _analyste.page_analyste(t, n_min, seulement_ic, dossier, **{k: v for k, v in filtres.items() if k in socle.filtres_defaut()})


def construire_page(page, t, debut=DEBUT, fin=FIN, etat=TOUS, n_min=10, seulement_ic=True, dossier=None, categorie=TOUTES_CATEGORIES, paiement=TOUS_PAIEMENTS, statut=TOUS_STATUTS):
    """Contenu d'une page (voir le contrat en tête de module). ``page`` : Accueil, Manager, Logisticien, Analyste ou Qualité."""
    f = dict(debut=debut, fin=fin, etat=etat, categorie=categorie, paiement=paiement, statut=statut)
    if page == "Manager":
        contenu = page_manager(t, **f)
    elif page == "Logisticien":
        contenu = page_logisticien(t, **f)
    elif page == "Analyste":
        contenu = page_analyste(t, n_min, seulement_ic, dossier, **f)
    elif page == "Accueil":
        contenu = _accueil.page_accueil(t)
    elif page == "Qualité":
        contenu = _qualite.page_qualite(t)
    else:
        raise ValueError(f"profil inconnu : {page}")
    contenu["question"] = QUESTIONS[page]
    return contenu
