"""Lecture des observations (CSV « Bernard_spruce_moss ») et des sorties CLASSIC (NetCDF).

Sortie de load_obs     : DataFrame avec une colonne `Date`.
Sortie de load_classic : dict {nom_variable: DataFrame(Date, nom_variable)}.
Variables dérivées ajoutées automatiquement : rsus, rlus, rn, albedo, vwc_liq, vwc_ice (CLASSIC) ;
Rn_obs, albedo_obs (obs). Lecture CLASSIC = celle de classic_vs_obs.py (xarray, dates cftime, bornes de couches).
"""
import gc
import os
import warnings
import numpy as np
import pandas as pd
import netCDF4 as nc
import xarray as xr

from .config import DERIVED_OBS

DAYLIGHT_SW_MIN = 10.0     # W m-2 : l'albédo n'est défini que de jour (SW↓ > seuil)


# ----------------------------------------------------------------- observations
def _needed_obs_columns(cfg):
    cols = [cfg.timestamp_col]
    cols += [v.obs for v in cfg.variables if v.obs not in DERIVED_OBS]
    cols += [v.obs_native for v in cfg.variables if v.obs_native]
    cols += [c for c in cfg.obs_cols.values() if c]
    cols += [c for c in (cfg.g_obs, cfg.et_obs_col) if c]
    cols += list(cfg.temperature_obs_cols)
    cols += [c for c, _ in cfg.drivers.values()]
    return list(dict.fromkeys(cols))          # sans doublons, ordre conservé


def _parse_timestamp(col):
    """Format ISO (2019-03-04 12:30:00) d'abord ; sinon jj/mm/aaaa hh:mm."""
    try:
        ts = pd.to_datetime(col, format="ISO8601", errors="coerce")
    except (TypeError, ValueError):
        ts = pd.to_datetime(col, errors="coerce")
    if ts.isna().mean() > 0.5:
        try:
            ts = pd.to_datetime(col, dayfirst=True, format="mixed", errors="coerce")
        except (TypeError, ValueError):
            ts = pd.to_datetime(col, dayfirst=True, errors="coerce")
    return ts


def _read_obs_file(path, cfg, needed):
    """Lit un fichier d'obs (csv à tabulations/virgules/;, xlsx ou parquet) -> DataFrame Date + colonnes utiles."""
    suf = os.path.splitext(path)[1].lower()
    if suf in (".xlsx", ".xls"):
        df = pd.read_excel(path)
    elif suf == ".parquet":
        df = pd.read_parquet(path)
    else:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            first = f.readline()
        sep = "\t" if first.count("\t") >= first.count(",") and "\t" in first else ("," if "," in first else ";")
        header = pd.read_csv(path, sep=sep, nrows=0).columns
        df = pd.read_csv(path, sep=sep, usecols=[c for c in needed if c in header], low_memory=False)
    if cfg.timestamp_col not in df.columns:
        raise KeyError(f"colonne '{cfg.timestamp_col}' absente de {os.path.basename(path)}")
    missing = [c for c in needed if c not in df.columns]
    if missing:
        print(f"  colonnes absentes de {os.path.basename(path)} : {missing}")
    out = pd.DataFrame({"Date": _parse_timestamp(df[cfg.timestamp_col])})
    for c in df.columns:
        if c != cfg.timestamp_col and c in needed:
            out[c] = pd.to_numeric(df[c], errors="coerce").astype("float32")
    out = out[out["Date"].notna()].drop_duplicates("Date").sort_values("Date")
    return out.reset_index(drop=True)


def load_obs(cfg):
    """Lit Bernard_spruce_moss.csv (+ fichiers supplémentaires), borne à [start, end], ajoute Rn_obs / albedo_obs."""
    needed = _needed_obs_columns(cfg)
    print("... lecture des observations")
    obs = None
    for f in cfg.obs_files:
        d = _read_obs_file(os.path.join(cfg.obs_dir, f), cfg, needed)
        if obs is None:
            obs = d
        else:                                   # fichiers suivants : seulement les colonnes nouvelles
            new = [c for c in d.columns if c == "Date" or c not in obs.columns]
            obs = obs.merge(d[new], on="Date", how="outer")
    gc.collect()
    obs = obs.sort_values("Date").reset_index(drop=True)
    if cfg.start:
        obs = obs[obs["Date"] >= pd.Timestamp(cfg.start)]
    if cfg.end:
        obs = obs[obs["Date"] < pd.Timestamp(cfg.end) + pd.Timedelta(days=1)]
    obs = obs.reset_index(drop=True)

    for col in cfg.temperature_obs_cols:          # K -> °C seulement si la colonne est en Kelvin
        if col in obs.columns and obs[col].median() > 150:
            obs[col] = obs[col] - 273.15
            print(f"  {col} : convertie de K vers °C")

    c = cfg.obs_cols
    if all(c.get(k) in obs.columns for k in ("rsd", "rsu", "rld", "rlu")):
        obs["Rn_obs"] = obs[c["rsd"]] - obs[c["rsu"]] + obs[c["rld"]] - obs[c["rlu"]]
    else:
        print("  Rn_obs non calculable (colonnes de rayonnement manquantes)")
    if c.get("albedo") in obs.columns:            # albédo de jour seulement, valeurs physiques (0 < a < 1)
        a = obs[c["albedo"]]
        if c["rsd"] in obs.columns:
            a = a.where(obs[c["rsd"]] > DAYLIGHT_SW_MIN)
        obs["albedo_obs"] = a.where((a > 0) & (a < 1))
    if cfg.et_obs_col and cfg.et_obs_col in obs.columns:
        obs["ET_mm_d"] = obs[cfg.et_obs_col] * cfg.et_obs_factor
    print("  observations :", obs.shape, f"({obs['Date'].min():%Y-%m-%d} -> {obs['Date'].max():%Y-%m-%d})")
    return obs


