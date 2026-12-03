"""Configuration de l'évaluation — version LA ROMAINE (obs « Bernard_spruce_moss », sans neige observée).

TOUT ce qui dépend du site / des fichiers est ici. Pour un autre site, on ne modifie que ces valeurs
(via run_evaluation_romaine.py) : aucun autre module ne contient de nom de colonne, de chemin ou de date en dur.
"""
from dataclasses import dataclass, field
from typing import Optional
import warnings
import pandas as pd


@dataclass(frozen=True)
class Period:
    """Période d'analyse. `start` et `end` sont INCLUS (format 'AAAA-MM-JJ')."""
    label: str
    start: str
    end: str

    @property
    def t0(self):
        return pd.Timestamp(self.start)

    @property
    def t1(self):                      # borne exclusive = lendemain de `end`
        return pd.Timestamp(self.end) + pd.Timedelta(days=1)

    @property
    def n_days(self):
        return (self.t1 - self.t0).days


@dataclass(frozen=True)
class Variable:
    """Couple (colonne obs, variable CLASSIC) à évaluer.

    group      : "flux" -> figures de l'étape 03 (SW, LE, H, Rn) ; "other" -> étape 05.
    label      : nom affiché (par défaut le nom de la colonne obs).
    obs_native : colonne obs utilisée en DEMI-HORAIRE (valeurs mesurées, non comblées). La colonne `obs`
                 (gap-filled) sert aux moyennes journalières/mensuelles. None = même colonne partout.
    min_frac   : fraction min. de pas valides pour garder une journée (0.05 pour l'albédo : jour seulement).
    """
    obs: str
    sim: str
    units: str
    label: Optional[str] = None
    group: str = "other"
    obs_native: Optional[str] = None
    min_frac: float = 0.5

    @property
    def name(self):
        return self.label or self.obs


# ------------------------------------------------------------------ valeurs par défaut : LA ROMAINE
# Colonnes des observations (fichier gap-filled Bernard_spruce_moss.csv).
DEFAULT_OBS_COLS = dict(
    rsd="rad_shortwave_down_CNR4", rsu="rad_shortwave_up_CNR4",      # rayonnement (SW/LW, bas/haut)
    rld="rad_longwave_down_CNR4", rlu="rad_longwave_up_CNR4",
    albedo="albedo_CNR4",
    # Bilan d'énergie : valeurs MESURÉES demi-horaires (corrigées pour la fermeture, non comblées).
    # ⚠ LE_corr / H_corr sont corrigés pour la fermeture : la fermeture « obs » du bilan 07 est donc
    # forcée. Si le fichier contient LE / H non corrigés, les mettre ici.
    h="H_corr", le="LE_corr",
    g=None,
    ta_forcing=None, vpd_forcing=None,      # pas de Ta / VPD connus dans le fichier : voir cfg.drivers
)

# Variable CLASSIC -> fichier NetCDF (identique à classic_vs_obs.py). Fichier absent -> ignoré.
DEFAULT_CLASSIC_FILES = {
    "hfss": "hfss_halfhourly.nc", "hfls": "hfls_halfhourly.nc", "gflx": "gflx_halfhourly.nc",
    "rsds": "rsds_halfhourly.nc", "rss": "rss_halfhourly.nc",      # SW bas / SW net
    "rlds": "rlds_halfhourly.nc", "rls": "rls_halfhourly.nc",      # LW bas / LW net
    "albs": "albs_halfhourly.nc",
    "snw": "snw_daily.nc", "snc": "snc_daily.nc", "snm": "snm_daily.nc", "snd": "snd_daily.nc",
    "mrsol": "mrsol_daily.nc", "tsl": "tsl_daily.nc", "ts": "ts_halfhourly.nc",
    "pr": "pr_daily.nc", "evspsbl": "evspsbl_daily.nc", "mrro": "mrro_daily.nc",
    "gpp": "gpp_halfhourly.nc", "npp": "npp_daily.nc",
    "evspsblsoi": "evspsblsoi_daily.nc", "evspsblveg": "evspsblveg_daily.nc",
    "rootdpth": "rootdpth_monthly_perpft.nc",
    "mrsll": "mrsll_daily.nc",   # optionnel : eau liquide par couche (kg m-2)
    "mrsfl": "mrsfl_daily.nc",   # optionnel : eau gelée par couche   (kg m-2)
}

# Variables évaluées. Variables DÉRIVÉES calculées automatiquement au chargement :
#   CLASSIC : rsus = rsds - rss ; rlus = rlds - rls ; rn ; albedo = albs si rsds > 10 W m-2 ;
#             vwc_liq (eau liquide, m3 m-3) = mrsll, sinon mrsol - mrsfl ; vwc_ice = mrsfl
#   obs     : Rn_obs = SW↓ - SW↑ + LW↓ - LW↑ ; albedo_obs = albedo_CNR4 le jour (SW↓ > 10), 0 < a < 1
DERIVED_OBS = {"Rn_obs", "albedo_obs"}

