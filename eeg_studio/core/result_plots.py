"""Plot drawing for the Results page, separate from Qt so it can be exported and tested (Update 10).

Every draw function returns the DataFrame that was plotted, so "Export plot data" writes exactly what is on screen.
"""
from __future__ import annotations

from typing import Dict, Optional

import numpy as np
import pandas as pd

MAX_GROUPS = 40
SCATTER_MAX_POINTS = 20_000
DEFAULT_COLORS = {"bg": "#ffffff", "fg": "#000000", "mu": "#666666", "acc": "#2f6fed", "bd": "#cccccc"}


def _style(ax, c: Dict[str, str]) -> None:
    for s in ax.spines.values():
        s.set_color(c["bd"])
    ax.tick_params(colors=c["mu"])
    ax.xaxis.label.set_color(c["fg"])
    ax.yaxis.label.set_color(c["fg"])
    ax.grid(True, color=c["bd"], alpha=0.5, linewidth=0.6)
    ax.set_axisbelow(True)


# ── mouse readout (1.16.0): every draw function leaves `ax.eegs_hover(x, y)` -> (text, (x, y)) or None ──
def _num(v) -> str:
    return "n/a" if v is None or not np.isfinite(v) else f"{v:.4g}"


def _nearest(ax, xs, ys, x, y, radius: float = 12.0):
    """Index of the plotted point within `radius` screen pixels of the pointer, or None."""
    if not len(xs):
        return None
    pts = ax.transData.transform(np.column_stack([xs, ys]))
    d = np.hypot(*(pts - ax.transData.transform((x, y))).T)
    i = int(np.nanargmin(d))
    return i if d[i] <= radius else None


def _row_label(df: pd.DataFrame, idx) -> str:
    parts = [f"{k} {df.at[idx, k]}" for k in ("subject", "condition", "channel", "epoch") if k in df.columns]
    return ", ".join(parts)


def histogram(ax, df: pd.DataFrame, feat: str, c: Optional[dict] = None, noun: str = "values") -> pd.DataFrame:
    c = {**DEFAULT_COLORS, **(c or {})}
    v = df[feat].replace([np.inf, -np.inf], np.nan).dropna().to_numpy()
    out = pd.DataFrame({feat: v})
    if len(v):
        counts, edges, _ = ax.hist(v, bins=min(40, max(5, int(np.sqrt(len(v))))), color=c["acc"], edgecolor=c["bg"],
                                   alpha=0.9)

        def hover(x, y):
            if not edges[0] <= x <= edges[-1]:
                return None
            i = min(int(np.searchsorted(edges, x, side="right")) - 1, len(counts) - 1)
            return (f"{feat} {_num(edges[i])} to {_num(edges[i + 1])}\n{int(counts[i])} {noun} "
                    f"({100 * counts[i] / len(v):.1f}% of {len(v):,})"), (x, float(counts[i]))

        ax.eegs_hover = hover
        ax.yaxis.get_major_locator().set_params(integer=True)        # counts are whole numbers
    ax.set_xlabel(feat)
    ax.set_ylabel(f"Number of {noun}")
    ax.set_title(f"Distribution of {feat}  (n = {len(v):,})", color=c["fg"], fontsize=10)
    _style(ax, c)
    return out


def by_group(ax, df: pd.DataFrame, feat: str, group: str, one_row_per_group: bool, c: Optional[dict] = None) -> pd.DataFrame:
    c = {**DEFAULT_COLORS, **(c or {})}
    d = df[[group, feat]].replace([np.inf, -np.inf], np.nan)
    grp = d.groupby(group, sort=False)[feat]
    order = list(grp.groups.keys())[:MAX_GROUPS]
    data = [grp.get_group(o).dropna().to_numpy() for o in order]
    # bars only when every group really has a single value; otherwise a bar would show just the first row
    one_row_per_group = one_row_per_group and all(len(x) <= 1 for x in data)
    if one_row_per_group:
        ax.bar(range(len(order)), [x[0] if len(x) else np.nan for x in data], color=c["acc"])
        ax.set_xticks(range(len(order)))

        def hover(x, y):
            i = int(round(x))
            if not (0 <= i < len(order) and abs(x - i) <= 0.4 and len(data[i])):
                return None
            return f"{group} {order[i]}\n{feat} = {_num(data[i][0])}", (i, float(data[i][0]))
    else:
        keep = [i for i, x in enumerate(data) if len(x)]
        order, data = [order[i] for i in keep], [data[i] for i in keep]
        if data:
            ax.boxplot(data, patch_artist=True, boxprops=dict(facecolor=c["acc"], color=c["acc"], alpha=0.8),
                       medianprops=dict(color=c["bg"]), whiskerprops=dict(color=c["mu"]),
                       capprops=dict(color=c["mu"]), flierprops=dict(markeredgecolor=c["mu"], markersize=3))
        ax.set_xticks(range(1, len(order) + 1))

        def hover(x, y):
            i = int(round(x)) - 1
            if not (0 <= i < len(data) and abs(x - i - 1) <= 0.4):
                return None
            q1, med, q3 = np.percentile(data[i], [25, 50, 75])
            return (f"{group} {order[i]}  (n = {len(data[i]):,})\nmedian {_num(med)}, mean {_num(data[i].mean())}\n"
                    f"25-75%: {_num(q1)} to {_num(q3)}\nmin {_num(data[i].min())}, max {_num(data[i].max())}\n"
                    f"at pointer: {_num(y)}"), (x, y)
    ax.eegs_hover = hover
    ax.set_xticklabels([str(o) for o in order], rotation=60, ha="right", fontsize=8)
    ax.set_xlabel(group)
    ax.set_ylabel(feat)
    ax.set_title(f"{feat} by {group}" + ("  (first 40 groups)" if d[group].nunique() > MAX_GROUPS else ""),
                 color=c["fg"], fontsize=10)
    _style(ax, c)
    rows = [(o, v) for o, x in zip(order, data) for v in x]
    return pd.DataFrame(rows, columns=[group, feat])


