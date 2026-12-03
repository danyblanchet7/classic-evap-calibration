# -*- coding: utf-8 -*-
# ============================================================
# TRANSPIRATION : CLASSIC vs OBSERVATIONS (tour Juvénile, _J)
#                 vs FORMULES (Penman-Monteith/Jarvis, Priestley-Taylor,
#                 schéma de type HYDROTEL/BV3C)
#
#   Partie A : comparaison globale (saisonnier + nuage 1:1 + stats)
#   Partie B : réponse de T à la VPD et à l'humidité du sol (ERA5-Land)
#   Partie C : partitionnement de l'évaporation (CLASSIC vs "réalité")
#              et régimes dominants (transpiration / sol / canopée)
#
# ATTENTION - points à valider (voir les ## A VALIDER ## plus bas) :
#   1) La tour NE MESURE PAS la transpiration. T_obs est ESTIMÉE par la
#      méthode uWUE (Zhou et al., 2016) : T/ET = uWUE_apparente / uWUE_potentielle
#      avec GPP (GPP_DT_J_gf2) et LE de la tour.
#   2) Le schéma "HYDROTEL-like" est une version simplifiée (ETP x partition
#      par LAI x facteur d'humidité du sol). Remplace-le par les équations
#      exactes de ta version de BV3C si tu les as.
#   3) Paramètres (LAI, gs_max, hauteur du couvert, theta_cc / theta_pf) à calibrer.
# ============================================================

import os
import glob
import numpy as np
import pandas as pd
import xarray as xr
import netCDF4 as nc
import matplotlib.pyplot as plt

# ============================================================
# 1. CHEMINS ET PARAMETRES
# ============================================================
OBS_PATH_FM = r"C:/Users/danyblanchet7/Desktop/data analysis/data/"
POINT_DIR = (
    r"C:/Users/danyblanchet7/Desktop/Data analysis/"
    r"Extraction_FM_J/Juvenil-2020s-EVAP"
)
SOIL_DIR = os.path.join(POINT_DIR, "volumetric_soil_water")
CLASSIC_PATH = (
    r"\\wsl.localhost\Ubuntu\home\danyblanchet7"
    r"\CLASSIC\outputFiles\Juvenile_Transient"
)
OUTPUT_DIR = os.path.join(OBS_PATH_FM, "Analyse_Transpiration")
os.makedirs(OUTPUT_DIR, exist_ok=True)

YEARS = list(range(2016, 2025))
MONTHS = [5, 6, 7, 8, 9]
SW_THRESHOLD = 10        # W/m2, demi-heures de jour
MIN_DAY_POINTS = 10      # demi-heures de jour minimum par jour
VPD_BIN_WIDTH = 0.25     # kPa
MIN_BIN_N = 5
DROUGHT_PCT = 10
N_SOIL_BINS = 8          # classes (quantiles) d'humidité du sol

LV = 2.45e6              # J/kg, kg m-2 s-1 -> W m-2 (comme dans tes scripts)

# ---- Colonnes de la tour (site Juvénile) ----
COL_LE, COL_RSD = "LE_J", "Rsd_J_ful"
COL_RN, COL_G = "Rn_J_ful", "G_J_ful"
COL_TA, COL_VPD = "Ta_14m_J_ful", "VPD_14m_J_ful"
COL_PA, COL_WS = "Pa_14m_J_ful", "WS_14m_J_ful"
COL_PREC = "Precip_J_ful"
COL_GPP = "GPP_DT_J_gf2"


# ---- Paramètres des formules ## A VALIDER / CALIBRER ## ----
ZM = 14.0                # hauteur de mesure du vent (m)
CANOPY_H = 8.0           # hauteur du couvert (m)  ## A VALIDER ##
LAI_CONST = 3.0          # utilisé seulement si CLASSIC n'a pas de fichier LAI
GS_MAX_LEAF = 0.004      # m/s, conductance stomatique max par unité de LAI
K_R = 100.0              # W/m2, facteur rayonnement (Stewart 1988)
D0 = 1.0                 # kPa, facteur VPD  f = 1/(1+VPD/D0) (Lohammar)
REW_CRIT = 0.4           # seuil de stress hydrique (PM-Jarvis)
PT_ALPHA = 1.26          # Priestley-Taylor
K_LAI = 0.5              # extinction du rayonnement pour la partition par LAI
RS_REF = 70.0            # s/m, résistance de surface pour l'ETP de référence
THETA_PF_PCT, THETA_CC_PCT = 5, 95   # theta_pf / theta_cc estimés sur ERA5
GC_SOIL = 0.002          # m/s, conductance du sol/sous-bois ajoutée à gc (ET totale PM)  ## A CALIBRER ##
UWUE_PCT = 95            # percentile de la uWUE potentielle (sensibilité testée plus bas)