DEFAULT_VARIABLES = [
    Variable("rad_shortwave_up_CNR4", "rsus", "W m-2", "SW réfléchi (SW↑)", "flux"),
    Variable("GPP_DT", "gpp", "µmol m-2 s-1", "GPP"),
    Variable("LE_corr_gf_rf", "hfls", "W m-2", "LE", "flux", obs_native="LE_corr"),
    Variable("H_corr_gf_rf", "hfss", "W m-2", "H", "flux", obs_native="H_corr"),
    Variable("Rn_obs", "rn", "W m-2", "Rn", "flux"),
    Variable("rad_longwave_up_CNR4", "rlus", "W m-2", "LW émis (LW↑)"),
    Variable("albedo_obs", "albedo", "-", "Albédo (jour)", min_frac=0.05),
    Variable("G", "gflx", "W m-2", "Flux de chaleur du sol"),
    Variable("soil_temp_CS650_1", "tsl", "°C", "Température du sol"),
    Variable("soil_watercontent_CS650_2", "vwc_liq", "m3 m-3", "Eau liquide du sol"),
    #Variable("GPP", "gpp", "µmol m-2 s-1", "GPP"),
]

# Variables de neige SIMULÉES (CLASSIC seul : pas d'observation de neige à La Romaine)
DEFAULT_SNOW_VARIABLES = {
    "snw": "SWE (kg/m2)", "snc": "Couverture (-)", "snm": "Fonte (kg/m2/s)", "snd": "Profondeur (m)",
}


@dataclass
class EvalConfig:
    # --- chemins
    obs_dir: str
    classic_dir: str
    output_dir: str
    obs_files: list = field(default_factory=lambda: ["Bernard_spruce_moss_GPP.csv"])
    # 1er fichier = principal ; les suivants (ex. "Bernard_spruce_moss_ground.csv") apportent seulement
    # les colonnes absentes du principal (fusion sur le temps).
    obs_snow_csv: Optional[str] = None       # PAS d'obs de neige à La Romaine : laisser None

    # --- description des données
    timestamp_col: str = "timestamp"         # colonne de date des obs (ISO, sinon jj/mm/aaaa hh:mm)
    start: Optional[str] = "2018-06-01"      # fenêtre d'analyse (obs ET CLASSIC) ; None = tout
    end: Optional[str] = "2026-12-31"
    sim_shift_hours: object = "auto"         # décalage appliqué à CLASSIC sous-journalier : "auto", un nombre, ou 0
    obs_cols: dict = field(default_factory=lambda: dict(DEFAULT_OBS_COLS))
    classic_files: dict = field(default_factory=lambda: dict(DEFAULT_CLASSIC_FILES))
    variables: list = field(default_factory=lambda: list(DEFAULT_VARIABLES))
    snow_variables: dict = field(default_factory=lambda: dict(DEFAULT_SNOW_VARIABLES))
    temperature_obs_cols: tuple = ("soil_temp_CS650_1",)   # converties K -> °C si besoin (auto)

    # --- conversions d'unités CLASSIC
    gpp_factor: float = 1e9 / 12.011         # kg C m-2 s-1 -> µmol CO2 m-2 s-1
    npp_sign: int = -1
    et_obs_col: Optional[str] = None         # pas d'ET observée à La Romaine
    et_obs_factor: float = 48.0
    g_obs: Optional[str] = "G"               # flux de chaleur du sol observé (2e bilan d'énergie)
    soil_layer_thickness: float = 0.1        # m ; SEULEMENT si le NetCDF n'a pas de bornes de couches
    soil_layer: int = 0                      # couche de sol utilisée pour mrsol / tsl / mrsll / mrsfl
    root_pfts: dict = field(default_factory=lambda: {"PFT 1": 0, "PFT 8": 7})

    # --- analyses
    periods: list = field(default_factory=list)   # 5 Period -> 5 graphiques + la moyenne annuelle = 6
    example_year: int = 2021
    surface_period: Optional[Period] = None
    day: Optional[str] = None
    energy_year: int = 2021
    native_max_days: int = 31

    soil_year: int = 2022
    root_years: tuple = (2018, 2023)

    snow_sites: tuple = ()
    snow_window: tuple = ("2018-10-01", "2023-06-01")
    snow_check_year: int = 2019
    snow_threshold_cm: float = 2.0
    melt_frac: float = 0.9
    snow_sim_basis: str = "snd"
    water_years: tuple = (2019,)             # année hydrologique oct -> sept (2019 = 2019-2020)

    g_sim: Optional[str] = "gflx"
    g_sim_sign: int = 1                      # -1 si G est négatif en plein jour d'été
    energy_weighted: bool = True

    heatmap_vars: list = field(default_factory=lambda: [
        "LE_corr_gf_rf", "H_corr_gf_rf", "Rn_obs", "rad_shortwave_up_CNR4", "rad_longwave_up_CNR4"])
    heatmap_min_n: int = 15

    diurnal_vars: list = field(default_factory=lambda: ["H_corr_gf_rf", "LE_corr_gf_rf", "Rn_obs"])
    # (colonne obs MESURÉE, variable CLASSIC, libellé) : demi-horaire -> on utilise les colonnes non comblées
    responses: list = field(default_factory=lambda: [("LE_corr", "hfls", "LE"), ("H_corr", "hfss", "H")])
    drivers: Optional[dict] = None           # {"TA": (colonne, libellé), ...} ; défaut : SW↓ seulement

    def __post_init__(self):
        if self.drivers is None:
            self.drivers = {"SW": (self.obs_cols["rsd"], "SW↓ (W m-2)")}
            if self.obs_cols.get("ta_forcing"):
                self.drivers["TA"] = (self.obs_cols["ta_forcing"], "Ta (°C)")
            if self.obs_cols.get("vpd_forcing"):
                self.drivers["VPD"] = (self.obs_cols["vpd_forcing"], "VPD (kPa)")
        if len(self.periods) != 5:
            warnings.warn(f"{len(self.periods)} période(s) définie(s) : le protocole prévoit 5 périodes "
                          "(5 graphiques + moyenne annuelle = 6 par variable).")
