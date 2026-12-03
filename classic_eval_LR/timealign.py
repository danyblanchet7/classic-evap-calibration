"""Alignement horaire de CLASSIC sur l'horodatage des observations (repris de classic_vs_obs.py).

CLASSIC écrit en UTC / heure du modèle ; la tour écrit en heure locale (ou autre). Le décalage est estimé
en maximisant le R² demi-horaire de SW net (rss CLASSIC vs SW↓ - SW↑ obs), sinon par le cycle diurne de
rsds vs SW↓. Les séries journalières (et mensuelles) ne sont pas décalées.
"""
import numpy as np
import pandas as pd

from .prepare import is_daily


def _r2(o, s):
    df = pd.concat([o, s], axis=1, keys=["o", "s"], sort=True).dropna()
    if len(df) < 2:
        return np.nan
    ss_tot = ((df.o - df.o.mean()) ** 2).sum()
    return np.nan if ss_tot < 1e-12 else 1.0 - ((df.o - df.s) ** 2).sum() / ss_tot


def r2_vs_shift(sim_s, obs_s, grid=None):
    """R² demi-horaire (pas communs) pour chaque décalage (h) appliqué à CLASSIC."""
    grid = np.arange(-12, 12.5, 0.5) if grid is None else grid
    o = obs_s.dropna()
    res = {}
    for sh in grid:
        t = sim_s.copy()
        t.index = (t.index + pd.Timedelta(hours=float(sh))).floor("30min")
        t = t[~t.index.duplicated()]
        both = pd.concat([o, t], axis=1, keys=["o", "s"], join="inner", sort=True).dropna()
        res[float(sh)] = _r2(both["o"], both["s"]) if len(both) > 50 else np.nan
    return res


def _diurnal(s):
    key = s.index.hour * 2 + s.index.minute // 30
    return s.groupby(key).mean().reindex(range(48)).interpolate(limit_direction="both").values


def estimate_shift_hours(sim_sw, obs_sw):
    """Corrélation circulaire des cycles diurnes moyens (résolution 30 min)."""
    a, b = _diurnal(sim_sw.dropna()), _diurnal(obs_sw.dropna())
    scores = [np.corrcoef(np.roll(a, k), b)[0, 1] for k in range(-24, 24)]
    return (int(np.argmax(scores)) - 24) / 2.0


def _series(df, col):
    return df.set_index("Date")[col]


def apply_time_shift(cfg, obs, classic):
    """Décale (in place) toutes les sorties CLASSIC sous-journalières ; retourne le décalage (h)."""
    c = cfg.obs_cols
    mode = str(cfg.sim_shift_hours).lower()
    shift = 0.0
    if mode == "auto":
        have_obs = c["rsd"] in obs.columns and c["rsu"] in obs.columns
        if "rss" in classic and have_obs and not is_daily(classic["rss"]):
            obs_net = obs.set_index("Date")[c["rsd"]] - obs.set_index("Date")[c["rsu"]]
            scan = r2_vs_shift(_series(classic["rss"], "rss"), obs_net)
            shift = max(scan, key=lambda k: -np.inf if np.isnan(scan[k]) else scan[k])
            print(f"  décalage horaire CLASSIC estimé (R² de SW net) : {shift:+.1f} h (R² = {scan[shift]:.2f})")
        elif "rsds" in classic and c["rsd"] in obs.columns:
            shift = estimate_shift_hours(_series(classic["rsds"], "rsds"), obs.set_index("Date")[c["rsd"]])
            print(f"  décalage horaire CLASSIC estimé (cycle diurne) : {shift:+.1f} h")
        else:
            print("  décalage auto impossible (rss/rsds ou SW obs absent) : 0 h")
    else:
        shift = float(cfg.sim_shift_hours)
        print(f"  décalage horaire CLASSIC imposé : {shift:+.1f} h")

    for name, df in classic.items():
        if is_daily(df) or len(df) < 3 or df["Date"].diff().median() >= pd.Timedelta("1D"):
            continue
        d = df.copy()
        d["Date"] = (d["Date"] + pd.Timedelta(hours=shift)).dt.floor("30min")
        classic[name] = d.drop_duplicates("Date").reset_index(drop=True)
    return shift