# ---- Régimes / canopée mouillée ----
WET_P_TODAY = 0.2        # mm : pluie du jour -> canopée mouillée
WET_P_YESTERDAY = 1.0    # mm : pluie de la veille -> canopée encore humide
T_DOMINANT = 0.5         # T/ET >= 0.5 -> évaporation dominée par la transpiration

# ---- Variables ERA5-Land ----
TAIR_VAR, TDEW_VAR, SOIL_VAR = "var167", "var168", "var40"


# ============================================================
# 2. OUTILS
# ============================================================
def es_kpa(t_c):
    return 0.6108 * np.exp(17.27 * t_c / (t_c + 237.3))


def load_era5_series(folder, varname):
    files = sorted(glob.glob(os.path.join(folder, "**", "*.nc"), recursive=True))
    if not files:
        raise FileNotFoundError(f"Aucun NetCDF dans {folder}")
    out = []
    for f in files:
        with xr.open_dataset(f) as ds:
            if "valid_time" in ds.dims and "time" not in ds.dims:
                ds = ds.rename({"valid_time": "time"})
            da = ds[varname].squeeze(drop=True)
            if da.ndim != 1:
                raise ValueError(f"{varname} a encore les dims {da.dims} ({f}).")
            s = da.to_series()
        s.index = pd.to_datetime(s.index)
        out.append(s)
    full = pd.concat(out).sort_index()
    return full[~full.index.duplicated(keep="first")]


def get_dates(ds):
    tv = ds.variables["time"]
    d = nc.num2date(tv[:], units=tv.units,
                    calendar=getattr(tv, "calendar", "standard"),
                    only_use_cftime_datetimes=False)
    return pd.to_datetime(d)


def load_classic_var(variable, filename):
    """Retourne un DataFrame (Date, variable) ou None si fichier/variable absent."""
    path = os.path.join(CLASSIC_PATH, filename)
    if not os.path.exists(path):
        return None
    with nc.Dataset(path) as ds:
        if variable not in ds.variables:
            return None
        v = ds.variables[variable]
        vals = np.ma.filled(np.ma.asarray(v[:], dtype=float), np.nan)
        if vals.ndim == 4:
            vals = vals[:, 0, 0, 0]
        elif vals.ndim == 3:
            vals = vals[:, 0, 0]
        elif vals.ndim != 1:
            raise ValueError(f"Dimensions inattendues {variable}: {v.shape}")
        dates = get_dates(ds)
    return pd.DataFrame({"Date": dates, variable: vals}).sort_values("Date")


def in_period(df, col="Date"):
    return df[df[col].dt.year.isin(YEARS) & df[col].dt.month.isin(MONTHS)]


def to_kpa_pressure(s):
    m = s.dropna().median()
    if m > 2000:
        return s / 1000.0       # Pa
    if m > 500:
        return s / 10.0         # hPa
    return s                    # kPa


def to_kpa_vpd(s):
    p95 = s.dropna().quantile(0.95)
    if p95 > 100:
        return s / 1000.0       # Pa
    if p95 > 10:
        return s / 10.0         # hPa
    return s


def stats(sim, ref):
    d = pd.DataFrame({"s": sim, "r": ref}).dropna()
    if len(d) < 3:
        return dict(n=len(d), r=np.nan, biais=np.nan, rmse=np.nan)
    return dict(n=len(d), r=d.s.corr(d.r), biais=(d.s - d.r).mean(),
                rmse=np.sqrt(((d.s - d.r) ** 2).mean()))


def binned(x, y, bins, min_n=MIN_BIN_N):
    d = pd.DataFrame({"x": x, "y": y}).dropna()
    d["b"] = pd.cut(d["x"], bins=bins, include_lowest=True)
    b = (d.groupby("b", observed=True)
           .agg(x=("x", "mean"), y=("y", "mean"), sd=("y", "std"), n=("y", "count"))
           .reset_index())
    b["ic"] = 1.96 * b["sd"] / np.sqrt(b["n"])
    return b[b["n"] >= min_n].dropna(subset=["ic"])


# ============================================================
# 3. ERA5-LAND : VPD ET HUMIDITE DU SOL (journaliers)
# ============================================================
print("ERA5-Land : VPD et humidité du sol...")
Tair = load_era5_series(os.path.join(POINT_DIR, "air_temp"), TAIR_VAR)
Tdew = load_era5_series(os.path.join(POINT_DIR, "dew_temp"), TDEW_VAR)
era = pd.concat([Tair.rename("Tair"), Tdew.rename("Tdew")], axis=1).dropna()
era["VPD"] = (es_kpa(era["Tair"] - 273.15) - es_kpa(era["Tdew"] - 273.15)).clip(lower=0)
vpd_df = era["VPD"].resample("1D").mean().rename("VPD_ERA5").rename_axis("day").reset_index()

