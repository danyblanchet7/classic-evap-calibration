"""Jours où LE observé tombe brutalement à zéro, a des trous ou des pics brutaux (étape 10).

1. Détection sur la série LE obs demi-horaire (grille complète de 30 min) :
   - ZÉRO  : >= zero_min_steps pas de jour consécutifs avec |LE| <= zero_eps, alors que CLASSIC
             attend un flux (hfls >= expected_min)
   - TROU  : >= gap_min_steps pas de jour consécutifs sans donnée (idem)
   - PIC   : écart à la médiane glissante > max(spike_abs, spike_k x sigma robuste local)
   Anomalies de la SIMULATION (LE CLASSIC) :
   - CLASSIC nuit    : LE simulé > sim_night_min la nuit (SW <= 10 W m-2)
   - CLASSIC pic     : pic brutal de LE simulé
   - CLASSIC découplé: pic de LE simulé décalé de > sim_peak_lag_h du pic de SW, ou r(LE, SW) < sim_min_r
2. Pour chaque jour signalé : comparaison avec les forçages d'entrée de CLASSIC (SW surtout, aussi
   Ta et précipitations), le SW reçu par le modèle (rsds), le bilan d'énergie et les sorties journalières
   (neige, fonte, ET sol / végétation, humidité du sol) : obs brute, obs source du forçage (*_ful), fichiers metVar_*_obs.nc /
   metVar_*_ERA5.nc, et ERA5-Land (colonnes *_ERA5 des CSV).
3. Sorties : un CSV par jour, un CSV par pas de temps signalé, une figure par jour (les plus sévères
   d'abord), une vue d'ensemble (jours signalés par année et par mois).
"""
import os
import shutil
import tempfile
import textwrap

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from netCDF4 import Dataset

from . import style

STEP = pd.Timedelta(minutes=30)
PRECIP_ERA5_TO_MM30 = 1.0          # même hypothèse que le script ERA5 (ERA5 déjà en mm / 30 min)

K_RAW = "Obs brute"
K_OBSCOL = "Obs source du forçage (*_ful)"
K_NCOBS = "Forçage modèle (metVar_*_obs.nc)"
K_NCERA = "Forçage ERA5 (metVar_*_ERA5.nc)"
K_ERA5L = "ERA5-Land (CSV)"
K_RSDS = "CLASSIC rsds (SW reçu par le modèle)"
K_TS = "CLASSIC Ts"

LINE_STYLE = {
    K_RAW:    dict(color=style.OBS_GREYS[0], lw=2.4),
    K_OBSCOL: dict(color=style.OBS_GREYS[1], lw=1.4, ls="--"),
    K_NCOBS:  dict(color=style.OBS_COLOR, lw=1.3),
    K_NCERA:  dict(color=style.ERA5_COLOR, lw=1.3, ls="--"),
    K_ERA5L:  dict(color=style.ERA5_COLOR, lw=1.0, ls=":"),
    K_RSDS:   dict(color=style.SIM_COLOR, lw=1.5),
    K_TS:     dict(color=style.SIM_COLOR, lw=1.3),
}

# forçage -> colonnes (cfg.obs_cols pour l'obs brute, CSV pour *_ful et ERA5-Land)
FORCING_SPECS = {
    "sw": dict(label="SW↓ (W m-2)", raw="rsd", obs=("Rsd_J_ful",), era5="Rsd_ERA5"),
    "lw": dict(label="LW↓ (W m-2)", raw="rld", obs=("Rld_J_ful",), era5="Rld_ERA5"),
    "ta": dict(label="Ta (°C)", raw=None, obs=("Ta_18m_J_ful", "Ta_14m_J_ful"), era5="Ta_2m_ERA5"),
    "pr": dict(label="Précip. (mm / 30 min)", raw=None, obs=("Precip_J_ful",), era5="Precip_ERA5"),
}


# ------------------------------------------------------------------ lecture des forçages
def _num(s):
    return pd.to_numeric(s, errors="coerce").astype(float)


