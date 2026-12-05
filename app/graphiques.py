"""Rendu des graphiques du tableau de bord avec matplotlib (style « SaaS dashboard » : indigo, courbes lissées, barres arrondies, tooltip sombre statique).

``figure(g)`` reçoit un graphique du contenu de page (dict : titre, type, df, x_label, y_label, unite, lecture, ...) et retourne une figure matplotlib
à fond transparent (elle se pose aussi bien sur une carte blanche que sur une carte sombre : ``g["sombre"] = True`` bascule les couleurs de texte et de courbe).
``png_base64(g)`` en donne l'image encodée pour l'intégrer dans une carte HTML.
Types : ligne (spline + aire dégradée), barres (arrondies, barre mise en avant), barres_h, double_axe, pareto, histogramme, heatmap (indigo), prevision, donut,
carte_bresil (bulles par État), schema_donnees, schema_pipeline.
Options : ``partiels`` (mois incomplets : pointillé / hachures), ``pics``, ``reference`` ((libellé, valeur)), ``ylim`` / ``xlim``, ``signe``, ``reperes``, ``format``, ``centre`` (donut).
Pas de survol (matplotlib produit des images) : la valeur utile est écrite sur le graphique (étiquettes, bulle sombre sur le point clé).
Aucune dépendance à Streamlit : testable seul.
"""
import base64
import io
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.app import theme  # noqa: E402

P = theme.PALETTE
plt.rcParams["text.parse_math"] = False
from matplotlib import font_manager as _fm  # noqa: E402

_dispo = {f.name for f in _fm.fontManager.ttflist}
plt.rcParams["font.family"] = [f for f in ("Inter", "Plus Jakarta Sans") if f in _dispo] + ["DejaVu Sans"]
INDIGO, INDIGO_CLAIR, GRIS, ORANGE, VERT, ROUGE, TEXTE = P["primaire"], P["primaire_clair"], "#94A3B8", P["orange"], P["vert"], P["rouge"], P["texte"]
CYAN, NAVY = P["cyan"], P["navy_carte"]
SERIES = [INDIGO, ORANGE, P["cyan"], P["violet"], "#64748B"]


def _c(g):
    """Couleurs selon le fond : (texte, texte secondaire, grille, courbe principale)."""
    if g.get("sombre"):
        return "#FFFFFF", "#9FB0D9", "#FFFFFF22", CYAN
    return TEXTE, "#8A93A6", "#E3E8F4", INDIGO


def _style(ax, g):
    tx, tx2, grille, _ = _c(g)
    ax.set_xlabel(g.get("x_label", ""), fontsize=9, color=tx2)
    ax.set_ylabel(g.get("y_label", ""), fontsize=9, color=tx2)
    ax.set_facecolor("none")
    for c in ("top", "right", "left", "bottom"):
        ax.spines[c].set_visible(False)
    ax.tick_params(colors=tx2, labelsize=8, length=0)
    ax.grid(axis="y", color=grille, lw=0.8, ls=(0, (4, 4)))
    ax.set_axisbelow(True)


def _fmt_axe(ax, g, axe="y"):
    """Séparateur de milliers français sur les axes numériques."""
    f = matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:,.0f}".replace(",", " ") if abs(v) >= 1000 else f"{v:g}".replace(".", ","))
    (ax.yaxis if axe == "y" else ax.xaxis).set_major_formatter(f)


def _xticks(ax, labels, max_labels=12, rot=45):
    n = len(labels)
    pas = max(1, int(np.ceil(n / max_labels)))
    ax.set_xticks(range(0, n, pas))
    ax.set_xticklabels([str(labels[i]) for i in range(0, n, pas)], rotation=rot, ha="right" if rot else "center", fontsize=8)


def _num(v):
    return f"{v:,.0f}".replace(",", " ") if abs(v) >= 1000 else (f"{v:,.2f}" if abs(v) < 10 else f"{v:,.1f}").replace(",", " ").replace(".", ",")


def _bulle(ax, xy, texte, g, decalage=(0, 16)):
    """Bulle sombre arrondie (équivalent statique du tooltip) avec point mis en avant."""
    ax.annotate(texte, xy, xytext=decalage, textcoords="offset points", ha="center", va="bottom", fontsize=8, color="white", fontweight="bold", zorder=6,
                bbox=dict(boxstyle="round,pad=0.4,rounding_size=0.6", fc=P["navy"] if not g.get("sombre") else "#1D2F73", ec="none"))
    ax.plot([xy[0]], [xy[1]], "o", ms=9, color="white", mec=_c(g)[3], mew=2.5, zorder=5)