soil_s = load_era5_series(SOIL_DIR, SOIL_VAR)
soil_df = soil_s.resample("1D").mean().rename("soil_ERA5").rename_axis("day").reset_index()
for d_ in (vpd_df, soil_df):
    d_["day"] = pd.to_datetime(d_["day"]).dt.normalize()

# theta_pf / theta_cc (approximation à partir de la distribution ERA5)  ## A VALIDER ##
_s = in_period(soil_df.rename(columns={"day": "Date"}))["soil_ERA5"]
THETA_PF = _s.quantile(THETA_PF_PCT / 100)
THETA_CC = _s.quantile(THETA_CC_PCT / 100)
print(f"theta_pf = {THETA_PF:.3f} | theta_cc = {THETA_CC:.3f} (m3/m3, ERA5 couche 2)")

# ============================================================
# 4. CLASSIC : LE, rayonnement, composantes, LAI
# ============================================================
print("CLASSIC...")
le_hh = load_classic_var("hfls", "hfls_halfhourly.nc")
rsd_hh = load_classic_var("rsds", "rsds_halfhourly.nc")
hh = in_period(le_hh.merge(rsd_hh, on="Date")).copy()
hh["day"] = hh["Date"].dt.normalize()

le24 = hh.groupby("day")["hfls"].mean()
dayt = hh[hh["rsds"] > SW_THRESHOLD]
le_day = dayt.groupby("day")["hfls"].mean()
n_day = dayt.groupby("day")["hfls"].count()
# rapport LE(jour)/LE(24 h) : sert à ramener les flux journaliers CLASSIC
# (moyenne 24 h) sur la même base "moyenne de jour" que la tour
ratio_day24 = (le_day / le24).where(le24 > 1).clip(1, 5)


def classic_component(var):
    """Flux CLASSIC en W/m2, moyenne sur les demi-heures de jour."""
    f_hh = load_classic_var(var, f"{var}_halfhourly.nc")
    if f_hh is not None:
        m = in_period(f_hh.merge(rsd_hh, on="Date"))
        m = m[m["rsds"] > SW_THRESHOLD].copy()
        m["day"] = m["Date"].dt.normalize()
        return (m.groupby("day")[var].mean() * LV).rename(var)
    f_d = load_classic_var(var, f"{var}_daily.nc")
    if f_d is None:
        raise FileNotFoundError(f"Ni {var}_halfhourly.nc ni {var}_daily.nc dans CLASSIC_PATH")
    s = f_d.assign(day=f_d["Date"].dt.normalize()).groupby("day")[var].mean() * LV
    return (s * ratio_day24.reindex(s.index)).rename(var)   # approx. jour = 24h x ratio


comp = pd.concat([classic_component("tran"),
                  classic_component("evspsblsoi"),
                  classic_component("evspsblveg")], axis=1)
comp.columns = ["T_CLASSIC", "Es_CLASSIC", "Ev_CLASSIC"]
classic_daily = pd.concat([le_day.rename("LE_CLASSIC"), n_day.rename("n_cl"), comp], axis=1)
classic_daily = classic_daily[classic_daily["n_cl"] >= MIN_DAY_POINTS].rename_axis("day").reset_index()
classic_daily["somme_CLASSIC"] = classic_daily[["T_CLASSIC", "Es_CLASSIC", "Ev_CLASSIC"]].sum(axis=1)
print("Fermeture CLASSIC (somme composantes / LE) :",
      round(classic_daily["somme_CLASSIC"].mean() / classic_daily["LE_CLASSIC"].mean(), 2))


def load_lai_daily():
    for fn in ["lai_daily.nc", "lai_monthly.nc", "lai_halfhourly.nc"]:
        df = load_classic_var("lai", fn)
        if df is not None:
            s = df.set_index("Date")["lai"].resample("1D").mean().ffill()
            print(f"LAI : lu dans CLASSIC ({fn})")
            return s.rename("LAI").rename_axis("day").reset_index()
    print(f"LAI : fichier CLASSIC absent -> LAI constant = {LAI_CONST}")
    return None


lai_df = load_lai_daily()

# ============================================================
# 5. OBSERVATIONS DE LA TOUR + FORMULES (pas demi-horaire)
# ============================================================
print("Observations tour...")
obs = pd.concat([pd.read_csv(os.path.join(OBS_PATH_FM, "EVAP 1.csv")),
                 pd.read_csv(os.path.join(OBS_PATH_FM, "EVAP 2.csv"))], ignore_index=True)