def _read_csv_columns(cfg, cols):
    """Colonnes `cols` des CSV d'obs (EVAP 1 + EVAP 2 fusionnés comme dans le script ERA5 : first())."""
    frames = []
    for f in cfg.obs_files:
        path = os.path.join(cfg.obs_dir, f)
        header = pd.read_csv(path, nrows=0).columns
        use = [c for c in dict.fromkeys([*cfg.time_cols, *cols]) if c in header]
        d = pd.read_csv(path, usecols=use)
        for c in use:
            if c not in cfg.time_cols:
                d[c] = _num(d[c])
        parts = d[list(cfg.time_cols)].set_axis(["year", "month", "day", "hour", "minute"], axis=1)
        d.index = pd.DatetimeIndex(pd.to_datetime(parts), name="Date")
        frames.append(d.drop(columns=list(cfg.time_cols)))
    return pd.concat(frames).groupby(level=0).first().sort_index()


def _nc_dates(t):
    """Temps des forçages CLASSIC : AAAAMMJJ.fraction_de_jour (comme dans le script ERA5)."""
    t = np.asarray(t, dtype=np.float64)
    day = np.floor(t).astype(int)
    dates = pd.to_datetime(day.astype(str), format="%Y%m%d")
    return (dates + pd.to_timedelta(np.round((t - day) * 86400), unit="s")).round("min")


def read_forcing_nc(path, code):
    """Lit un forçage metVar_*.nc. Le fichier est d'abord copié dans un dossier temporaire local :
    l'ouverture directe sur \\\\wsl.localhost peut échouer (verrou HDF5, simulation en cours)."""
    with tempfile.TemporaryDirectory() as tmp:
        local = os.path.join(tmp, os.path.basename(path))
        shutil.copy2(path, local)
        with Dataset(local, "r") as ds:
            dates = _nc_dates(ds.variables["time"][:])
            vals = np.ma.filled(np.ma.asarray(ds.variables[code][:, 0, 0], dtype=float), np.nan)
    s = pd.Series(vals, index=dates).sort_index()
    return s[~s.index.duplicated()]


def _units(code, s, from_nc=False, era5=False):
    """Mise aux unités d'affichage : Ta en °C, précipitations en mm / 30 min."""
    s = s.astype(float)
    if code == "ta" and s.median() > 100:
        s = s - 273.15
    elif code == "pr":
        s = s * 1800 if from_nc else (s * PRECIP_ERA5_TO_MM30 if era5 else s)
    return s


def load_forcing(ctx, codes):
    """{code: {étiquette: Series indexée par Date}} (séries absentes simplement omises)."""
    cfg = ctx.cfg
    want = [c for k in codes for c in (*FORCING_SPECS[k]["obs"], FORCING_SPECS[k]["era5"])]
    try:
        csv = _read_csv_columns(cfg, want)
    except Exception as e:                                   # noqa: BLE001
        print(f"  lecture des colonnes ERA5/forçage des CSV impossible : {e}")
        csv = pd.DataFrame()
    obs = ctx.obs.set_index("Date")
    out = {}
    for code in codes:
        spec, d = FORCING_SPECS[code], {}
        raw_col = cfg.obs_cols.get(spec["raw"]) if spec["raw"] else None
        if raw_col in obs.columns:
            d[K_RAW] = obs[raw_col].astype(float)
        cols = [c for c in spec["obs"] if c in csv.columns]
        if cols:
            s = csv[cols[0]]
            for c in cols[1:]:
                s = s.combine_first(csv[c])
            d[K_OBSCOL] = _units(code, s)
        if spec["era5"] in csv.columns:
            d[K_ERA5L] = _units(code, csv[spec["era5"]], era5=True)
        if cfg.forcing_dir:
            for key, names in ((K_NCOBS, [f"metVar_{code}_obs.nc"]),
                               (K_NCERA, [f"metVar_{code}_ERA5.nc", f"metVar_{code}.nc"])):
                for n in names:
                    path = os.path.join(cfg.forcing_dir, n)
                    if not os.path.exists(path):
                        print(f"  introuvable : {path}")
                        continue
                    try:
                        d[key] = _units(code, read_forcing_nc(path, code), from_nc=True)
                        break
                    except Exception as e:                   # noqa: BLE001
                        print(f"  {n} illisible : {e}")
        else:
            print("  cfg.forcing_dir non défini : fichiers metVar_*.nc ignorés (ERA5-Land CSV seulement)")
        print(f"  forçage {code} : {', '.join(d) or 'aucune série'}")
        out[code] = d
    return out