def _lisse(x, y, n=12):
    """Courbe lissée (interpolation monotone : pas de dépassement) ; retourne (xs, ys) ou les points si trop peu."""
    ok = ~np.isnan(y)
    if ok.sum() < 3:
        return x[ok], y[ok]
    from scipy.interpolate import PchipInterpolator
    xs = np.linspace(x[ok][0], x[ok][-1], (ok.sum() - 1) * n + 1)
    return xs, PchipInterpolator(x[ok], y[ok])(xs)


def _ligne(ax, g):
    df = g["df"]
    idx = list(df.index)
    x = np.arange(len(idx))
    tx, tx2, _, principal = _c(g)
    partiels = [i for i, m in enumerate(idx) if m in set(g.get("partiels", []))]
    for j, c in enumerate(df.columns):
        y = df[c].astype(float).values
        couleur = principal if j == 0 else (ORANGE if "mobile" in c.lower() else SERIES[j % len(SERIES)])
        xs, ys = _lisse(x, y)
        if len(xs) == 0:
            continue
        # tracé plein ; les segments qui touchent un mois incomplet sont repassés en pointillé blanc (pointillé visible)
        ax.plot(xs, ys, color=couleur, lw=2.4 if j == 0 else 2, solid_capstyle="round", label=c, zorder=3)
        for i in range(len(x) - 1):
            if (i in partiels or i + 1 in partiels) and len(xs):
                m = (xs >= x[i]) & (xs <= x[i + 1])
                ax.plot(xs[m], ys[m], color="#0B1A4A" if g.get("sombre") else "white", lw=2.6, ls=(0, (3, 3)), zorder=4)
        if j == 0:
            ymin = ax.get_ylim()[0] if "ylim" not in g else g["ylim"][0]
            ax.fill_between(xs, ys, min(np.nanmin(ys), ymin) if ymin is not None else 0, color=couleur, alpha=0.16 if not g.get("sombre") else 0.22, lw=0, zorder=1)
    for i in partiels:
        ax.axvspan(i - 0.5, i + 0.5, color=ORANGE, alpha=0.13, lw=0)
    if partiels:
        ax.annotate("mois incomplet", (partiels[-1], 0), xycoords=("data", "axes fraction"), xytext=(0, 6), textcoords="offset points", fontsize=7.5, color="#B45309", ha="left", va="bottom", rotation=90)
    y0 = df.iloc[:, 0].astype(float).values
    for m in g.get("pics", []):
        if m in idx:
            i = idx.index(m)
            _bulle(ax, (i, y0[i]), f"{m} : {_num(y0[i])}", g)
    if not g.get("pics"):
        complets = [i for i in range(len(x)) if i not in partiels and not np.isnan(y0[i])]
        if complets:
            i = max(complets, key=lambda k: y0[k])
            _bulle(ax, (i, y0[i]), f"{idx[i]} : {_num(y0[i])}", g)
    if "ylim" in g:
        ax.set_ylim(*g["ylim"])
    else:
        lo, hi = ax.get_ylim()
        ax.set_ylim(lo, hi + (hi - lo) * 0.14)
    ax.margins(x=0.02)
    if df.shape[1] > 1:
        from matplotlib.lines import Line2D
        coul = [principal] + [ORANGE if "mobile" in c.lower() else SERIES[j % len(SERIES)] for j, c in enumerate(df.columns) if j]
        ax.legend([Line2D([0], [0], color=cc, lw=2.4) for cc in coul], list(df.columns), frameon=False, fontsize=8, loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=df.shape[1], labelcolor=tx2)
    _xticks(ax, idx)
    _fmt_axe(ax, g)


def _barres_arrondies(ax, x, y, largeur_pts, couleurs):
    """Barres positives à sommet arrondi (trait épais à bout rond, coupé par le bas de l'axe)."""
    for xi, yi, c in zip(x, y, couleurs):
        if np.isnan(yi):
            continue
        ax.plot([xi, xi], [-largeur_pts * 0.0, yi], color=c, lw=largeur_pts, solid_capstyle="round", zorder=3, clip_on=True)


