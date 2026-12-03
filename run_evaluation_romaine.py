# LA ROMAINE : simulation CLASSIC (SiteLevelRomaine/Transient) vs tour à flux « Bernard spruce-moss ».
# Chemins repris de classic_vs_obs.py. CONVENTION GRAPHIQUE : obs = gris foncé, CLASSIC = bleu (classic_eval/style.py).
# Chaque sous-étape est isolée (_safe) ; EVAL_DEBUG=1 affiche le détail technique des erreurs.
import platform
from classic_eval_LR import EvalConfig, Period, run

# --- Chemins : Windows lit le WSL via \\wsl.localhost ; sous WSL/Linux : chemins natifs.
if platform.system() == "Windows":
    SIM_DIR = r"\\wsl.localhost\Ubuntu\home\danyblanchet7\CLASSIC\outputFiles\SiteLevelRomaine\Transient"
    OBS_DIR = r"C:\Users\danyblanchet7\Desktop\Data analysis\data"
    OUT_DIR = r"C:\Users\danyblanchet7\Desktop\Data analysis\FM\Evaluation_Romaine"
else:
    SIM_DIR = "/home/danyblanchet7/CLASSIC/outputFiles/SiteLevelRomaine/Transient"
    OBS_DIR = "/mnt/c/Users/danyblanchet7/Desktop/Data analysis/data"
    OUT_DIR = "/mnt/c/Users/danyblanchet7/Desktop/Data analysis/FM/Evaluation_Romaine"

cfg = EvalConfig(
    obs_dir=OBS_DIR, classic_dir=SIM_DIR, output_dir=OUT_DIR,
    obs_files=["Bernard_spruce_moss_GPP.csv"] + ["Bernard_spruce_moss_ground.csv"],        # + "Bernard_spruce_moss_ground.csv" si besoin (sol, G)
    obs_snow_csv=None,                            # aucune obs de neige à La Romaine
    start="2018-06-01", end="2026-12-31",
    sim_shift_hours="auto",                       # ou un nombre (ex. -5.0) ; 0 pour désactiver

    # 5 périodes PLACEHOLDER (étés 2018-2022) : À REMPLACER par vos périodes d'intérêt à La Romaine.
    periods=[
        Period("Été 2018", "2018-06-15", "2018-07-15"),
        Period("Été 2019", "2019-06-15", "2019-07-15"),
        Period("Été 2020", "2020-06-15", "2020-07-15"),
        Period("Été 2021", "2021-06-15", "2021-07-15"),
        Period("Été 2022", "2022-06-15", "2022-07-15"),
    ],
    example_year=None, energy_year=2021, soil_year=2022, root_years=(2018, 2023),
    water_years=(2019,),

    soil_layer=0, soil_layer_thickness=0.1,       # épaisseur lue dans le NetCDF si les bornes existent
    g_obs="G", g_sim="gflx", g_sim_sign=1,        # -1 si G est négatif en plein jour d'été
    # Pour ajouter une variable : cfg.variables.append(Variable("col_obs", "var_classic", "unités", "Nom", "flux"))
)

if __name__ == "__main__":
    run(cfg)