# ----------------------------------------------------------------------- CLASSIC
def read_time(ds):
    """Axe temps d'un NetCDF (netCDF4.Dataset) -> DatetimeIndex (robuste aux calendriers cftime)."""
    t = ds.variables["time"]
    dates = nc.num2date(t[:], units=t.units, calendar=getattr(t, "calendar", "standard"))
    return pd.to_datetime([d.isoformat() for d in dates])


def _to_datetimeindex(time_values):
    """Axe temps xarray (datetime64 ou cftime, ex. calendrier noleap) -> DatetimeIndex."""
    idx = pd.Index(time_values)
    if isinstance(idx, pd.DatetimeIndex):
        return idx
    return pd.DatetimeIndex([pd.Timestamp(t.year, t.month, t.day, t.hour, t.minute, t.second) for t in idx])


def _open_dataset(path):
    try:
        return xr.open_dataset(path, decode_times=xr.coders.CFDatetimeCoder(use_cftime=True))
    except AttributeError:                         # xarray plus ancien
        return xr.open_dataset(path, use_cftime=True)


def _layer_thickness(ds, n_layers, fallback):
    """Épaisseur des couches (m) à partir des bornes du NetCDF, sinon `fallback`."""
    for name in ds.variables:
        low = name.lower()
        if ("bnds" in low or "bounds" in low) and ds[name].ndim == 2 and ds[name].shape[1] == 2:
            if ds[name].shape[0] == n_layers and "depth" in low:
                b = ds[name].values
                return np.abs(b[:, 1] - b[:, 0])
    warnings.warn(f"Bornes de couches introuvables : épaisseur = {fallback} m partout (cfg.soil_layer_thickness).")
    return np.full(n_layers, fallback)


def read_series(path, variable, layer=None, fallback_thickness=0.1):
    """(DataFrame Date/variable, unités, épaisseur de couche ou None). Dimensions de taille 1 écrasées ;
    s'il reste une dimension verticale, on sélectionne `layer`."""
    ds = _open_dataset(path)
    try:
        if variable in ds.data_vars:
            da = ds[variable]
        else:                                       # nom de variable différent du nom du fichier
            cands = [v for v in ds.data_vars if "bnds" not in v.lower() and "bounds" not in v.lower()]
            da = ds[cands[0]]
        units = str(da.attrs.get("units", "")).strip()
        tdim = next(d for d in da.dims if d.lower() in ("time", "t"))
        da = da.squeeze(drop=True) if da.ndim > 1 else da
        if tdim not in da.dims:
            da = da.expand_dims(tdim)
        thickness = None
        if da.ndim > 1:
            vdim = next(d for d in da.dims if d != tdim)
            thickness = float(_layer_thickness(ds, da.sizes[vdim], fallback_thickness)[layer or 0])
            da = da.isel({vdim: layer or 0})
        vals = da.values.astype(float)
        vals[np.abs(vals) > 1e10] = np.nan           # valeurs de remplissage
        df = pd.DataFrame({"Date": _to_datetimeindex(ds[tdim].values), variable: vals})
    finally:
        ds.close()
    df = df.drop_duplicates("Date").sort_values("Date").reset_index(drop=True)
    return df, units, thickness


def read_root_depth(path, pfts):
    """Profondeur racinaire (m) par PFT : DataFrame Date + une colonne par PFT demandé."""
    ds = nc.Dataset(path)
    try:
        v = ds.variables["rootdpth"]                       # (time, pft, lat, lon)
        data = {name: np.ma.filled(np.ma.asarray(v[:, idx, 0, 0], dtype=float), np.nan)
                for name, idx in pfts.items()}
        df = pd.DataFrame({"Date": read_time(ds), **data})
    finally:
        ds.close()
    return df.sort_values("Date").reset_index(drop=True)