def _barres(ax, g):
    df = g["df"]
    idx = list(df.index)
    n, k = len(idx), df.shape[1]
    x = np.arange(n)
    tx, tx2, _, principal = _c(g)
    partiels = set(g.get("partiels", []))
    negatif = bool(np.nanmin(df.astype(float).values) < 0) if df.size else False
    largeur = 0.8 / k
    larg_pts = max(6, min(34, (ax.figure.get_figwidth() * 72 * 0.78 / max(n, 1)) * 0.52 / k))
    ymax = np.nanmax(df.astype(float).values) if df.size else 1
    for j, c in enumerate(df.columns):
        y = df[c].astype(float).values
        pos = x - 0.4 + largeur * (j + 0.5)
        if k == 1 and not negatif and not g.get("signe"):
            fort = int(np.nanargmax(y)) if np.isfinite(y).any() else -1
            cols = [principal if i == fort else INDIGO_CLAIR for i in range(n)]
        elif g.get("signe") and k == 1:
            cols = [VERT if v >= 0 else ROUGE for v in np.nan_to_num(y)]
        else:
            cols = [SERIES[j % len(SERIES)]] * n
        if negatif or g.get("signe"):
            bars = ax.bar(pos, y, largeur * 0.7, color=cols, label=c, zorder=3)
            for b in bars:
                b.set_linewidth(0)
        else:
            _barres_arrondies(ax, pos, y, larg_pts, cols)
            ax.bar(pos, 0, 0.0001, label=c, color=cols[0])
        for p, m, v in zip(pos, idx, y):
            if m in partiels and not np.isnan(v):
                ax.bar([p], [v], largeur * 0.7, color="none", hatch="///", edgecolor=ORANGE, lw=0, zorder=4)
        if n <= 12 and k <= 2:
            for p, v in zip(pos, y):
                if not np.isnan(v):
                    ax.annotate(_num(v), (p, v), xytext=(0, (4 + (0 if negatif or g.get("signe") else larg_pts / 2)) if v >= 0 else -11), textcoords="offset points", ha="center", fontsize=7.5, color=tx, fontweight="bold")
    if k > 1:
        ax.legend(frameon=False, fontsize=8, labelcolor=tx2)
    if g.get("signe") or negatif:
        ax.axhline(0, color=GRIS, lw=0.8)
    ax.set_xlim(-0.6, n - 0.4)
    if "ylim" in g:
        ax.set_ylim(*g["ylim"])
    else:
        ax.set_ylim(min(0, np.nanmin(df.astype(float).values) * 1.15), ymax * 1.15 if ymax > 0 else 1)
    _xticks(ax, idx, rot=45 if max(len(str(i)) for i in idx) > 6 or n > 8 else 0)
    ax.set_xticks(ax.get_xticks())
    _fmt_axe(ax, g)


def _barres_h(ax, g):
    df = g["df"]
    tx, tx2, grille, principal = _c(g)
    idx = [str(i) for i in df.index]
    y = df.iloc[:, 0].astype(float).values
    pos = np.arange(len(idx))
    parts = g.get("parts")
    fort = int(np.nanargmax(y)) if len(y) and np.isfinite(y).any() else -1
    cols = [principal if i == fort else INDIGO_CLAIR for i in range(len(y))]
    if g.get("sombre"):
        cols = [principal if i == fort else "#2A3F85" for i in range(len(y))]
    ax.barh(pos, y, color=cols, height=0.62, zorder=3)
    ax.set_yticks(pos)
    ax.set_yticklabels(idx, fontsize=8, color=tx)
    for i, v in enumerate(y):
        txt = _num(v)
        if parts is not None:
            txt += f"  ({parts[i] * 100:.1f} %)".replace(".", ",")
        ax.annotate(txt, (v, i), xytext=(4, 0), textcoords="offset points", va="center", fontsize=7.5, color=tx, fontweight="bold")
    if g.get("reference"):
        lib, val = g["reference"]
        ax.axvline(val, color=VERT, lw=1.4, ls="--", zorder=4)
        ax.annotate(f"{lib} : {val:,.1f}".replace(".", ","), (val, 1), xycoords=("data", "axes fraction"), xytext=(4, -2), textcoords="offset points", fontsize=7.5, color=VERT, va="top",
                    bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="none", alpha=0.92))
    if "xlim" in g:
        ax.set_xlim(*g["xlim"])
    else:
        ax.set_xlim(0, max(y.max() if len(y) else 1, g["reference"][1] if g.get("reference") else 0) * 1.28)
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", color=grille, lw=0.8, ls=(0, (4, 4)))
    _fmt_axe(ax, g, "x")
    ax.invert_yaxis()