obs["Date"] = pd.to_datetime(obs[["Year", "Month", "Day", "Hour", "Minute"]], errors="coerce")
obs = obs.dropna(subset=["Date"]).sort_values("Date").drop_duplicates("Date")
obs["day"] = obs["Date"].dt.normalize()

required = [COL_LE, COL_RSD, COL_RN, COL_TA, COL_VPD, COL_PA, COL_WS]
missing = [c for c in required if c not in obs.columns]
if missing:
    raise KeyError(f"Colonnes absentes des observations : {missing}")
for c in required + [COL_G, COL_PREC, COL_GPP]:
    if c in obs.columns:
        obs[c] = pd.to_numeric(obs[c], errors="coerce")

if COL_G not in obs.columns:
    print("G absent -> G = 0")
    obs[COL_G] = 0.0
if COL_GPP not in obs.columns:
    print("GPP absent -> pas de T_obs (uWUE impossible)")
    obs[COL_GPP] = np.nan

# Unités / conversions
if obs[COL_TA].median() > 200:
    obs[COL_TA] = obs[COL_TA] - 273.15
obs[COL_PA] = to_kpa_pressure(obs[COL_PA])
obs[COL_VPD] = to_kpa_vpd(obs[COL_VPD]).clip(lower=0)
print(f"Contrôle unités tour : Ta médiane {obs[COL_TA].median():.1f} °C | "
      f"Pa {obs[COL_PA].median():.1f} kPa | VPD p95 {obs[COL_VPD].quantile(.95):.2f} kPa")

# Précipitation journalière (toutes heures) -> indicateur de canopée mouillée
pcol = COL_PREC if COL_PREC in obs.columns else None
if pcol is None:
    print("Precip_J_ful absent -> pas de distinction canopée mouillée/sèche")
    p_day = pd.Series(0.0, index=obs["day"].unique())
else:
    p_day = obs.groupby("day")[pcol].sum(min_count=1)
full_idx = pd.date_range(p_day.index.min(), p_day.index.max(), freq="D")
p_day = p_day.reindex(full_idx).fillna(0.0)
wet_df = pd.DataFrame({"P_day": p_day,
                       "wet": (p_day > WET_P_TODAY) | (p_day.shift(1).fillna(0) > WET_P_YESTERDAY)}
                      ).rename_axis("day").reset_index()

# Demi-heures de jour de la période d'étude
d = in_period(obs, "Date").copy()
d = d[d[COL_RSD] > SW_THRESHOLD].copy()
d = d.merge(soil_df, on="day", how="left")
d = d.merge(lai_df, on="day", how="left") if lai_df is not None else d.assign(LAI=np.nan)
d["LAI"] = d["LAI"].fillna(LAI_CONST).clip(lower=0.1)

# ---- Humidité du sol relative (extractable water) ----
rew = ((d["soil_ERA5"] - THETA_PF) / (THETA_CC - THETA_PF)).clip(0, 1)
f_theta_hyd = rew                              # linéaire pf -> cc, 1 au-dessus de cc
f_theta_pm = (rew / REW_CRIT).clip(0, 1)       # plafonnée (Jarvis/Feddes)

# ---- Termes de Penman-Monteith ----
Ta, Pa, VPD = d[COL_TA], d[COL_PA], d[COL_VPD]
A = (d[COL_RN] - d[COL_G]).clip(lower=0)
delta = 4098.0 * es_kpa(Ta) / (Ta + 237.3) ** 2          # kPa/K
gamma = 0.000665 * Pa                                      # kPa/K
rho_cp = (Pa * 1000.0 / (287.0 * (Ta + 273.15))) * 1013.0  # J m-3 K-1
u = d[COL_WS].clip(lower=0.5)
dz, z0 = 0.67 * CANOPY_H, 0.1 * CANOPY_H
ra = np.log((ZM - dz) / z0) ** 2 / (0.41 ** 2 * u)         # s/m (neutre)


def pm(rs):
    return ((delta * A + rho_cp * VPD / ra) / (delta + gamma * (1 + rs / ra))).clip(lower=0)


# 1) PM + conductance de canopée de type Jarvis-Stewart  (formule "littérature")
f_R = d[COL_RSD] / (d[COL_RSD] + K_R) * (1000 + K_R) / 1000
f_D = 1.0 / (1.0 + VPD / D0)
gc = (d["LAI"] * GS_MAX_LEAF * f_R * f_D * f_theta_pm).clip(lower=1 / 5000)
d["T_PM"] = pm(1.0 / gc)

# 2) Priestley-Taylor x fraction de couvert x f(theta)
fc = 1 - np.exp(-K_LAI * d["LAI"])
d["T_PT"] = (PT_ALPHA * delta / (delta + gamma) * A * fc * f_theta_pm).clip(lower=0)

