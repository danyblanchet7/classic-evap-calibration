
"""
Variable-by-variable quantitative evaluation (steps 01, 02, 03 and 05).

- annual_overview    : annual mean (monthly cycle) of all variables, one figure
- example_year       : one complete year (daily means), all variables
- six_panel          : 6 panels per variable = annual mean + the 5 selected periods
- metrics_all_years  : daily metrics table (all years) + IAV
"""

import math
import pandas as pd
import matplotlib.pyplot as plt
from . import style
from .metrics import calculate_metrics, iav
from .prepare import align, is_daily

MONTHS = list("JFMAMJJASOND")


def metrics_text(m, units):
    if "RMSE" not in m:
        return "insufficient data"
    return (
        f"r={m['r']:.2f} · R²={m['R2']:.2f} · "
        f"RMSE={m['RMSE']:.3g} · Bias={m['Bias']:+.3g} {units}"
    )


# Annual cycle
def annual_cycle(perf):
    """Interannual mean and standard deviation of monthly means (index = months 1..12)."""
    monthly = perf.set_index("Date")[["OBS", "SIM"]].resample("MS").mean().dropna()
    g = monthly.groupby(monthly.index.month)
    return g.mean(), g.std()


def draw_annual_cycle(ax, perf):
    mean, std = annual_cycle(perf)

    for key, color, label in (
        ("OBS", style.OBS_COLOR, style.OBS_LABEL),
        ("SIM", style.SIM_COLOR, style.SIM_LABEL)
    ):
        ax.plot(mean.index, mean[key], color=color, marker="o", ms=4, label=label)
        ax.fill_between(
            mean.index,
            mean[key] - std[key],
            mean[key] + std[key],
            color=color,
            alpha=0.12
        )

    ax.set_xticks(range(1, 13))
    ax.set_xticklabels(MONTHS)


def _no_data(ax, title):
    ax.text(
        0.5, 0.5,
        "No overlapping data",
        ha="center",
        va="center",
        transform=ax.transAxes,
        color="gray"
    )
    ax.set_title(title, fontsize=9)


# 01: Annual overview
def annual_overview(ctx, variables, out_dir, name="annual_mean_all_variables.png"):
    """Grid of mean annual cycles (± interannual standard deviation), one panel per variable."""

    variables = [v for v in variables if ctx.available(v)]

    if not variables:
        raise ValueError("No variables available")

    ncols = 3
    nrows = math.ceil(len(variables) / ncols)

    fig, axes = plt.subplots(
        nrows, ncols,
        figsize=(5.6 * ncols, 3.4 * nrows),
        squeeze=False
    )

    for ax in axes.ravel()[len(variables):]:
        ax.axis("off")

    for ax, v in zip(axes.ravel(), variables):
        perf = ctx.daily_perf(v)

        if perf.empty:
            _no_data(ax, v.name)
            continue

        draw_annual_cycle(ax, perf)

        ax.set_title(
            f"{v.name}\n{metrics_text(calculate_metrics(perf['OBS'], perf['SIM']), v.units)}",
            fontsize=9
        )
        ax.set_ylabel(v.units)

    axes[0, 0].legend()

    fig.suptitle(
        "Annual mean: mean monthly cycle (± interannual standard deviation)"
    )

    fig.tight_layout()

    return style.save(fig, f"{out_dir}/{name}")


# 02: Example year
def example_year(ctx, variables, year, out_dir):
    """One complete year of daily means, stacked panels (shared x-axis)."""

    variables = [v for v in variables if ctx.available(v)]

    fig, axes = plt.subplots(
        len(variables), 1,
        figsize=(12, 2.4 * len(variables)),
        sharex=True,
        squeeze=False
    )

    for ax, v in zip(axes.ravel(), variables):
        perf = ctx.daily_perf(v)
        perf = perf[perf["Date"].dt.year == year]

        if perf.empty:
            _no_data(ax, f"{v.name} ({year})")
            continue

        style.plot_obs_sim(
            ax, perf["Date"], perf["OBS"], perf["SIM"], lw=1.0
        )

        ax.set_ylabel(f"{v.name}\n({v.units})", fontsize=8)

        ax.set_title(
            metrics_text(calculate_metrics(perf["OBS"], perf["SIM"]), v.units),
            fontsize=8,
            loc="right"
        )

    axes.ravel()[0].legend(loc="upper left", ncol=2)

    style.concise_dates(axes.ravel()[-1])

    fig.suptitle(f"Example year {year} (daily means)")

    fig.tight_layout()

    return style.save(fig, f"{out_dir}/example_year_{year}.png")