def _double_axe(ax, g):
    df = g["df"]
    tx, tx2, _, principal = _c(g)
    idx = list(df.index)
    x = np.arange(len(idx))
    partiels = set(g.get("partiels", []))
    y1 = df.iloc[:, 0].astype(float).values
    larg_pts = max(8, min(34, (ax.figure.get_figwidth() * 72 * 0.74 / max(len(idx), 1)) * 0.5))
    ax.plot([], [], color=INDIGO_CLAIR, lw=8, label=df.columns[0])
    if np.nanmin(y1) < 0:
        ax.bar(x, y1, 0.55, color=INDIGO_CLAIR, zorder=2)
    else:
        _barres_arrondies(ax, x, y1, larg_pts, [INDIGO_CLAIR] * len(x))
    for xi, m in zip(x, idx):
        if m in partiels:
            ax.bar([xi], [y1[xi]], 0.55, color="none", hatch="///", edgecolor=ORANGE, lw=0, zorder=4)
    ax.set_ylabel(g.get("y_label", df.columns[0]), fontsize=9, color=tx2)
    ax.set_xlim(-0.6, len(idx) - 0.4)
    ax.set_ylim(*g["ylim"]) if "ylim" in g else ax.set_ylim(min(0, np.nanmin(y1)), np.nanmax(y1) * 1.18 if np.nanmax(y1) > 0 else 1)
    ax2 = ax.twinx()
    y2 = df.iloc[:, 1].astype(float).values
    xs, ys = _lisse(x, y2) if len(x) >= 3 else (x, y2)
    ax2.plot(xs, ys, color=principal if g.get("sombre") else INDIGO, lw=2.4, solid_capstyle="round", label=df.columns[1], zorder=5)
    ax2.plot(x, y2, "o", color="white", mec=principal if g.get("sombre") else INDIGO, mew=2, ms=5.5, zorder=6)
    ax2.set_ylabel(g.get("y2_label", df.columns[1]), fontsize=9, color=tx2)
    ax2.tick_params(colors=tx2, labelsize=8, length=0)
    for c in ax2.spines.values():
        c.set_visible(False)
    ax2.set_facecolor("none")
    ax2.set_ylim(*g["y2lim"]) if "y2lim" in g else ax2.set_ylim(0, np.nanmax(y2) * 1.28 if len(df) and np.nanmax(y2) > 0 else 1)
    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, frameon=False, fontsize=8, loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=2, labelcolor=tx2)
    _xticks(ax, idx, rot=45 if len(idx) > 6 else 0)
    _fmt_axe(ax, g)
    _fmt_axe(ax2, g)
    return ax2


def _pareto(ax, g):
    df = g["df"]
    tx, tx2, _, principal = _c(g)
    idx = [str(i) for i in df.index]
    x = np.arange(len(idx))
    y = df.iloc[:, 0].astype(float).values
    larg_pts = max(8, min(30, (ax.figure.get_figwidth() * 72 * 0.74 / max(len(idx), 1)) * 0.38))
    cols = [principal if i == int(np.nanargmax(y)) else INDIGO_CLAIR for i in range(len(y))]
    _barres_arrondies(ax, x, y, larg_pts, cols)
    ax.set_xlim(-0.6, len(idx) - 0.4)
    ax.set_ylim(0, np.nanmax(y) * 1.15)
    ax2 = ax.twinx()
    ax2.plot(x, df.iloc[:, 1].astype(float).values, color=ORANGE, lw=2.2, marker="o", ms=4.5, mfc="white", mew=2, zorder=5)
    ax2.set_ylim(0, 108)
    ax2.set_ylabel(g.get("y2_label", "Part cumulée (%)"), fontsize=9, color=tx2)
    ax2.tick_params(colors=tx2, labelsize=8, length=0)
    for c in ax2.spines.values():
        c.set_visible(False)
    for i, v in enumerate(df.iloc[:, 1].astype(float).values):
        ax2.annotate(f"{v:.0f} %", (i, v), xytext=(0, 7), textcoords="offset points", ha="center", fontsize=7, color="#B45309", bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="none", alpha=0.9))
    ax.set_xticks(x)
    ax.set_xticklabels(idx, rotation=40, ha="right", fontsize=8)
    _fmt_axe(ax, g)