# 3) Schéma de type HYDROTEL/BV3C simplifié : ETP x partition LAI x f(theta)
etp = pm(RS_REF)
d["ETP"] = etp
d["T_HYD"] = etp * fc * f_theta_hyd

# ---- ÉVAPORATION TOTALE (ET) par méthode ----
# PM-Jarvis : même conductance de canopée + conductance de sol/sous-bois (pas d'interception)
d["ET_PM"] = pm(1.0 / (gc + GC_SOIL))
# Priestley-Taylor classique contraint par l'humidité du sol
d["ET_PT"] = (PT_ALPHA * delta / (delta + gamma) * A * f_theta_pm).clip(lower=0)
# HYDROTEL-like : ETR = ETP x facteur d'humidité (T + évaporation du sol)
d["ET_HYD"] = etp * f_theta_hyd

# ---- uWUE : GPP*sqrt(VPD)/LE (demi-heures valides) ----
valid = (d[COL_LE] > 0) & (d[COL_GPP] > 0)
d["gv"] = np.where(valid, d[COL_GPP] * np.sqrt(d[COL_VPD]), np.nan)
d["le_v"] = np.where(valid, d[COL_LE], np.nan)

agg = (d.groupby("day")
         .agg(LE_obs=(COL_LE, "mean"), n=(COL_LE, "count"),
              T_PM=("T_PM", "mean"), T_PT=("T_PT", "mean"),
              T_HYD=("T_HYD", "mean"), ETP=("ETP", "mean"),
              ET_PM=("ET_PM", "mean"), ET_PT=("ET_PT", "mean"), ET_HYD=("ET_HYD", "mean"),
              Rsd=(COL_RSD, "mean"), Rn=(COL_RN, "mean"),
              gv=("gv", "sum"), le_v=("le_v", "sum"),
              n_valid=("gv", "count"), LAI=("LAI", "mean"))
         .reset_index())
agg = agg[agg["n"] >= MIN_DAY_POINTS].copy()
agg["uWUE_a"] = agg["gv"] / agg["le_v"]
agg.loc[agg["n_valid"] < MIN_DAY_POINTS, "uWUE_a"] = np.nan
agg = agg.merge(wet_df, on="day", how="left")
agg["wet"] = agg["wet"].fillna(False).astype(bool)
agg["year"] = agg["day"].dt.year

# uWUE potentielle : percentile 95 par année, sur jours à canopée sèche
dry = agg[~agg["wet"]]
uwue_p = dry.groupby("year")["uWUE_a"].quantile(UWUE_PCT / 100).rename("uWUE_p")
agg = agg.merge(uwue_p, on="year", how="left")
agg["T_frac_obs"] = (agg["uWUE_a"] / agg["uWUE_p"]).clip(0, 1)
agg["T_obs"] = agg["LE_obs"] * agg["T_frac_obs"]
agg["E_nonT_obs"] = agg["LE_obs"] - agg["T_obs"]

# Sensibilité de T/ET observée au percentile de la uWUE potentielle
sens = {}
for pct in [75, 90, 95, 99]:
    up = dry.groupby("year")["uWUE_a"].quantile(pct / 100).rename("up")
    tmp = agg.merge(up, on="year", how="left")
    tf = (tmp["uWUE_a"] / tmp["up"]).clip(0, 1)
    sens[f"P{pct}"] = tf.groupby(tmp["day"].dt.month).mean()
sens_df = pd.DataFrame(sens)
sens_df.index.name = "mois"
sens_df.to_csv(os.path.join(OUTPUT_DIR, "Sensibilite_T_sur_ET_obs_uWUE.csv"))
print("\n--- T/ET observé selon le percentile de uWUE_p ---\n", sens_df.round(2).to_string())

# ============================================================
# 6. FUSION JOURNALIERE
# ============================================================
daily = (agg.merge(classic_daily, on="day", how="inner")
            .merge(vpd_df, on="day", how="inner")
            .merge(soil_df, on="day", how="inner"))
daily = daily[daily["day"].dt.year.isin(YEARS) & daily["day"].dt.month.isin(MONTHS)].copy()
daily = daily.dropna(subset=["VPD_ERA5", "soil_ERA5", "LE_obs", "LE_CLASSIC"])
if daily.empty:
    raise ValueError("Aucun jour commun CLASSIC / tour / ERA5.")
daily["month"] = daily["day"].dt.month
daily["soil_pct"] = daily["soil_ERA5"].rank(pct=True) * 100
print(f"\nJours retenus : {len(daily)} | avec T_obs (uWUE) : {daily['T_obs'].notna().sum()}")

