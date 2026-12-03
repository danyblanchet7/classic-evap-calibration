"""Évaluation ANNUELLE : une valeur par an (obs agrégées vs sortie CLASSIC annual).

- obs_annual / sim_annual : agrégation à l'année
- annual_perf             : table Year / OBS / SIM / n_months pour une variable
- annual_overview         : séries annuelles OBS vs CLASSIC (une grille)
- annual_scatter          : OBS vs CLASSIC avec droite 1:1 (étiquette = année)
- metrics_annual          : tableau de métriques (N = nombre d'années)
- annual_table            : table longue Variable / Year / OBS / SIM (pour vérifier les années)

Fonctionne aussi si la sortie CLASSIC n'est pas annuelle (elle est alors moyennée par année).
"""
import math
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator

from . import style
from .metrics import calculate_metrics

MIN_N_FOR_R = 5      # en dessous : pas de r, R2, NSE, KGE, NRMSE (non fiables)


# ------------------------------------------------------------------ agrégation
def obs_annual(obs, col, min_month_cov=0.7, min_months=12):
    """Moyenne annuelle des obs = moyenne des moyennes mensuelles.

    Un mois n'est valide que s'il a >= min_month_cov des pas de temps attendus ;
    une année n'est gardée que si elle a >= min_months mois valides (12 = année complète).
    Évite qu'un trou saisonnier (ex. hiver) biaise la moyenne annuelle.
    """
    s = obs.set_index("Date")[col].astype(float)
    step_s = obs["Date"].diff().median().total_seconds()
    m = s.resample("MS").agg(["mean", "count"])
    expected = np.asarray(m.index.days_in_month) * 86400.0 / step_s
    m.loc[(m["count"].values / expected) < min_month_cov, "mean"] = np.nan
    g = m["mean"].groupby(m.index.year)
    out = pd.DataFrame({"OBS": g.mean(), "n_months": g.count()})
    return out[out["n_months"] >= min_months]


def sim_annual(df, name, year_offset=0):
    """Série annuelle CLASSIC indexée par année (df : colonnes Date, name).

    Si le pas de temps est < ~1 an, on moyenne par année. year_offset corrige un
    horodatage en fin de période (ex. 1er janv. de l'année suivante -> -1).
    """
    s = df.set_index("Date")[name].astype(float).sort_index()
    if len(s) > 1 and s.index.to_series().diff().median() < pd.Timedelta(days=300):
        s = s.resample("YS").mean()
    s = s.groupby(np.asarray(s.index.year) + year_offset).mean()
    s.name = "SIM"
    return s


def annual_perf(ctx, v):
    """DataFrame Year / OBS / n_months / SIM sur les années communes."""
    cfg = ctx.cfg
    o = obs_annual(ctx.obs, v.obs, cfg.annual_min_month_cov, cfg.annual_min_months)
    s = sim_annual(ctx.classic[v.sim], v.sim, cfg.sim_year_offset)
    perf = o.join(s, how="inner").dropna(subset=["OBS", "SIM"])
    perf.index.name = "Year"
    return perf.reset_index()


# ---------------------------------------------------------------------- métriques
def annual_metrics(perf):
    m = calculate_metrics(perf["OBS"], perf["SIM"])
    if m["N"] < 2:
        return m
    mo = perf["OBS"].mean()
    m["Bias_pct"] = 100 * m["Bias"] / mo if mo else np.nan
    if m["N"] < MIN_N_FOR_R:
        for k in ("NRMSE", "r", "R2", "NSE", "KGE"):
            m.pop(k, None)
    return m


def _txt(m, units):
    if "RMSE" not in m:
        return f"N={m['N']} (données insuffisantes)"
    t = f"N={m['N']} · RMSE={m['RMSE']:.3g} · biais={m['Bias']:+.3g} {units}"
    return f"r={m['r']:.2f} · " + t if "r" in m else t