def _histogramme(ax, g):
    df = g["df"]
    tx, tx2, _, principal = _c(g)
    larg = g["largeur_bin"]
    ax.bar(df["_gauche"].values, df["Commandes"].values, width=larg * 0.86, align="edge", color=INDIGO_CLAIR if not g.get("sombre") else "#2A3F85", zorder=2)
    couleurs = [ROUGE, ORANGE, VERT]
    top = df["Commandes"].max()
    for i, (lib, v) in enumerate(g.get("reperes", [])):
        ax.axvline(v, color=couleurs[i % 3], lw=1.8, ls="--", zorder=4)
        ax.annotate(f"{lib} : {v:,.0f} j".replace(",", " "), (v, top * (0.95 - 0.1 * i)), xytext=(6, 0), textcoords="offset points", fontsize=8, color="white", fontweight="bold", zorder=6,
                    bbox=dict(boxstyle="round,pad=0.3,rounding_size=0.5", fc=couleurs[i % 3], ec="none"))
    _fmt_axe(ax, g)


def _heatmap(ax, g):
    from matplotlib.colors import LinearSegmentedColormap
    df = g["df"].astype(float)
    data = df.values
    cmap = LinearSegmentedColormap.from_list("indigo", ["#F2F4FD", "#C9D2F8", "#8A9BEF", "#4B63E0", "#2F4BDA", "#1B2F9E"])
    im = ax.imshow(np.ma.masked_invalid(data), cmap=cmap, aspect="auto")
    ax.set_xticks(range(df.shape[1]))
    ax.set_xticklabels(df.columns, fontsize=8)
    ax.set_yticks(range(df.shape[0]))
    ax.set_yticklabels([str(i) for i in df.index], fontsize=7.5)
    fmt = g.get("format", "{:.1f}")
    vmax = np.nanmax(data) if np.isfinite(data).any() else 1
    for i in range(data.shape[0]):
        for j in range(data.shape[1]):
            v = data[i, j]
            if np.isnan(v):
                continue
            ax.text(j, i, fmt.format(v).replace(".", ","), ha="center", va="center", fontsize=7, color="white" if v > 0.5 * vmax else TEXTE)
    ax.grid(False)
    ax.tick_params(length=0)
    cb = plt.colorbar(im, ax=ax, fraction=0.03, pad=0.02)
    cb.ax.tick_params(labelsize=7, length=0, colors="#8A93A6")
    cb.outline.set_visible(False)


def _prevision(ax, g):
    df = g["df"]
    tx, tx2, _, principal = _c(g)
    idx = list(df.index)
    x = np.arange(len(idx))
    obs = df["Observé"].astype(float).values
    xs, ys = _lisse(x, obs)
    ax.plot(xs, ys, color=principal, lw=2.4, solid_capstyle="round", label="Observé (mois complets)", zorder=3)
    ok = ~np.isnan(obs)
    ax.plot(x[ok], obs[ok], "o", color="white", mec=principal, mew=1.8, ms=4.5, zorder=4)
    if "Rétro-test (prévu à 1 mois)" in df:
        rt = df["Rétro-test (prévu à 1 mois)"].astype(float).values
        ax.plot(x, rt, color=GRIS, lw=1.4, ls=":", marker="s", ms=3, label="Rétro-test : prévu à 1 mois")
    fut = ~np.isnan(df["Prévu"].astype(float).values)
    xf = x[fut]
    ancre = xf[0] - 1
    yp = np.r_[obs[ancre], df["Prévu"].values[fut]]
    ax.plot(np.r_[ancre, xf], yp, color=ORANGE, lw=2.4, ls="--", marker="o", ms=5, mfc="white", mew=2, label="Prévision", zorder=4)
    ax.fill_between(np.r_[ancre, xf], np.r_[obs[ancre], df["Intervalle bas"].values[fut]], np.r_[obs[ancre], df["Intervalle haut"].values[fut]], color=ORANGE, alpha=0.18, lw=0, label="Intervalle d'incertitude (~95 %)")
    ax.legend(frameon=False, fontsize=8, loc="upper left", labelcolor=tx2)
    _xticks(ax, idx)
    _fmt_axe(ax, g)