METHODS = {   # nom : (colonne, couleur, style)  -> ÉVAPORATION TOTALE
    "Obs (LE tour)": ("LE_obs", "black", "-"),
    "CLASSIC (hfls)": ("LE_CLASSIC", "tab:red", "-"),
    "Penman-Monteith (Jarvis)": ("ET_PM", "tab:green", "--"),
    "Priestley-Taylor": ("ET_PT", "tab:purple", "--"),
    "HYDROTEL-like (ETP x f(θ))": ("ET_HYD", "tab:blue", "--"),
}
SIMS = {k: v for k, v in METHODS.items() if k != "Obs (LE tour)"}

# ============================================================
# PARTIE A : COMPARAISON GLOBALE
# ============================================================
# A1. Cycle saisonnier de l'évaporation totale (tous les jours / canopée sèche)
fig, axes = plt.subplots(1, 2, figsize=(14, 5.5), sharey=True)
for ax, (ttl, df_) in zip(axes, [("Tous les jours", daily),
                                  ("Jours à canopée sèche (sans interception)", daily[~daily["wet"]])]):
    for name, (col, c, ls) in METHODS.items():
        m = df_.groupby("month")[col].mean()
        ax.plot(m.index, m.values, ls, color=c, marker="o", lw=2, label=name)
    ax.set_title(f"{ttl} (n={len(df_)})")
    ax.set_xlabel("Mois"); ax.set_xticks(MONTHS); ax.set_ylim(bottom=0); ax.grid(alpha=0.3)
axes[0].set_ylabel("Évaporation totale, moyenne de jour (W/m²)"); axes[0].legend(fontsize=8)
fig.suptitle("Évaporation totale : cycle saisonnier selon la méthode")
fig.tight_layout()
fig.savefig(os.path.join(OUTPUT_DIR, "A1_cycle_saisonnier_ET.png"), dpi=300)

# A2. Nuages 1:1 vs T_obs + statistiques
rows = []
fig, axes = plt.subplots(2, 2, figsize=(10, 9), sharex=True, sharey=True)
for ax, (name, (col, c, _)) in zip(axes.ravel(), SIMS.items()):
    dd = daily[["LE_obs", col]].dropna()
    ax.scatter(dd["LE_obs"], dd[col], s=12, alpha=0.35, color=c)
    lim = max(dd.max().max(), 1) * 1.05
    ax.plot([0, lim], [0, lim], "k--", lw=1)
    s_ = stats(daily[col], daily["LE_obs"]); rows.append({"Méthode": name, **s_})
    ax.set_title(f"{name}\nr={s_['r']:.2f} | biais={s_['biais']:.1f} | RMSE={s_['rmse']:.1f} (n={s_['n']})",
                 fontsize=10)
    ax.set_xlim(0, lim); ax.set_ylim(0, lim); ax.grid(alpha=0.3)
for ax in axes[1]:
    ax.set_xlabel("LE observé à la tour (W/m²)")
for ax in axes[:, 0]:
    ax.set_ylabel("ET simulée / calculée (W/m²)")
fig.tight_layout()
fig.savefig(os.path.join(OUTPUT_DIR, "A2_scatter_1a1_ET.png"), dpi=300)
stats_df = pd.DataFrame(rows)
stats_df.to_csv(os.path.join(OUTPUT_DIR, "A_statistiques_ET_vs_obs.csv"), index=False)
print("\n--- Statistiques ET vs LE observé ---\n", stats_df.round(2).to_string(index=False))

# ============================================================
# PARTIE B : REPONSE A LA VPD ET A L'HUMIDITE DU SOL
# ============================================================
vpd_bins = np.arange(0, np.ceil(daily["VPD_ERA5"].max() / VPD_BIN_WIDTH) * VPD_BIN_WIDTH
                     + VPD_BIN_WIDTH, VPD_BIN_WIDTH)
q = np.unique(np.nanquantile(daily["soil_ERA5"], np.linspace(0, 1, N_SOIL_BINS + 1)))


def plot_response(ax, df, xcol, bins, normalise=False):
    for name, (col, c, ls) in METHODS.items():
        b = binned(df[xcol], df[col], bins)
        if b.empty:
            continue
        k = df[col].mean() if normalise else 1.0
        ax.errorbar(b["x"], b["y"] / k, yerr=b["ic"] / k, fmt="o" + ls, color=c, ecolor=c,
                    capsize=3, lw=2, ms=4, elinewidth=1, label=name)
    ax.grid(alpha=0.3)


# B1. T vs VPD (absolu + normalisé)
fig, axes = plt.subplots(1, 2, figsize=(14, 5.5))
plot_response(axes[0], daily, "VPD_ERA5", vpd_bins)
plot_response(axes[1], daily, "VPD_ERA5", vpd_bins, normalise=True)
axes[0].set_ylabel("ET (W/m²)"); axes[1].set_ylabel("ET / ET moyenne (forme de la réponse)")
for ax in axes:
    ax.set_xlabel("VPD ERA5-Land moyenne journalière (kPa)"); ax.set_xlim(left=0); ax.set_ylim(bottom=0)
