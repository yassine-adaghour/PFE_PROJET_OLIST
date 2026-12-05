"""Formats d'affichage du tableau de bord (français) et export CSV.

Une seule source pour les séparateurs : espace des milliers, virgule décimale, pourcentage à une décimale.
Aucune de ces fonctions ne calcule un indicateur : elles ne font que mettre en forme.
"""
import pandas as pd


def est_nul(v):
    """Vrai pour None, NaN et pd.NA."""
    if v is None:
        return True
    try:
        return bool(pd.isna(v))
    except (TypeError, ValueError):
        return False


def nombre(v, decimales=0, suffixe=""):
    """13181027.13 -> '13 181 027' ; décimales=2 -> '13 181 027,13'. Valeur manquante -> 'n/a'."""
    if est_nul(v):
        return "n/a"
    s = f"{v:,.{decimales}f}".replace(",", " ").replace(".", ",")
    return s + suffixe


def monnaie(v, decimales=0):
    """Montant en réais : '13 181 027 R$'."""
    return nombre(v, decimales, " R$")


def monnaie_courte(v):
    """Montant lisible pour un axe ou un titre : 13,2 M R$, 410 k R$, 85 R$."""
    if est_nul(v):
        return "n/a"
    a = abs(v)
    if a >= 1e6:
        return nombre(v / 1e6, 1, " M R$")
    if a >= 1e3:
        return nombre(v / 1e3, 0, " k R$")
    return nombre(v, 0, " R$")


def pourcent(v, decimales=1):
    """Part (0,0813) -> '8,1 %'."""
    if est_nul(v):
        return "n/a"
    return nombre(v * 100, decimales, " %")


def jours(v, decimales=1):
    return nombre(v, decimales, " jours")


def variation(actuelle, precedente):
    """Variation relative (actuelle - précédente) / précédente ; None si la précédente est nulle ou manquante."""
    if est_nul(actuelle) or est_nul(precedente) or precedente == 0:
        return None
    return (actuelle - precedente) / precedente


def texte_variation(v, decimales=1):
    """0,042 -> '+4,2 %' (signe toujours écrit, pour que l'affichage colore la flèche)."""
    if v is None or est_nul(v):
        return None
    s = nombre(abs(v) * 100, decimales, " %")
    return ("+" if v >= 0 else "-") + s


def texte_ecart(v, decimales=2, unite=""):
    """Écart absolu signé : +0,12 (points de note), -0,8 pt (points de pourcentage)."""
    if v is None or est_nul(v):
        return None
    return ("+" if v >= 0 else "-") + nombre(abs(v), decimales, unite)


def csv_bytes(df, index=False):
    """DataFrame -> octets CSV (UTF-8 avec BOM pour qu'Excel lise les accents ; séparateur virgule)."""
    return df.to_csv(index=index).encode("utf-8-sig")


def nom_fichier(texte):
    """'Détail par catégorie' -> 'detail_par_categorie.csv'."""
    import re
    import unicodedata
    s = unicodedata.normalize("NFKD", texte).encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-zA-Z0-9]+", "_", s).strip("_").lower()
    return (s or "export") + ".csv"


def liste_phrase(elements, et="et"):
    """['a', 'b', 'c'] -> 'a, b et c'."""
    e = [str(x) for x in elements]
    if len(e) <= 1:
        return "".join(e)
    return ", ".join(e[:-1]) + f" {et} " + e[-1]