def _donut(fig, g):
    """Anneau avec valeur centrale et légende à droite (pastilles et pourcentages)."""
    tx, tx2, _, _ = _c(g)
    df = g["df"]
    vals = df.iloc[:, 0].astype(float).values
    labels = [str(i) for i in df.index]
    tot = vals.sum()
    couleurs = [INDIGO, P["cyan"], P["violet"], ORANGE, VERT, "#64748B", "#DB2777", "#94A3B8"]
    ax = fig.add_axes([0.02, 0.04, 0.46, 0.92])
    ax.pie(vals, colors=couleurs[:len(vals)], startangle=90, counterclock=False, wedgeprops=dict(width=0.32, edgecolor="white" if not g.get("sombre") else NAVY, linewidth=2))
    ax.text(0, 0.07, g.get("centre") or f"{tot:,.0f}".replace(",", " "), ha="center", va="center", fontsize=19, fontweight="bold", color=tx)
    ax.text(0, -0.18, g.get("centre_sous", "total"), ha="center", va="center", fontsize=8, color=tx2)
    lg = fig.add_axes([0.52, 0.06, 0.46, 0.88])
    lg.axis("off")
    lg.set_xlim(0, 1)
    lg.set_ylim(0, 1)
    n = len(vals)
    pas = min(0.15, 0.92 / max(n, 1))
    for i, (l, v) in enumerate(zip(labels, vals)):
        y = 0.5 + (n - 1) * pas / 2 - i * pas
        lg.add_patch(matplotlib.patches.Circle((0.03, y), 0.025, color=couleurs[i % len(couleurs)], transform=lg.transData))
        lg.text(0.09, y, l[:26], va="center", fontsize=8.5, color=tx)
        lg.text(0.99, y, f"{v / tot * 100:.1f} %".replace(".", ",") if tot else "", va="center", ha="right", fontsize=8.5, color=tx, fontweight="bold")


# Centres approximatifs (latitude, longitude) des 27 unités fédératives et leur région : repères géographiques, pas des données de ventes.
_UF = {"AC": (-9.0, -70.8, "Nord"), "AL": (-9.6, -36.8, "Nord-Est"), "AM": (-3.4, -65.0, "Nord"), "AP": (1.4, -51.8, "Nord"), "BA": (-12.5, -41.7, "Nord-Est"), "CE": (-5.2, -39.3, "Nord-Est"),
       "DF": (-15.8, -47.8, "Centre-Ouest"), "ES": (-19.6, -40.7, "Sud-Est"), "GO": (-15.9, -49.8, "Centre-Ouest"), "MA": (-5.0, -45.3, "Nord-Est"), "MG": (-18.5, -44.5, "Sud-Est"),
       "MS": (-20.5, -54.5, "Centre-Ouest"), "MT": (-12.9, -56.1, "Centre-Ouest"), "PA": (-3.8, -52.0, "Nord"), "PB": (-7.1, -36.8, "Nord-Est"), "PE": (-8.4, -37.9, "Nord-Est"),
       "PI": (-7.7, -42.7, "Nord-Est"), "PR": (-24.6, -51.6, "Sud"), "RJ": (-22.3, -42.7, "Sud-Est"), "RN": (-5.8, -36.6, "Nord-Est"), "RO": (-10.9, -62.8, "Nord"), "RR": (2.1, -61.4, "Nord"),
       "RS": (-29.7, -53.3, "Sud"), "SC": (-27.3, -50.5, "Sud"), "SE": (-10.6, -37.4, "Nord-Est"), "SP": (-22.2, -48.8, "Sud-Est"), "TO": (-10.2, -48.3, "Nord")}
_REGIONS = {"Nord": P["cyan"], "Nord-Est": ORANGE, "Centre-Ouest": VERT, "Sud-Est": INDIGO, "Sud": P["violet"]}


def regions():
    """Région (Nord, Nord-Est, Centre-Ouest, Sud-Est, Sud) de chaque code d'État."""
    return {k: v[2] for k, v in _UF.items()}