axes[0].legend(fontsize=8)
fig.suptitle("Réponse de l'évaporation totale à la VPD selon la méthode")
fig.tight_layout()
fig.savefig(os.path.join(OUTPUT_DIR, "B1_ET_vs_VPD.png"), dpi=300)

# B2. T vs humidité du sol
fig, axes = plt.subplots(1, 2, figsize=(14, 5.5))
plot_response(axes[0], daily, "soil_ERA5", q)
plot_response(axes[1], daily, "soil_ERA5", q, normalise=True)
axes[0].set_ylabel("ET (W/m²)"); axes[1].set_ylabel("ET / ET moyenne")
for ax in axes:
    ax.set_xlabel("Humidité volumique du sol ERA5-Land (m³/m³)"); ax.set_ylim(bottom=0)
axes[0].legend(fontsize=8)
fig.suptitle("Réponse de l'évaporation totale à l'humidité du sol selon la méthode")
fig.tight_layout()
fig.savefig(os.path.join(OUTPUT_DIR, "B2_ET_vs_humidite_sol.png"), dpi=300)

# B3. T vs VPD par classe d'humidité du sol (comme tes scripts précédents)
p10, p50 = daily["soil_pct"] <= DROUGHT_PCT, daily["soil_pct"] <= 50
soil_classes = [(f"Sécheresse intense (≤ {DROUGHT_PCT} %)", p10),
                ("Intermédiaire", p50 & ~p10),
                ("Sol humide (> 50 %)", ~p50)]
fig, axes = plt.subplots(1, 3, figsize=(17, 5.5), sharey=True)
for ax, (lab, mask) in zip(axes, soil_classes):
    plot_response(ax, daily[mask], "VPD_ERA5", vpd_bins)
    ax.set_title(f"{lab} (n={int(mask.sum())})")
    ax.set_xlabel("VPD ERA5-Land (kPa)"); ax.set_xlim(left=0); ax.set_ylim(bottom=0)
axes[0].set_ylabel("ET (W/m²)"); axes[0].legend(fontsize=8)
fig.tight_layout()
fig.savefig(os.path.join(OUTPUT_DIR, "B3_ET_vs_VPD_par_classe_sol.png"), dpi=300)

# ============================================================
# PARTIE C : PARTITIONNEMENT ET REGIMES DOMINANTS
# ============================================================
# --- CLASSIC ---
cc = ["T_CLASSIC", "Es_CLASSIC", "Ev_CLASSIC"]
daily["somme_CL"] = daily[cc].sum(axis=1)
for c_ in cc:
    daily[c_ + "_frac"] = daily[c_] / daily["somme_CL"].where(daily["somme_CL"] > 1)
daily["T_frac_CLASSIC"] = daily["T_CLASSIC_frac"]
lab_cl = {"T_CLASSIC": "Transpiration", "Es_CLASSIC": "Sol / non-transp.",
          "Ev_CLASSIC": "Canopée (interception)"}
daily["regime_CLASSIC"] = daily[cc].idxmax(axis=1).map(lab_cl)

# --- Observations ---
daily["regime_obs"] = np.where(
    daily["T_frac_obs"].isna(), None,
    np.where(daily["wet"], "Canopée (interception)",
             np.where(daily["T_frac_obs"] >= T_DOMINANT, "Transpiration", "Sol / non-transp.")))
daily.loc[daily["T_frac_obs"].isna(), "regime_obs"] = np.nan
colors_reg = {"Transpiration": "tab:green", "Sol / non-transp.": "tab:brown",
              "Canopée (interception)": "tab:cyan"}
order = list(colors_reg)

# C1. Partitionnement moyen par mois (somme des flux / somme)
fig, axes = plt.subplots(1, 2, figsize=(14, 5.5), sharey=True)
cl_m = daily.groupby("month")[cc].sum()
cl_m = cl_m.div(cl_m.sum(axis=1), axis=0) * 100
cl_m.columns = [lab_cl[c_] for c_ in cc]
cl_m[order].plot(kind="bar", stacked=True, ax=axes[0], color=[colors_reg[k] for k in order], rot=0)
axes[0].set_title("CLASSIC : part de chaque composante dans LE")