# ---------------------------------------------------------------------------- détection
def _keep_runs(mask, min_len, sim, expected_min):
    """Garde les séquences True d'au moins min_len pas, où CLASSIC attend un flux (moyenne >= expected_min)."""
    grp = mask.ne(mask.shift(fill_value=False)).cumsum()
    keep = mask & (mask.groupby(grp).transform("size") >= min_len)
    if expected_min and expected_min > 0:
        m = sim.where(mask).groupby(grp).transform("mean")
        keep &= (m >= expected_min) | m.isna()
    return keep


def detect(ctx, forc):
    """DataFrame sur la grille complète de 30 min : LE_obs, LE_classic, SW_obs, SW_ref + indicateurs."""
    cfg, p, c = ctx.cfg, ctx.cfg.le_anomaly, ctx.cfg.obs_cols
    if "hfls" not in ctx.classic:
        raise KeyError("sortie CLASSIC hfls absente")
    obs = ctx.obs.set_index("Date")
    grid = pd.date_range(obs.index.min().normalize(),
                         obs.index.max().normalize() + pd.Timedelta(days=1) - STEP, freq="30min")
    le = obs[c["le"]].astype(float).reindex(grid)
    sw = (obs[c["rsd"]].astype(float).reindex(grid) if c["rsd"] in obs.columns
          else pd.Series(np.nan, index=grid))
    sw_ref = sw.copy()                                       # SW de référence pour définir « le jour »
    for key in (K_NCOBS, K_OBSCOL, K_ERA5L):
        if key in forc.get("sw", {}):
            sw_ref = sw_ref.fillna(forc["sw"][key].reindex(grid))
    sim = ctx.classic["hfls"].drop_duplicates("Date").set_index("Date")["hfls"].reindex(grid)

    day = sw_ref > p["sw_day_min"]
    zero = _keep_runs(day & le.notna() & (le.abs() <= p["zero_eps"]), p["zero_min_steps"], sim, p["expected_min"])
    gap = _keep_runs(day & le.isna(), p["gap_min_steps"], sim, p["expected_min"])

    w = int(p["spike_window"])
    mp = max(3, w // 2)
    resid = le - le.rolling(w, center=True, min_periods=mp).median()
    sigma = (1.4826 * resid.abs().rolling(48, center=True, min_periods=12).median()).fillna(0)
    spike = (resid.abs() > np.maximum(p["spike_abs"], p["spike_k"] * sigma)) & ~zero

    # anomalies de la simulation
    resid_s = sim - sim.rolling(w, center=True, min_periods=mp).median()
    sim_pic = resid_s.abs() > p["sim_spike_abs"]
    sim_nuit = (sim > p["sim_night_min"]) & (sw_ref <= 10)

    f = pd.DataFrame({"LE_obs": le, "LE_classic": sim, "SW_obs": sw, "SW_ref": sw_ref, "zero": zero,
                      "gap": gap, "spike": spike, "sim_pic": sim_pic, "sim_nuit": sim_nuit})
    f["flag"] = f[["zero", "gap", "spike", "sim_pic", "sim_nuit"]].any(axis=1)
    return f


def _hour(t):
    return t.hour + t.minute / 60


def _sim_day_metrics(f, p):
    """Par jour : heure du pic de LE CLASSIC vs pic de SW, corrélation LE_classic/SW, drapeau « découplé »."""
    out = {}
    dayf = f[f["SW_ref"] > p["sw_day_min"]]
    for day, g in dayf.groupby(dayf.index.normalize()):
        if len(g) < 8 or not g["LE_classic"].max() >= p["expected_min"]:
            continue
        t_le, t_sw = g["LE_classic"].idxmax(), g["SW_ref"].idxmax()
        lag = (t_le - t_sw) / pd.Timedelta(hours=1)
        r = g["LE_classic"].corr(g["SW_ref"])
        out[day] = {"LE_classic_pic_h": _hour(t_le), "SW_pic_h": _hour(t_sw), "decalage_pic_h": lag,
                    "r_LEclassic_SW": r,
                    "decouple": bool(abs(lag) > p["sim_peak_lag_h"] or (pd.notna(r) and r < p["sim_min_r"]))}
    return out


# sorties CLASSIC journalières utiles pour comprendre une anomalie de la simulation
_DAILY = {"snd": ("neige_cm", 100), "snw": ("SWE_mm", 1), "snc": ("couv_neige", 1),
          "snm": ("fonte_mm_j", 86400), "pr": ("pluie_CLASSIC_mm_j", 86400), "et_mmd": ("ET_mm_j", 1),
          "et_soi_mmd": ("ET_sol_mm_j", 1), "et_veg_mmd": ("ET_veg_mm_j", 1), "mrsol": ("VWC_couche0", 1)}


def _daily_series(classic):
    out = {}
    for k in _DAILY:
        if k in classic:
            s = classic[k].set_index("Date")[k]
            out[k] = s.groupby(s.index.normalize()).mean()
    return out


def _daily_context(daily, day):
    return {lab: float(daily[k].get(day, np.nan)) * fac for k, (lab, fac) in _DAILY.items() if k in daily}


# ---------------------------------------------------------------------------- diagnostic
def _big(x, thr):
    return pd.notna(x) and abs(x) > thr


def _diagnose(forc, cl, ix, g, whole, m, p):
    """Compare, aux pas `ix`, LE/SW obs, forçages, SW reçu par CLASSIC et ERA5-Land ; propose une cause."""
    d = {}
    nan = float("nan")

    def at(code, key):
        s = forc.get(code, {}).get(key)
        return s.reindex(ix) if s is not None else None

    nc, ncera, era = at("sw", K_NCOBS), at("sw", K_NCERA), at("sw", K_ERA5L)
    rs = at("sw", K_RSDS)
    d["SW_obs_moy"] = g["SW_obs"].mean()
    d["SW_forcage_modele_moy"] = nc.mean() if nc is not None else nan
    d["SW_ERA5L_moy"] = era.mean() if era is not None else nan
    d["SW_obs_moins_ERA5L"] = (g["SW_ref"] - era).mean() if era is not None else nan
    d["SW_forcage_moins_obs"] = (nc - g["SW_ref"]).mean() if nc is not None else nan
    d["SW_rsds_CLASSIC_moins_obs"] = (rs - g["SW_ref"]).mean() if rs is not None else nan
    frac = nan
    if nc is not None and ncera is not None:
        both = nc.notna() & ncera.notna()
        frac = float(np.isclose(nc[both], ncera[both]).mean()) if both.any() else nan
    d["SW_forcage_egal_ERA5_frac"] = frac

    pr = forc.get("pr", {})
    ps = pr.get(K_OBSCOL, pr.get(K_NCOBS))
    d["Precip_obs_pm2h_mm"] = (float(ps.loc[ix.min() - 4 * STEP: ix.max() + 4 * STEP].sum())
                               if ps is not None else nan)
    ta, ta_e = at("ta", K_OBSCOL), at("ta", K_ERA5L)
    d["Ta_obs_moins_ERA5L"] = (ta - ta_e).mean() if ta is not None and ta_e is not None else nan
    d["CLASSIC_aussi_bas_frac"] = float((g["LE_classic"] <= p["zero_eps"]).mean())

    forcing_hints, hints = [], []
    if g["SW_obs"].isna().mean() > 0.5:
        forcing_hints.append("SW obs absent aussi : panne tour / logger probable"
                             if whole["LE_obs"].isna().mean() > 0.5 else "SW obs absent : forçage SW à vérifier")
    if pd.notna(d["Precip_obs_pm2h_mm"]) and d["Precip_obs_pm2h_mm"] > 0.2:
        forcing_hints.append("précipitation ±2 h : capteur LE mouillé / pluie probable")
    if _big(d["SW_obs_moins_ERA5L"], 150):
        forcing_hints.append("SW obs ≠ ERA5-Land (> 150 W m-2)")
    if _big(d["SW_forcage_moins_obs"], 50):
        forcing_hints.append("forçage SW ≠ SW obs (QC ou remplacement par ERA5)")
    if _big(d["SW_rsds_CLASSIC_moins_obs"], 50):
        forcing_hints.append("SW reçu par CLASSIC (rsds) ≠ SW obs : fichier de forçage ou alignement temporel à vérifier")
    if d["CLASSIC_aussi_bas_frac"] > 0.5:
        forcing_hints.append("CLASSIC aussi ≈ 0 : forçage suspect")
    hints += forcing_hints

    sim_bits = []
    if whole["sim_nuit"].any():
        sim_bits.append(f"LE CLASSIC nocturne ({int(whole['sim_nuit'].sum())} pas)")
    if whole["sim_pic"].any():
        sim_bits.append(f"pic brutal de LE CLASSIC ({int(whole['sim_pic'].sum())} pas)")
    if m.get("decouple"):
        sim_bits.append(f"pic de LE CLASSIC décalé de {m['decalage_pic_h']:+.1f} h du pic de SW "
                        f"(r={m['r_LEclassic_SW']:.2f})")
    if sim_bits:
        hints.append("simulation : " + ", ".join(sim_bits))
        if not forcing_hints:
            hints.append("forçages cohérents → cause interne à CLASSIC probable "
                         "(eau stockée / neige / gel : voir colonnes journalières)")
    elif not forcing_hints:
        hints.append("forçages cohérents : anomalie propre à la mesure de LE (capteur / QC flux)")
    d["cause_probable"] = " ; ".join(hints)
    return d


def _day_table(f, forc, cl, daily, p, extra_days=()):
    sm = _sim_day_metrics(f, p)
    days = sorted(set(f.index[f["flag"]].normalize()) | {d for d, m in sm.items() if m["decouple"]}
                  | {pd.Timestamp(d) for d in extra_days})
    rows = []
    for day in days:
        whole = f.loc[day: day + pd.Timedelta(days=1) - STEP]
        m = sm.get(day, {})
        flagged = whole[whole["flag"]]
        if whole.empty:
            continue
        g = flagged if len(flagged) else whole[whole["SW_ref"] > p["sw_day_min"]]
        if g.empty:
            g = whole
        names = (("zéro", "zero"), ("trou", "gap"), ("pic", "spike"),
                 ("CLASSIC nuit", "sim_nuit"), ("CLASSIC pic", "sim_pic"))
        types = [n for n, k in names if whole[k].any()] + (["CLASSIC découplé de SW"] if m.get("decouple") else [])
        row = {"Date": day.date(), "types": "+".join(types) or "aucun critère déclenché",
               "n_zero": int(whole["zero"].sum()), "n_gap": int(whole["gap"].sum()),
               "n_spike": int(whole["spike"].sum()), "n_sim_nuit": int(whole["sim_nuit"].sum()),
               "n_sim_pic": int(whole["sim_pic"].sum()),
               "premier_pas": flagged.index.min().strftime("%H:%M") if len(flagged) else "",
               "dernier_pas": flagged.index.max().strftime("%H:%M") if len(flagged) else "",
               "LE_obs_max": whole["LE_obs"].max(), "LE_classic_max": whole["LE_classic"].max(),
               "LE_obs_manquant_%": 100 * whole["LE_obs"].isna().mean(),
               "panne_totale": bool(whole["LE_obs"].isna().all() and whole["SW_obs"].isna().all()),
               **{k: v for k, v in m.items()}}
        row.update(_diagnose(forc, cl, g.index, g, whole, m, p))
        row.update(_daily_context(daily, day))
        row["priorite"] = (2 * (row["n_zero"] + row["n_spike"] + row["n_sim_nuit"] + row["n_sim_pic"])
                           + row["n_gap"] + (5 if m.get("decouple") else 0))
        rows.append(row)
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------- figures
def plot_day(day, f, forc, row, codes, cl, obs_e, out_dir, t_end=None, name=None):
    t0 = pd.Timestamp(day)
    t1 = (pd.Timestamp(t_end) if t_end else t0) + pd.Timedelta(days=1) - STEP
    w = f.loc[t0:t1]
    n = 2 + len(codes)
    fig, axes = plt.subplots(n, 1, figsize=(16 if t_end else 11, 2.9 * n), sharex=True, squeeze=False)
    axes = axes.ravel()
    ax = axes[0]
    ax.plot(w.index, w["LE_obs"], color=style.OBS_COLOR, lw=1.5, marker="o", ms=3, label=style.OBS_LABEL)
    ax.plot(w.index, w["LE_classic"], color=style.SIM_COLOR, lw=1.5, marker="o", ms=3, label=style.SIM_LABEL)
    sp = w[w["spike"]]
    if len(sp):
        ax.scatter(sp.index, sp["LE_obs"], s=70, facecolors="none", edgecolors=style.FLAG_COLOR,
                   zorder=5, label="pic brutal (obs)")
    sps = w[w["sim_pic"] | w["sim_nuit"]]
    if len(sps):
        ax.scatter(sps.index, sps["LE_classic"], s=70, facecolors="none", edgecolors=style.FLAG_COLOR,
                   marker="s", zorder=5, label="anomalie CLASSIC")
    ax.set_ylabel("LE (W m-2)")
    ax.legend(loc="upper left", fontsize=8, ncol=3)
    ax.set_title(textwrap.fill(f"{row['types']} | {row['cause_probable']}", 115), fontsize=9, loc="left")
    for ax, code in zip(axes[1:-1], codes):
        for key, s in forc.get(code, {}).items():
            ws = s.loc[t0:t1]
            if ws.notna().any():
                ax.plot(ws.index, ws.values, label=key, **LINE_STYLE[key])
        ax.set_ylabel(FORCING_SPECS[code]["label"])
        ax.legend(loc="upper left", fontsize=7, ncol=2)
    ax = axes[-1]                                     # bilan d'énergie obs vs CLASSIC
    ob, sm = dict(color=style.OBS_COLOR), dict(color=style.SIM_COLOR)
    for lab, s, kw in (("Rn obs", obs_e.get("rn"), {**ob, "lw": 1.5}), ("H obs", obs_e.get("h"), {**ob, "lw": 1.2, "ls": "--"}),
                       ("Rn CLASSIC", cl.get("rn"), {**sm, "lw": 1.5}), ("H CLASSIC", cl.get("hfss"), {**sm, "lw": 1.2, "ls": "--"}),
                       ("G CLASSIC", cl.get("gflx"), {**sm, "lw": 1.2, "ls": ":"})):
        if s is not None and s.loc[t0:t1].notna().any():
            ax.plot(s.loc[t0:t1].index, s.loc[t0:t1].values, label=lab, **kw)
    ax.set_ylabel("Énergie (W m-2)")
    ax.legend(loc="upper left", fontsize=7, ncol=3)
    for ax in axes:                                   # pas signalés en rouge pâle
        ax.fill_between(w.index, 0, 1, where=w["flag"].values, transform=ax.get_xaxis_transform(),
                        color=style.FLAG_COLOR, alpha=0.15, step="mid", lw=0)
    style.concise_dates(axes[-1])
    cap = " | ".join(f"{lab} {row[lab]:.2f}" for lab, _ in _DAILY.values() if lab in row and pd.notna(row[lab]))
    if cap:
        fig.text(0.01, 0.004, "CLASSIC journalier : " + cap, fontsize=8, va="bottom")
    fig.suptitle(f"LE du {day} au {t_end} (zone rouge = pas signalés)" if t_end
                 else f"LE anormal le {day} (zone rouge = pas signalés)", fontsize=12)
    fig.tight_layout(rect=[0, 0.025, 1, 0.97])
    return style.save(fig, os.path.join(out_dir, "jours", name or f"LE_anomalie_{day}.png"))


def plot_overview(days, out_dir):
    d = days.copy()
    d["Date"] = pd.to_datetime(d["Date"])
    sim_any = (d["n_sim_nuit"] > 0) | (d["n_sim_pic"] > 0) | d["decouple"].fillna(False).astype(bool)
    fig, axes = plt.subplots(1, 2, figsize=(13, 4))
    colors = {"obs zéro": style.FLAG_COLOR, "obs trou": "#8e8e8e", "obs pic": "#8e44ad", "CLASSIC": style.SIM_COLOR}
    for ax, key, lab in ((axes[0], d["Date"].dt.year, "Année"), (axes[1], d["Date"].dt.month, "Mois")):
        t = pd.DataFrame({"obs zéro": d["n_zero"] > 0, "obs trou": d["n_gap"] > 0,
                          "obs pic": d["n_spike"] > 0, "CLASSIC": sim_any}).groupby(key).sum()
        t.plot(kind="bar", stacked=True, ax=ax, color=[colors[c] for c in t.columns], width=0.8)
        ax.set_xlabel(lab)
        ax.set_ylabel("jours signalés")
    fig.suptitle("Jours anormaux : LE obs (zéro / trou / pic) et LE CLASSIC")
    fig.tight_layout()
    return style.save(fig, os.path.join(out_dir, "overview_jours_anormaux.png"))


# ---------------------------------------------------------------------------- point d'entrée
def _prepare(ctx):
    """Forçages, sorties CLASSIC demi-horaires, obs d'énergie, sorties journalières, indicateurs."""
    cfg, c = ctx.cfg, ctx.cfg.obs_cols
    codes = [k for k in cfg.forcing_vars if k in FORCING_SPECS]
    forc = load_forcing(ctx, codes)
    cl = {k: ctx.classic[k].drop_duplicates("Date").set_index("Date")[k].sort_index()
          for k in ("rsds", "rn", "hfss", "gflx", "ts") if k in ctx.classic}
    if "rsds" in cl and "sw" in forc:
        forc["sw"][K_RSDS] = cl["rsds"]
    if "ts" in cl and "ta" in forc:
        forc["ta"][K_TS] = cl["ts"]
    od = ctx.obs.set_index("Date")
    obs_e = {"rn": od["Rn_obs"] if "Rn_obs" in od.columns else None,
             "h": od[c["h"]] if c.get("h") in od.columns else None}
    return forc, cl, obs_e, _daily_series(ctx.classic), codes, detect(ctx, forc)


def analyze_period(ctx, period, out_dir):
    """Analyse d'une période (Period) : TOUS les jours sont analysés, qu'un critère se déclenche ou non.

    Écrit une figure par jour, une figure continue sur la période et un CSV (une ligne par jour).
    """
    p = ctx.cfg.le_anomaly
    forc, cl, obs_e, daily, codes, f = _prepare(ctx)
    days_range = pd.date_range(period.start, period.end, freq="D")
    days = _day_table(f, forc, cl, daily, p, extra_days=days_range)
    days = days[pd.to_datetime(days["Date"]).isin(days_range)].reset_index(drop=True)
    if days.empty:
        print(f"  aucune donnée obs entre {period.start} et {period.end}")
        return None
    if f.loc[period.t0:period.t1 - STEP, "LE_classic"].notna().sum() == 0:
        print("  ATTENTION : aucune sortie CLASSIC (hfls) sur cette période : vérifier la couverture de la simulation")
    days["figure"] = ""
    for i, r in days.iterrows():
        try:
            days.loc[i, "figure"] = os.path.basename(plot_day(r["Date"], f, forc, r, codes, cl, obs_e, out_dir))
        except Exception as e:                               # noqa: BLE001
            print(f"  figure {r['Date']} ignorée : {type(e).__name__}: {e}")
    hints = list(dict.fromkeys(h for t in days["cause_probable"] for h in t.split(" ; ")))
    types = list(dict.fromkeys(t for x in days["types"] for t in x.split("+") if t != "aucun critère déclenché"))
    row = {"types": "+".join(types) or "aucun critère déclenché", "cause_probable": " ; ".join(hints)}
    label = f"{period.start}_{period.end}"
    try:
        plot_day(period.start, f, forc, row, codes, cl, obs_e, out_dir, t_end=period.end, name=f"periode_{label}.png")
    except Exception as e:                                   # noqa: BLE001
        print(f"  figure de période ignorée : {type(e).__name__}: {e}")
    days.drop(columns="priorite").to_csv(os.path.join(out_dir, f"periode_{label}.csv"), index=False,
                                         encoding="utf-8-sig")
    print(f"   tableau : {os.path.join(out_dir, f'periode_{label}.csv')}")
    return days.drop(columns="priorite")


def analyze_le_anomalies(ctx, out_dir):
    """Retourne le tableau (un jour par ligne), trié par date. CSV + figures écrits dans out_dir."""
    p = ctx.cfg.le_anomaly
    forc, cl, obs_e, daily, codes, f = _prepare(ctx)
    days = _day_table(f, forc, cl, daily, p)
    if days.empty:
        print("  aucun jour anormal détecté avec ces seuils (cfg.le_anomaly)")
        return None

    fl = f[f["flag"]].copy()
    fl["type"] = np.select([fl["zero"], fl["gap"], fl["spike"], fl["sim_nuit"], fl["sim_pic"]],
                           ["zéro", "trou", "pic", "CLASSIC nuit", "CLASSIC pic"], default="")
    for key, s in forc.get("sw", {}).items():
        fl[f"SW[{key}]"] = s.reindex(fl.index)
    fl.drop(columns=["zero", "gap", "spike", "sim_pic", "sim_nuit", "flag"]).to_csv(
        os.path.join(out_dir, "le_anomalies_pas_de_temps.csv"), encoding="utf-8-sig")

    cand = days[~days["panne_totale"]].sort_values("priorite", ascending=False).head(int(p["max_figures"]))
    days["figure"] = ""
    for i in cand.index:
        r = days.loc[i]
        try:
            days.loc[i, "figure"] = os.path.basename(plot_day(r["Date"], f, forc, r, codes, cl, obs_e, out_dir))
        except Exception as e:                               # noqa: BLE001
            print(f"  figure {r['Date']} ignorée : {type(e).__name__}: {e}")
    days = days.drop(columns="priorite").sort_values("Date")
    days.to_csv(os.path.join(out_dir, "le_anomalies_jours.csv"), index=False, encoding="utf-8-sig")
    print(f"   tableau : {os.path.join(out_dir, 'le_anomalies_jours.csv')}")
    plot_overview(days, out_dir)
    sim_any = (days.n_sim_nuit > 0) | (days.n_sim_pic > 0) | days["decouple"].fillna(False).astype(bool)
    print(f"  {len(days)} jours signalés (obs : zéro {int((days.n_zero > 0).sum())}, "
          f"trou {int((days.n_gap > 0).sum())}, pic {int((days.n_spike > 0).sum())} ; "
          f"CLASSIC : {int(sim_any.sum())}) ; {len(cand)} figures")
    return days