# 03 / 05: Six panels
def six_panel(ctx, var, out_dir):
    """
    Six-panel figure for ONE variable:
    annual mean + each period defined in cfg.periods.

    Period resolution:
    - CLASSIC native timestep if the period lasts <= native_max_days
      and the output is not daily.
    - Daily means otherwise.

    Returns (figure path, list of metric rows).
    """

    cfg = ctx.cfg

    panels = [None] + list(cfg.periods)

    ncols = 3
    nrows = math.ceil(len(panels) / ncols)

    fig, axes = plt.subplots(
        nrows, ncols,
        figsize=(6.3 * ncols, 4.0 * nrows),
        squeeze=False
    )

    for ax in axes.ravel()[len(panels):]:
        ax.axis("off")

    sim_daily_only = is_daily(ctx.classic[var.sim])

    rows = []

    for ax, p in zip(axes.ravel(), panels):

        if p is None:
            title = "Annual mean (monthly cycle)"
            perf = ctx.daily_perf(var)
            res = "Monthly"
            t0, t1 = "", ""

            if not perf.empty:
                draw_annual_cycle(ax, perf)

        else:
            res = (
                "Daily"
                if (sim_daily_only or p.n_days > cfg.native_max_days)
                else "Native"
            )

            perf = align(
                ctx.obs,
                ctx.classic[var.sim],
                ctx.obs_col(var, "daily" if res == "Daily" else "native"),
                var.sim,
                p.t0,
                p.t1,
                resolution="daily" if res == "Daily" else "native",
                min_frac=var.min_frac
            )

            SEASON_TRANSLATIONS = {
                "Hiver": "Winter",
                "Printemps": "Spring",
                "Été": "Summer",
                "Automne": "Autumn",
                "Début d'été": "Early summer",
                "Plein été": "Midsummer",
                "Fonte": "Snowmelt",
                "Sécheresse estivale": "Summer drought",
            }

            season_label = SEASON_TRANSLATIONS.get(p.label, p.label)

            title = f"{season_label}\n{p.start} → {p.end}"
            t0, t1 = p.start, p.end

            if not perf.empty:
                style.plot_obs_sim(
                    ax,
                    perf["Date"],
                    perf["OBS"],
                    perf["SIM"],
                    lw=1.0 if res == "Native" else 1.3
                )

                style.concise_dates(ax)

        if perf.empty:
            _no_data(ax, title)

            rows.append({
                "Variable": var.obs,
                "Panel": title.split("\n")[0],
                "Start": t0,
                "End": t1,
                "Resolution": res,
                "N": 0
            })

            continue

        m = calculate_metrics(perf["OBS"], perf["SIM"])

        ax.set_title(
            f"{title}\n{metrics_text(m, var.units)}",
            fontsize=9
        )

        ax.set_ylabel(var.units)

        rows.append({
            "Variable": var.obs,
            "Panel": title.split("\n")[0],
            "Start": t0,
            "End": t1,
            "Resolution": res,
            **m
        })

    axes[0, 0].legend(loc="best")

    fig.suptitle(
        f"Evaluation of {var.name} ({var.obs} vs {var.sim})",
        fontsize=13
    )

    fig.tight_layout()

    return style.save(
        fig, f"{out_dir}/evaluation_{var.obs}.png"
    ), rows


# Metrics table
def metrics_all_years(ctx, variables):
    """Daily metrics over all overlapping years + interannual variability."""

    rows = []

    for v in variables:
        if not ctx.available(v):
            continue

        perf = ctx.daily_perf(v)

        if perf.empty:
            continue

        rows.append({
            "Variable": v.obs,
            "Units": v.units,
            **calculate_metrics(perf["OBS"], perf["SIM"]),
            **iav(perf)
        })

    return pd.DataFrame(rows)


# Individual plots (1 file per variable)
def annual_single(ctx, v, out_dir):
    """Mean annual cycle of ONE variable, saved in its own file."""

    perf = ctx.daily_perf(v)

    if perf.empty:
        raise ValueError("No overlapping data")

    fig, ax = plt.subplots(figsize=(7, 4.2))

    draw_annual_cycle(ax, perf)

    ax.set_title(
        f"{v.name}: annual mean\n"
        f"{metrics_text(calculate_metrics(perf['OBS'], perf['SIM']), v.units)}",
        fontsize=10
    )

    ax.set_ylabel(v.units)
    ax.legend()

    fig.tight_layout()

    return style.save(
        fig, f"{out_dir}/annual_mean_{v.obs}.png"
    )