ob = daily.dropna(subset=["T_obs"]).copy()
ob["Transpiration"] = ob["T_obs"]
ob["Canopée (interception)"] = np.where(ob["wet"], ob["E_nonT_obs"], 0.0)
ob["Sol / non-transp."] = np.where(ob["wet"], 0.0, ob["E_nonT_obs"])
ob_m = ob.groupby("month")[order].sum()
ob_m = ob_m.div(ob_m.sum(axis=1), axis=0) * 100
ob_m[order].plot(kind="bar", stacked=True, ax=axes[1], color=[colors_reg[k] for k in order], rot=0)
axes[1].set_title("Observations (uWUE + canopée mouillée) : part de LE")
for ax in axes:
    ax.set_xlabel("Mois"); ax.set_ylabel("% du flux latent")
axes[0].legend(fontsize=8, loc="lower right"); axes[1].get_legend().remove()
fig.tight_layout()
fig.savefig(os.path.join(OUTPUT_DIR, "C1_partitionnement_mensuel.png"), dpi=300)

# C2. Régimes dominants : fréquence des jours par mois
fig, axes = plt.subplots(1, 2, figsize=(14, 5.5), sharey=True)
for ax, col, ttl in [(axes[0], "regime_CLASSIC", "CLASSIC"), (axes[1], "regime_obs", "Observations")]:
    sub = daily.dropna(subset=[col])
    ct = pd.crosstab(sub["month"], sub[col], normalize="index").reindex(columns=order, fill_value=0) * 100
    ct.plot(kind="bar", stacked=True, ax=ax, color=[colors_reg[k] for k in order], rot=0, legend=False)
    ax.set_title(f"Évaporation dominée par… ({ttl})")
    ax.set_xlabel("Mois"); ax.set_ylabel("% des jours")
axes[0].legend(fontsize=8, loc="lower right")
fig.tight_layout()
fig.savefig(os.path.join(OUTPUT_DIR, "C2_regimes_dominants.png"), dpi=300)

# C3. T/ET vs VPD et vs humidité du sol (CLASSIC vs obs)
fig, axes = plt.subplots(1, 2, figsize=(14, 5.5), sharey=True)
for ax, xcol, bins, xl in [(axes[0], "VPD_ERA5", vpd_bins, "VPD ERA5-Land (kPa)"),
                           (axes[1], "soil_ERA5", q, "Humidité du sol ERA5-Land (m³/m³)")]:
    for lab, ycol, c in [("CLASSIC", "T_frac_CLASSIC", "tab:red"), ("Obs (uWUE)", "T_frac_obs", "black")]:
        b = binned(daily[xcol], daily[ycol], bins)
        ax.errorbar(b["x"], b["y"], yerr=b["ic"], fmt="o-", color=c, capsize=3, lw=2, ms=4, label=lab)
    ax.axhline(T_DOMINANT, color="gray", ls=":")
    ax.set_xlabel(xl); ax.set_ylim(0, 1); ax.grid(alpha=0.3)
axes[0].set_ylabel("T / ET"); axes[0].legend()
fig.suptitle("Basculement : part de la transpiration dans l'évaporation")
fig.tight_layout()
fig.savefig(os.path.join(OUTPUT_DIR, "C3_T_sur_ET_vs_VPD_et_sol.png"), dpi=300)

# C4. Tableau de régimes par classe d'humidité du sol et état de la canopée
tab = []
for lab, mask in soil_classes:
    sub = daily[mask]
    for src, col in [("CLASSIC", "regime_CLASSIC"), ("Obs", "regime_obs")]:
        s2 = sub.dropna(subset=[col])
        if len(s2):
            fr = s2[col].value_counts(normalize=True).reindex(order, fill_value=0) * 100
            tab.append({"Classe sol": lab, "Source": src, "n_jours": len(s2), **fr.round(1).to_dict()})
tab_df = pd.DataFrame(tab)
tab_df.to_csv(os.path.join(OUTPUT_DIR, "C_regimes_par_classe_sol.csv"), index=False)
print("\n--- Régimes dominants (% des jours) ---\n", tab_df.to_string(index=False))

summ = pd.DataFrame({
    "T/ET moyen CLASSIC": [daily["T_frac_CLASSIC"].mean()],
    "T/ET moyen obs (uWUE)": [daily["T_frac_obs"].mean()],
    "Part jours canopée mouillée (obs)": [daily["wet"].mean()],
    "Part Ev/LE CLASSIC": [daily["Ev_CLASSIC_frac"].mean()],
    "Part Es/LE CLASSIC": [daily["Es_CLASSIC_frac"].mean()],
})
print("\n--- Résumé du partitionnement ---\n", summ.round(3).to_string(index=False))

# ============================================================
# EXPORTS
# ============================================================
daily.to_csv(os.path.join(OUTPUT_DIR, "Donnees_journalieres_transpiration.csv"), index=False)
plt.show()
print(f"\nTerminé. Résultats dans : {OUTPUT_DIR}")