def scatter(ax, df: pd.DataFrame, f1: str, f2: str, c: Optional[dict] = None) -> pd.DataFrame:
    c = {**DEFAULT_COLORS, **(c or {})}
    sub = df[[f1, f2]].replace([np.inf, -np.inf], np.nan).dropna()
    if len(sub) > SCATTER_MAX_POINTS:
        sub = sub.sample(n=SCATTER_MAX_POINTS, random_state=0)
    ax.scatter(sub[f1], sub[f2], s=14, color=c["acc"], alpha=0.7, linewidths=0)
    xs, ys = sub[f1].to_numpy(dtype=float), sub[f2].to_numpy(dtype=float)

    def hover(x, y):
        i = _nearest(ax, xs, ys, x, y)
        if i is None:
            return None
        head = _row_label(df, sub.index[i])
        return (f"{head}\n" if head else "") + f"{f1} = {_num(xs[i])}\n{f2} = {_num(ys[i])}", (xs[i], ys[i])

    ax.eegs_hover = hover
    ax.set_xlabel(f1)
    ax.set_ylabel(f2)
    title = f"{f2} vs {f1}"
    if len(sub) > 2 and sub[f1].std() > 0 and sub[f2].std() > 0:
        title += f"   r = {np.corrcoef(sub[f1], sub[f2])[0, 1]:.3f}  (n = {len(sub):,})"
    ax.set_title(title, color=c["fg"], fontsize=10)
    _style(ax, c)
    return sub


def matrix(fig, ax, mat, channels, key: str, title: str = "", c: Optional[dict] = None) -> pd.DataFrame:
    """Connectivity heat map with a labelled colour bar; returns the matrix as a labelled table."""
    from . import conn_view
    c = {**DEFAULT_COLORS, **(c or {})}
    im = conn_view.plot_matrix(ax, mat, channels, key, title)
    cb = fig.colorbar(im, ax=ax, fraction=0.046, pad=0.03)
    cb.set_label(conn_view.info_for(key)["label"], color=c["fg"])
    cb.ax.tick_params(colors=c["mu"])
    ax.title.set_color(c["fg"])
    ax.tick_params(colors=c["mu"])
    ax.xaxis.label.set_color(c["fg"])
    ax.yaxis.label.set_color(c["fg"])
    values = np.asarray(mat, dtype=float)
    directed = conn_view.info_for(key)["directed"]

    def hover(x, y):
        i, j = int(round(y)), int(round(x))
        if not (0 <= i < len(channels) and 0 <= j < len(channels)) or i == j:
            return None
        link = "→" if directed else "–"
        return f"{channels[i]} {link} {channels[j]}\n{conn_view.info_for(key)['label']} = {_num(values[i, j])}", (j, i)

    ax.eegs_hover = hover
    return pd.DataFrame(values, index=channels, columns=channels)


# ───────────────────────────── PCA of the feature table (exploration, Update 15) ─────────────────────────────
PCA_MIN_FEATURES = 3
PCA_MAX_COMPONENTS = 10


