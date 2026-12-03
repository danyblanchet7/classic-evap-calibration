"""Évaluation à TROIS résolutions temporelles, pour chaque variable : semi-horaire, journalière, mensuelle.

- semi-horaire : pas de temps de CLASSIC, valeurs MESURÉES des obs (colonne `obs_native` si elle existe),
                 uniquement sur les demi-heures valides des deux séries. Absent si CLASSIC écrit en journalier.
- journalier   : moyennes journalières (obs gap-filled), jours assez complets seulement.
- mensuel      : moyennes des moyennes journalières (mois avec >= `min_frac_monthly` de jours valides).

Sorties : une figure par variable (séries en haut, nuage obs vs CLASSIC en bas, une colonne par résolution)
et un tableau de métriques (Variable x Résolution).
"""
import calendar
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

from . import style
from .metrics import calculate_metrics
from .prepare import align, is_daily

RESOLUTIONS = ("Semi-horaire", "Journalier", "Mensuel")


def _text(m, units):
    if "RMSE" not in m:
        return "données insuffisantes"
    return (f"n={m['N']} · r={m['r']:.2f} · R²={m['R2']:.2f}\n"
            f"RMSE={m['RMSE']:.3g} · biais={m['Bias']:+.3g} {units}")


def perf_native(ctx, v):
    """Date / OBS / SIM au pas de temps de CLASSIC ; vide si CLASSIC est journalier."""
    if is_daily(ctx.classic[v.sim]):
        return pd.DataFrame(columns=["Date", "OBS", "SIM"])
    return align(ctx.obs, ctx.classic[v.sim], ctx.obs_col(v, "native"), v.sim, resolution="native")


def perf_monthly(ctx, v, min_frac_monthly=0.5):
    """Moyennes mensuelles des moyennes journalières (étiquette = 1er jour du mois)."""
    d = ctx.daily_perf(v).set_index("Date")[["OBS", "SIM"]]
    if d.empty:
        return d.reset_index()
    g = d.resample("MS")
    mean, cnt = g.mean(), g.count()
    ndays = pd.Series([calendar.monthrange(t.year, t.month)[1] for t in mean.index], index=mean.index)
    ok = (cnt["OBS"] >= min_frac_monthly * ndays) & (cnt["SIM"] >= min_frac_monthly * ndays)
    return mean[ok].dropna().rename_axis("Date").reset_index()


def perf_by_resolution(ctx, v):
    return {"Semi-horaire": perf_native(ctx, v), "Journalier": ctx.daily_perf(v), "Mensuel": perf_monthly(ctx, v)}


def metrics_by_resolution(ctx, variables):
    """Tableau long : Variable, Unités, Résolution + toutes les métriques."""
    rows = []
    for v in variables:
        if not ctx.available(v):
            continue
        for res, perf in perf_by_resolution(ctx, v).items():
            if perf.empty:
                continue
            rows.append({"Variable": v.obs, "Unités": v.units, "Résolution": res,
                         **calculate_metrics(perf["OBS"], perf["SIM"])})
    return pd.DataFrame(rows)


def plot_resolutions(ctx, v, out_dir):
    """Figure 2 x 3 pour UNE variable : [séries | nuage obs vs CLASSIC] x [semi-horaire | journalier | mensuel]."""
    perfs = perf_by_resolution(ctx, v)
    fig, axes = plt.subplots(2, 3, figsize=(18, 8), squeeze=False)
    for j, res in enumerate(RESOLUTIONS):
        perf = perfs[res]
        a_ts, a_sc = axes[0, j], axes[1, j]
        if perf.empty:
            why = "pas de sortie CLASSIC semi-horaire" if res == "Semi-horaire" else "pas de données communes"
            for a in (a_ts, a_sc):
                a.text(0.5, 0.5, why, ha="center", va="center", transform=a.transAxes, color="gray")
            a_ts.set_title(res)
            continue
        m = calculate_metrics(perf["OBS"], perf["SIM"])
        lw, mk = {"Semi-horaire": (0.3, None), "Journalier": (0.7, None), "Mensuel": (1.4, "o")}[res]
        style.plot_obs_sim(a_ts, perf["Date"], perf["OBS"], perf["SIM"], lw=lw, marker=mk, ms=3)
        style.concise_dates(a_ts)
        a_ts.set_title(f"{res}\n{_text(m, v.units)}", fontsize=9)
        a_ts.set_ylabel(f"{v.name} ({v.units})")
        lo = float(min(perf["OBS"].min(), perf["SIM"].min()))
        hi = float(max(perf["OBS"].max(), perf["SIM"].max()))
        if res == "Semi-horaire" and len(perf) > 500:
            hb = a_sc.hexbin(perf["OBS"], perf["SIM"], gridsize=50, bins="log", mincnt=1, cmap="Blues")
            fig.colorbar(hb, ax=a_sc, label="log10(N)")
        else:
            a_sc.scatter(perf["OBS"], perf["SIM"], s=10, alpha=0.6, color=style.SIM_COLOR)
        a_sc.plot([lo, hi], [lo, hi], "--", color="gray")
        a_sc.set_xlabel(f"{style.OBS_LABEL} ({v.units})")
        a_sc.set_ylabel(f"{style.SIM_LABEL} ({v.units})")
        a_sc.set_title("CLASSIC vs obs (ligne 1:1)", fontsize=9)
    for a in axes[0]:                      # légende sur le 1er panneau qui contient des courbes
        if a.get_legend_handles_labels()[0]:
            a.legend(loc="upper left", fontsize=8)
            break
    fig.suptitle(f"{v.name} : semi-horaire / journalier / mensuel", fontsize=13)
    fig.tight_layout()
    return style.save(fig, f"{out_dir}/resolutions_{v.obs}.png")
