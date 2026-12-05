"""Outils communs des tests du tableau de bord : faux Streamlit, petits jeux de données construits à la main."""
import sys
from pathlib import Path

import pandas as pd

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))

from src.etl import config, join  # noqa: E402

DONNEES = (config.DATA_PROCESSED / "olist_orders_clean.csv").exists() or (config.DATA_PROCESSED / "olist_orders_dataset.csv").exists()


class _Ctx:
    """Contexte (with st.expander(...), with colonne:) : donne accès au même enregistreur."""

    def __init__(self, st):
        self.st = st

    def __enter__(self):
        return self.st

    def __exit__(self, *a):
        return False

    def __getattr__(self, nom):
        return getattr(self.st, nom)


class FauxSt:
    """Enregistre les appels d'affichage de Streamlit ; les widgets renvoient la valeur de session_state (ou une valeur par défaut)."""

    def __init__(self, page, session=None):
        self.appels, self._page = [], page
        self.session_state = {} if session is None else session
        self.session_state["page"] = page                  # simule un clic sur le bouton de navigation de cette page
        self.sidebar = self
        self.metriques, self.textes, self.warnings = [], [], []

    def _noter(self, nom, *a, **k):
        self.appels.append(nom)

    def _valeur(self, nom, key, defaut):
        self._noter(nom)
        if key:
            self.session_state.setdefault(key, defaut)
            return self.session_state[key]
        return defaut

    def radio(self, label, options=None, key=None, **k): return self._valeur("radio", key, self._page)
    def selectbox(self, label, options, key=None, **k): return self._valeur("selectbox", key, options[0])
    def select_slider(self, label, options, value=None, **k): self._noter("select_slider"); return value
    def slider(self, label, a, b, v=None, **k): self._noter("slider"); return v if v is not None else a
    def checkbox(self, label, v=False, **k): self._noter("checkbox"); return v
    def button(self, label, **k): self._noter("button"); return False
    def columns(self, n): self._noter("columns"); return [_Ctx(self) for _ in range(n if isinstance(n, int) else len(n))]
    def tabs(self, noms): self._noter("tabs"); return [_Ctx(self) for _ in noms]
    def container(self, **k): self._noter("container"); return _Ctx(self)
    def expander(self, *a, **k): self._noter("expander"); return _Ctx(self)
    def cache_data(self, **k): return lambda f: f
    def metric(self, label, value, **k): self._noter("metric"); self.metriques.append((label, value, k))
    def warning(self, texte, *a, **k): self._noter("warning"); self.warnings.append(texte)
    def markdown(self, texte, *a, **k): self._noter("markdown"); self.textes.append(texte)
    def __getattr__(self, nom): return lambda *a, **k: self._noter(nom)