def pca_fit(df: pd.DataFrame, feats, group: Optional[str] = None, n_components: int = PCA_MAX_COMPONENTS) -> dict:
    """Principal components of the chosen feature columns (each column standardised, rows with a missing value left out).

    Returns {'scores': DataFrame, 'loadings': DataFrame (feature x PC), 'explained': array, 'n_rows': int, 'dropped': list}.
    Exploration only: it shows how the features vary together. It is not used for any later analysis, and rows of one
    subject are not independent, so no test or p-value is given.
    """
    from sklearn.decomposition import PCA
    feats = [f for f in feats if f in df.columns]
    X = df[feats].apply(pd.to_numeric, errors="coerce").replace([np.inf, -np.inf], np.nan)
    keep = [f for f in feats if X[f].notna().mean() >= 0.5 and X[f].nunique(dropna=True) > 1]     # drop empty / constant columns
    dropped = [f for f in feats if f not in keep]
    if len(keep) < PCA_MIN_FEATURES:
        raise ValueError(f"PCA needs at least {PCA_MIN_FEATURES} usable features (got {len(keep)}); choose a larger category")
    X = X[keep].dropna()
    if len(X) < 5:
        raise ValueError("PCA needs at least 5 rows without missing values")
    Z = (X - X.mean()) / X.std(ddof=0)
    k = int(min(n_components, len(keep), len(X) - 1))
    p = PCA(n_components=k, svd_solver="full").fit(Z.to_numpy())
    sc = p.transform(Z.to_numpy())
    cols = [f"PC{i + 1}" for i in range(k)]
    scores = pd.DataFrame(sc, columns=cols, index=X.index)
    if group and group in df.columns:
        scores.insert(0, group, df.loc[X.index, group].astype(str).to_numpy())
    loadings = pd.DataFrame(p.components_.T, index=keep, columns=cols)
    return {"scores": scores, "loadings": loadings, "explained": p.explained_variance_ratio_, "n_rows": len(X), "dropped": dropped}


def pca_plot(fig, df: pd.DataFrame, feats, group: Optional[str], c: Optional[dict] = None) -> dict:
    """Left: PC1 against PC2 (coloured by group). Right: variance explained per component (bars) and cumulative (line)."""
    c = {**DEFAULT_COLORS, **(c or {})}
    r = pca_fit(df, feats, group)
    sc, ev = r["scores"], r["explained"]
    a1, a2 = fig.add_subplot(121), fig.add_subplot(122)
    for a in (a1, a2):
        a.set_facecolor(c["bg"])
    if len(ev) >= 2:
        palette = ["#2f6fed", "#e8590c", "#2f9e44", "#ae3ec9", "#f59f00", "#1098ad", "#d6336c", "#495057"]
        if group and group in sc.columns and 1 < sc[group].nunique() <= len(palette):
            for i, (g, d) in enumerate(sc.groupby(group, sort=False)):
                a1.scatter(d["PC1"], d["PC2"], s=14, color=palette[i], alpha=0.75, linewidths=0, label=str(g))
            a1.legend(fontsize=8, frameon=False, labelcolor=c["fg"])
        else:
            a1.scatter(sc["PC1"], sc["PC2"], s=14, color=c["acc"], alpha=0.7, linewidths=0)
        a1.set_xlabel(f"PC1 ({100 * ev[0]:.1f} %)")
        a1.set_ylabel(f"PC2 ({100 * ev[1]:.1f} %)")
    a1.set_title(f"PCA of {len(r['loadings'])} features  (n = {r['n_rows']:,} rows)", color=c["fg"], fontsize=10)
    x = np.arange(1, len(ev) + 1)
    a2.bar(x, 100 * ev, color=c["acc"], alpha=0.9)
    a2.plot(x, 100 * np.cumsum(ev), color=c["fg"], marker="o", markersize=3, linewidth=1)
    a2.set_xticks(x)
    cum = 100 * np.cumsum(ev)

    def hover_scree(px, py):
        i = int(round(px)) - 1
        if not (0 <= i < len(ev) and abs(px - i - 1) <= 0.45):
            return None
        return f"PC{i + 1}\nvariance {100 * ev[i]:.1f}%\ncumulative {cum[i]:.1f}%", (i + 1, 100 * ev[i])

    a2.eegs_hover = hover_scree
    if len(ev) >= 2:
        px1, py1 = sc["PC1"].to_numpy(dtype=float), sc["PC2"].to_numpy(dtype=float)

        def hover_scores(px, py):
            i = _nearest(a1, px1, py1, px, py)
            if i is None:
                return None
            head = _row_label(df, sc.index[i])
            return (f"{head}\n" if head else "") + f"PC1 = {_num(px1[i])}\nPC2 = {_num(py1[i])}", (px1[i], py1[i])

        a1.eegs_hover = hover_scores
    a2.set_xlabel("Component")
    a2.set_ylabel("Variance explained (%)")
    a2.set_title("Scree plot (line = cumulative)", color=c["fg"], fontsize=10)
    _style(a1, c)
    _style(a2, c)
    fig.tight_layout()
    return r