def metrics_annual(ctx, variables):
    rows = []
    for v in variables:
        if not ctx.available(v):
            continue
        perf = annual_perf(ctx, v)
        if perf.empty:
            continue
        m = annual_metrics(perf)
        row = {"Variable": v.obs, "Unités": v.units,
               "Années": f"{int(perf['Year'].min())}-{int(perf['Year'].max())}",
               "OBS_moy": perf["OBS"].mean(), "SIM_moy": perf["SIM"].mean(),
               "IAV_obs": perf["OBS"].std(), "IAV_sim": perf["SIM"].std(), **m}
        if len(perf) >= MIN_N_FOR_R:     # corrélation des anomalies interannuelles
            row["IAV_r"] = float(np.corrcoef(perf["OBS"] - perf["OBS"].mean(),
                                             perf["SIM"] - perf["SIM"].mean())[0, 1])
        rows.append(row)
    return pd.DataFrame(rows)


def annual_table(ctx, variables):
    parts = []
    for v in variables:
        if ctx.available(v):
            p = annual_perf(ctx, v)
            if not p.empty:
                parts.append(p.assign(Variable=v.obs, Unités=v.units))
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()


# ------------------------------------------------------------------------ figures
def _grid(ctx, variables, draw, cell, path, title):
    variables = [v for v in variables if ctx.available(v)]
    if not variables:
        raise ValueError("aucune variable disponible")
    ncols = 3
    nrows = math.ceil(len(variables) / ncols)
    fig, axes = plt.subplots(nrows, ncols, figsize=(cell[0] * ncols, cell[1] * nrows),
                             squeeze=False)
    for ax in axes.ravel()[len(variables):]:
        ax.axis("off")
    for ax, v in zip(axes.ravel(), variables):
        perf = annual_perf(ctx, v)
        if perf.empty:
            ax.text(0.5, 0.5, "pas de données communes", ha="center", va="center",
                    transform=ax.transAxes, color="gray")
            ax.set_title(v.name, fontsize=9)
            continue
        draw(ax, perf, v)
        ax.set_title(f"{v.name}\n{_txt(annual_metrics(perf), v.units)}", fontsize=9)
    fig.suptitle(title)
    fig.tight_layout()
    return style.save(fig, path)


def _draw_series(ax, perf, v):
    style.plot_obs_sim(ax, perf["Year"], perf["OBS"], perf["SIM"], marker="o", ms=5)
    ax.xaxis.set_major_locator(MaxNLocator(integer=True))
    ax.tick_params(axis="x", rotation=45)
    ax.set_ylabel(v.units)
    ax.legend(fontsize=7)


def _draw_scatter(ax, perf, v):
    ax.scatter(perf["OBS"], perf["SIM"], color=style.SIM_COLOR)
    for _, r in perf.iterrows():
        ax.annotate(str(int(r["Year"])), (r["OBS"], r["SIM"]), fontsize=7,
                    xytext=(3, 3), textcoords="offset points")
    lo = min(perf["OBS"].min(), perf["SIM"].min())
    hi = max(perf["OBS"].max(), perf["SIM"].max())
    pad = 0.05 * (hi - lo) if hi > lo else 1
    ax.plot([lo - pad, hi + pad], [lo - pad, hi + pad], "--", color="gray", lw=1)
    ax.set_xlabel(f"{style.OBS_LABEL} ({v.units})")
    ax.set_ylabel(f"{style.SIM_LABEL} ({v.units})")


def annual_overview(ctx, variables, out_dir, name="annual_series_all_variables.png"):
    return _grid(ctx, variables, _draw_series, (5.6, 3.6), f"{out_dir}/{name}",
                 "Moyennes annuelles : obs vs CLASSIC (année par année)")


def annual_scatter(ctx, variables, out_dir, name="annual_scatter_all_variables.png"):
    return _grid(ctx, variables, _draw_scatter, (4.6, 4.2), f"{out_dir}/{name}",
                 "Moyennes annuelles : obs vs CLASSIC (1 point = 1 année, pointillé = 1:1)")