def mini():
    """4 commandes à la main. A (SP, livrée, 100+50, note 5, carte 3 échéances), B (RJ, livrée, 200, note 3, boleto), C (SP, livrée, 60, note 1, même client que A, carte),
    D (SP, annulée, 80, voucher). Un seul vendeur s1 (SP). Catégories : p1 = bed, p2 = toys."""
    d = pd.Timestamp
    orders = pd.DataFrame({"order_id": list("ABCD"), "customer_id": ["c1", "c2", "c3", "c4"], "order_status": ["delivered"] * 3 + ["canceled"],
                           "order_purchase_timestamp": [d("2017-03-10"), d("2017-04-05"), d("2018-02-01"), d("2017-03-12")],
                           "order_approved_at": [pd.NaT] * 4, "order_delivered_carrier_date": [pd.NaT] * 4,
                           "order_delivered_customer_date": [pd.NaT] * 4, "order_estimated_delivery_date": [pd.NaT] * 4})
    customers = pd.DataFrame({"customer_id": ["c1", "c2", "c3", "c4"], "customer_unique_id": ["u1", "u2", "u1", "u4"], "customer_state": ["SP", "RJ", "SP", "SP"]})
    items = pd.DataFrame({"order_id": ["A", "A", "B", "C", "D"], "order_item_id": [1, 2, 1, 1, 1], "product_id": ["p1", "p2", "p1", "p2", "p1"],
                          "seller_id": ["s1"] * 5, "price": [100.0, 50.0, 200.0, 60.0, 80.0], "freight_value": [10.0] * 5})
    pay = pd.DataFrame({"order_id": list("ABCD"), "payment_sequential": [1] * 4, "payment_type": ["credit_card", "boleto", "credit_card", "voucher"],
                        "payment_installments": [3, 1, 1, 1], "payment_value": [170.0, 210.0, 70.0, 90.0]})
    rev = pd.DataFrame({"review_id": ["r1", "r2", "r3"], "order_id": list("ABC"), "review_score": [5, 3, 1],
                        "review_answer_timestamp": [d("2017-03-20"), d("2017-04-20"), d("2018-02-15")]})
    prod = pd.DataFrame({"product_id": ["p1", "p2"], "product_category_name": ["cama", "brinq"]})
    tr = pd.DataFrame({"product_category_name": ["cama", "brinq"], "product_category_name_english": ["bed", "toys"]})
    sellers = pd.DataFrame({"seller_id": ["s1"], "seller_state": ["SP"]})
    t = {"orders": orders, "customers": customers, "order_items": items, "order_payments": pay, "order_reviews": rev, "products": prod,
         "category_translation": tr, "sellers": sellers}
    t["_lignes"] = join.lignes_articles(t)
    t["_commandes"] = join.commandes_enrichies(t)
    return t


def synthetique(volumes, prix=100.0, premier_mois="2017-01"):
    """Jeu synthétique : un nombre de commandes livrées par mois (liste), chacune avec un article de ``prix`` R$ (client distinct, État SP, note 4).

    Permet de connaître à l'avance les CA mensuels (= volume x prix) et de tester les mois incomplets et les variations."""
    mois = [str(p) for p in pd.period_range(premier_mois, periods=len(volumes), freq="M")]
    lignes, cmd = [], []
    n = 0
    for m, v in zip(mois, volumes):
        for i in range(v):
            n += 1
            ts = pd.Timestamp(f"{m}-01") + pd.Timedelta(days=(i + 0.5) / v * pd.Period(m, "M").days_in_month)   # commandes réparties sur tout le mois
            cmd.append((f"o{n}", f"c{n}", "delivered", ts))
            lignes.append((f"o{n}", 1, "p1", "s1", prix, 10.0))
    orders = pd.DataFrame(cmd, columns=["order_id", "customer_id", "order_status", "order_purchase_timestamp"])
    for c in ("order_approved_at", "order_delivered_carrier_date", "order_delivered_customer_date", "order_estimated_delivery_date"):
        orders[c] = pd.NaT
    customers = pd.DataFrame({"customer_id": orders["customer_id"], "customer_unique_id": "u" + orders["customer_id"], "customer_state": "SP"})
    items = pd.DataFrame(lignes, columns=["order_id", "order_item_id", "product_id", "seller_id", "price", "freight_value"])
    pay = pd.DataFrame({"order_id": orders["order_id"], "payment_sequential": 1, "payment_type": "credit_card", "payment_installments": 1, "payment_value": prix + 10})
    rev = pd.DataFrame({"review_id": "r" + orders["order_id"], "order_id": orders["order_id"], "review_score": 4, "review_answer_timestamp": orders["order_purchase_timestamp"] + pd.Timedelta(days=5)})
    t = {"orders": orders, "customers": customers, "order_items": items, "order_payments": pay, "order_reviews": rev,
         "products": pd.DataFrame({"product_id": ["p1"], "product_category_name": ["cama"]}),
         "category_translation": pd.DataFrame({"product_category_name": ["cama"], "product_category_name_english": ["bed"]}),
         "sellers": pd.DataFrame({"seller_id": ["s1"], "seller_state": ["SP"]})}
    t["_lignes"] = join.lignes_articles(t)
    t["_commandes"] = join.commandes_enrichies(t)
    return t