def load_classic(cfg):
    """Charge toutes les sorties listées dans cfg.classic_files (fichier absent -> ignoré)."""
    print("... lecture de CLASSIC")
    classic = {}
    for name, filename in cfg.classic_files.items():
        path = os.path.join(cfg.classic_dir, filename)
        if not os.path.exists(path):
            print(f"  {name} : fichier absent ({filename}), ignoré")
            continue
        if name == "rootdpth":
            classic[name] = read_root_depth(path, cfg.root_pfts)
            print(f"  {name} ok")
            continue

        layered = name in ("tsl", "mrsol", "mrsll", "mrsfl")
        df, units, thick = read_series(path, name, cfg.soil_layer if layered else None,
                                       cfg.soil_layer_thickness)
        if name == "gpp":                                   # kg C m-2 s-1 -> µmol CO2 m-2 s-1
            df[name] *= cfg.gpp_factor
        elif name in ("mrsol", "mrsll", "mrsfl"):           # kg m-2 -> fraction volumique (m3 m-3)
            df[name] /= 1000.0 * (thick or cfg.soil_layer_thickness)
        elif name == "tsl" or units.lower() in ("k", "kelvin"):   # température en Kelvin -> °C
            if np.nanmean(df[name]) > 150:
                df[name] -= 273.15
                print(f"  {name} : K -> °C")
        if cfg.start:
            df = df[df["Date"] >= pd.Timestamp(cfg.start)]
        if cfg.end:
            df = df[df["Date"] < pd.Timestamp(cfg.end) + pd.Timedelta(days=1)]
        classic[name] = df.reset_index(drop=True)
        print(f"  {name} ok")

    _add_derived(classic, cfg)
    return classic


def _add_derived(classic, cfg):
    """rsus, rlus, rn, albedo ; eau liquide/gelée du sol ; nee_proxy ; ET en mm/j."""
    if "npp" in classic:        # NEE ~ -NPP (ignore la respiration hétérotrophe : approximation)
        classic["nee_proxy"] = pd.DataFrame({
            "Date": classic["npp"]["Date"],
            "nee_proxy": classic["npp"]["npp"].values * cfg.gpp_factor * cfg.npp_sign})
    for src, out in (("evspsbl", "et_mmd"), ("evspsblsoi", "et_soi_mmd"), ("evspsblveg", "et_veg_mmd")):
        if src in classic:      # kg m-2 s-1 -> mm/j
            classic[out] = pd.DataFrame({"Date": classic[src]["Date"], out: classic[src][src].values * 86400})
    need = {"rsus": ("rsds", "rss"), "rlus": ("rlds", "rls")}
    for out, (down, net) in need.items():
        if down in classic and net in classic:
            classic[out] = pd.DataFrame({
                "Date": classic[down]["Date"],
                out: classic[down][down].values - classic[net][net].values})   # ↑ = ↓ - net
        else:
            print(f"  {out} non calculable ({down}/{net} manquant)")
    if all(k in classic for k in ("rsds", "rsus", "rlds", "rlus")):
        classic["rn"] = pd.DataFrame({
            "Date": classic["rsds"]["Date"],
            "rn": (classic["rsds"]["rsds"].values - classic["rsus"]["rsus"].values
                   + classic["rlds"]["rlds"].values - classic["rlus"]["rlus"].values)})
    if "albs" in classic:       # albédo de jour seulement (comme les obs)
        a = classic["albs"].copy()
        if "rsds" in classic:
            sw = classic["rsds"].set_index("Date")["rsds"].reindex(a["Date"]).values
            a["albs"] = a["albs"].where(sw > DAYLIGHT_SW_MIN)
        classic["albedo"] = a.rename(columns={"albs": "albedo"})
    # eau du sol (m3 m-3, couche cfg.soil_layer) : liquide = mrsll, sinon mrsol - mrsfl
    if "mrsfl" in classic:
        classic["vwc_ice"] = classic["mrsfl"].rename(columns={"mrsfl": "vwc_ice"})
    if "mrsll" in classic:
        classic["vwc_liq"] = classic["mrsll"].rename(columns={"mrsll": "vwc_liq"})
    elif "mrsol" in classic:
        liq = classic["mrsol"].rename(columns={"mrsol": "vwc_liq"}).copy()
        if "mrsfl" in classic:
            liq["vwc_liq"] -= classic["mrsfl"].set_index("Date")["mrsfl"].reindex(liq["Date"]).values
        else:
            warnings.warn("mrsll/mrsfl absents : 'vwc_liq' = mrsol (eau TOTALE, glace incluse).")
        classic["vwc_liq"] = liq