def _carte_bresil(fig, g):
    """Bulles proportionnelles à la valeur par État, positionnées sur longitude/latitude ; légende : parts par région."""
    tx, tx2, _, _ = _c(g)
    s = g["df"].iloc[:, 0].astype(float)
    s = s[[i for i in s.index if i in _UF]]
    ax = fig.add_axes([0.0, 0.0, 0.58, 1.0])
    ax.axis("off")
    ax.set_aspect("equal")
    ax.scatter([v[1] for v in _UF.values()], [v[0] for v in _UF.values()], s=14, color="#E3E8F4", zorder=1)
    mx = s.max() if len(s) else 1
    for uf, v in s.items():
        la, lo, rg = _UF[uf]
        ax.scatter([lo], [la], s=60 + 900 * (v / mx if mx else 0), color=_REGIONS[rg], alpha=0.78, edgecolor="white", lw=1.2, zorder=3)
        ax.annotate(uf, (lo, la), ha="center", va="center", fontsize=6.5, color="white" if v / mx > 0.15 else tx, fontweight="bold", zorder=4)
    ax.set_xlim(-74, -33)
    ax.set_ylim(-34, 6)
    parts = {}
    for uf, v in s.items():
        parts[_UF[uf][2]] = parts.get(_UF[uf][2], 0) + v
    tot = sum(parts.values()) or 1
    lg = fig.add_axes([0.6, 0.1, 0.4, 0.8])
    lg.axis("off")
    lg.set_xlim(0, 1)
    lg.set_ylim(0, 1)
    lg.text(0, 0.98, g.get("legende_titre", "Part par région"), fontsize=9, fontweight="bold", color=tx, va="top")
    for i, (r, v) in enumerate(sorted(parts.items(), key=lambda kv: -kv[1])):
        y = 0.82 - i * 0.14
        lg.add_patch(matplotlib.patches.Circle((0.04, y), 0.03, color=_REGIONS[r], transform=lg.transData))
        lg.text(0.12, y, r, va="center", fontsize=8.5, color=tx)
        lg.text(1.0, y, f"{v / tot * 100:.0f} %", va="center", ha="right", fontsize=8.5, color=tx, fontweight="bold")