def example_year_single(ctx, v, year, out_dir):
    """Example year (daily means) for ONE variable, saved in its own file."""

    perf = ctx.daily_perf(v)
    perf = perf[perf["Date"].dt.year == year]

    if perf.empty:
        raise ValueError(f"No overlapping data in {year}")

    fig, ax = plt.subplots(figsize=(11, 4))

    style.plot_obs_sim(
        ax, perf["Date"], perf["OBS"], perf["SIM"], lw=1.2
    )

    ax.set_ylabel(f"{v.name} ({v.units})")

    ax.set_title(
        f"{v.name}: year {year} | "
        f"{metrics_text(calculate_metrics(perf['OBS'], perf['SIM']), v.units)}",
        fontsize=10
    )

    ax.legend(loc="upper left", ncol=2)

    style.concise_dates(ax)

    fig.tight_layout()

    return style.save(
        fig, f"{out_dir}/example_year_{year}_{v.obs}.png"
    )


# Mean year (average over ALL years of the dataset)
def mean_year_series(perf):
    """Mean (and interannual std) of daily values for each calendar day, over all years.

    Index = dates of a dummy year (2001); 29 Feb is dropped. Returns (mean, std, n_years) DataFrames/Series.
    """
    d = perf.set_index("Date")[["OBS", "SIM"]]
    d = d[~((d.index.month == 2) & (d.index.day == 29))]
    g = d.groupby(d.index.month * 100 + d.index.day)
    mean, std, n = g.mean(), g.std(), g.count()["OBS"]
    idx = pd.to_datetime([f"2001-{k // 100:02d}-{k % 100:02d}" for k in mean.index])
    mean.index = std.index = n.index = idx
    return mean, std, n


def _draw_mean_year(ax, perf, lw=1.2):
    mean, std, _ = mean_year_series(perf)
    for key, color, label in (("OBS", style.OBS_COLOR, style.OBS_LABEL), ("SIM", style.SIM_COLOR, style.SIM_LABEL)):
        ax.plot(mean.index, mean[key], color=color, lw=lw, label=label)
        ax.fill_between(mean.index, mean[key] - std[key], mean[key] + std[key], color=color, alpha=0.12)
    style.concise_dates(ax)
    return calculate_metrics(mean["OBS"], mean["SIM"])


def mean_year(ctx, variables, out_dir):
    """One mean year (each calendar day averaged over all years of the dataset), stacked panels."""
    variables = [v for v in variables if ctx.available(v)]
    fig, axes = plt.subplots(len(variables), 1, figsize=(12, 2.4 * len(variables)), squeeze=False)
    for ax, v in zip(axes.ravel(), variables):
        perf = ctx.daily_perf(v)
        if perf.empty:
            _no_data(ax, v.name)
            continue
        m = _draw_mean_year(ax, perf, lw=1.0)
        ax.set_ylabel(f"{v.name}\n({v.units})", fontsize=8)
        ax.set_title(metrics_text(m, v.units), fontsize=8, loc="right")
    axes.ravel()[0].legend(loc="upper left", ncol=2)
    fig.suptitle("Mean year: daily means averaged over all years (± interannual standard deviation)")
    fig.tight_layout()
    return style.save(fig, f"{out_dir}/mean_year_all_variables.png")


def mean_year_single(ctx, v, out_dir):
    """Mean year of ONE variable, saved in its own file."""
    perf = ctx.daily_perf(v)
    if perf.empty:
        raise ValueError("No overlapping data")
    fig, ax = plt.subplots(figsize=(11, 4))
    m = _draw_mean_year(ax, perf)
    ax.set_ylabel(f"{v.name} ({v.units})")
    ax.set_title(f"{v.name} : mean year (all years) | {metrics_text(m, v.units)}", fontsize=10)
    ax.legend(loc="upper left", ncol=2)
    fig.tight_layout()
    return style.save(fig, f"{out_dir}/mean_year_{v.obs}.png")


def mean_year_metrics(ctx, variables):
    """Metrics computed on the mean-year series (daily climatology), one row per variable."""
    rows = []
    for v in variables:
        if not ctx.available(v):
            continue
        perf = ctx.daily_perf(v)
        if perf.empty:
            continue
        mean, _, n = mean_year_series(perf)
        rows.append({"Variable": v.obs, "Units": v.units, "n_years_max": int(n.max()),
                     **calculate_metrics(mean["OBS"], mean["SIM"])})
    return pd.DataFrame(rows)