def _boite(ax, x, y, w, h, texte, couleur=INDIGO_CLAIR, fs=8):
    ax.add_patch(matplotlib.patches.FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.01,rounding_size=0.015", fc=couleur, ec=INDIGO, lw=1))
    ax.text(x + w / 2, y + h / 2, texte, ha="center", va="center", fontsize=fs, color=TEXTE)


def _fleche(ax, a, b):
    ax.annotate("", xy=b, xytext=a, arrowprops=dict(arrowstyle="->", color=INDIGO, lw=1.3))


def _schema_donnees(fig, g):
    ax = fig.add_subplot(111)
    ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off")
    pos = {"customers": (0.02, 0.68), "orders": (0.36, 0.68), "order_reviews": (0.70, 0.84), "order_payments": (0.70, 0.62), "order_items": (0.36, 0.36),
           "products": (0.02, 0.36), "sellers": (0.70, 0.30), "category_translation": (0.02, 0.06), "geolocation": (0.70, 0.04)}
    desc = {"customers": "customers\ncustomer_id (PK)\ncustomer_unique_id", "orders": "orders\norder_id (PK)\nstatut, dates", "order_reviews": "order_reviews\nreview_id, order_id\nnote 1 à 5",
            "order_payments": "order_payments\norder_id, séquence\nmoyen, montant", "order_items": "order_items\norder_id, item\nprix, frais de port", "products": "products\nproduct_id (PK)\ncatégorie",
            "sellers": "sellers\nseller_id (PK)\nÉtat", "category_translation": "category_translation\ncatégorie portugais\n→ anglais", "geolocation": "geolocation\nzip_code_prefix\nlat, lng (sans clé)"}
    w, h = 0.26, 0.15
    for n, (x, y) in pos.items():
        _boite(ax, x, y, w, h, desc[n], couleur="#e0e7ff" if n in ("orders", "order_items") else "#f1f5f9")
    def c(n, cote):
        x, y = pos[n]
        return {"g": (x, y + h / 2), "d": (x + w, y + h / 2), "h": (x + w / 2, y + h), "b": (x + w / 2, y)}[cote]
    _fleche(ax, c("orders", "g"), c("customers", "d"))
    _fleche(ax, c("order_items", "h"), c("orders", "b"))
    _fleche(ax, c("order_payments", "g"), c("orders", "d"))
    _fleche(ax, c("order_reviews", "g"), c("orders", "d"))
    _fleche(ax, c("order_items", "g"), c("products", "d"))
    _fleche(ax, c("order_items", "d"), c("sellers", "g"))
    ax.annotate("", xy=c("category_translation", "h"), xytext=c("products", "b"), arrowprops=dict(arrowstyle="-", color=GRIS, lw=1.2, ls="--"))
    ax.text(0.15, 0.285, "lien par nom de catégorie\n(sans clé étrangère)", fontsize=7, color="#64748b", ha="center")
    ax.text(0.57, 0.02, "geolocation : jointure possible par préfixe de code postal", fontsize=7, color="#64748b", ha="right")


def _schema_pipeline(fig, g):
    ax = fig.add_subplot(111)
    ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off")
    etapes = [("1. Ingestion", "9 CSV bruts\n(data/raw)"), ("2. Nettoyage", "CSV nettoyés\n(data/processed)\njournal des traitements"), ("3. Modélisation", "MySQL :\nclés, relations,\nindex"),
              ("4. Calcul", "src/etl, src/kpi,\nsrc/mining, src/app\n+ tests"), ("5. Affichage", "Streamlit\n3 profils + Accueil\n+ Qualité")]
    n = len(etapes)
    w = 0.15
    for i, (t, d) in enumerate(etapes):
        x = 0.025 + i * (w + 0.05)
        _boite(ax, x, 0.3, w, 0.4, f"{t}\n\n{d}", couleur="#e0e7ff" if i in (3, 4) else "#f1f5f9", fs=7.5)
        if i < n - 1:
            _fleche(ax, (x + w, 0.5), (x + w + 0.05, 0.5))
    ax.text(0.5, 0.12, "Le tableau de bord lit les CSV nettoyés ; MySQL sert à la base relationnelle et aux requêtes SQL de contrôle.", ha="center", fontsize=8, color="#64748b")


def figure(g, largeur=9.0, hauteur=3.9):
    """Figure matplotlib (fond transparent) d'un graphique de page."""
    t = g["type"]
    if t in ("schema_donnees", "schema_pipeline"):
        fig = plt.figure(figsize=(largeur, 4.6 if t == "schema_donnees" else 2.8))
        fig.patch.set_alpha(0)
        (_schema_donnees if t == "schema_donnees" else _schema_pipeline)(fig, g)
        return fig
    if t in ("donut", "carte_bresil"):
        fig = plt.figure(figsize=(largeur * 0.72, 3.4 if t == "donut" else 3.8))
        fig.patch.set_alpha(0)
        (_donut if t == "donut" else _carte_bresil)(fig, g)
        return fig
    n = len(g["df"])
    if t == "barres_h":
        hauteur = max(2.4, 0.38 * n + 1.2)
    elif t == "heatmap":
        hauteur = max(3.0, 0.34 * g["df"].shape[0] + 1.2)
    fig, ax = plt.subplots(figsize=(largeur, hauteur))
    fig.patch.set_alpha(0)
    _style(ax, g)
    fonctions = {"ligne": _ligne, "barres": _barres, "barres_h": _barres_h, "double_axe": _double_axe, "pareto": _pareto, "histogramme": _histogramme, "heatmap": _heatmap, "prevision": _prevision}
    if t not in fonctions:
        plt.close(fig)
        raise ValueError(f"type de graphique inconnu : {t}")
    fonctions[t](ax, g)
    if t == "heatmap":
        ax.grid(False)
    fig.tight_layout()
    return fig


def png_base64(g, dpi=150, largeur=9.0):
    """Image PNG (fond transparent) du graphique, encodée en base64 pour une carte HTML."""
    fig = figure(g, largeur=largeur)
    tampon = io.BytesIO()
    fig.savefig(tampon, format="png", dpi=dpi, transparent=True, bbox_inches="tight")
    plt.close(fig)
    return base64.b64encode(tampon.getvalue()).decode("ascii")


def types_pris_en_charge():
    return ("ligne", "barres", "barres_h", "double_axe", "pareto", "histogramme", "heatmap", "prevision", "donut", "carte_bresil", "schema_donnees", "schema_pipeline")
