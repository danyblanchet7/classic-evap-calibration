# classic_eval — évaluation d'une simulation CLASSIC contre des observations de tour à flux

Package Python modulaire : **un seul fichier à éditer** (`run_evaluation.py`), tout le reste est générique.

## Convention graphique
**Observations = gris foncé, CLASSIC = bleu**, partout (`classic_eval/style.py`).
Exceptions assumées : graphiques qui ne comparent pas obs/sim (composantes du bilan d'eau, du bilan d'énergie, couverture
de neige, heatmaps). Les deux sites de neige (LG, CAN) sont en gris clair, leur moyenne en gris foncé.

## Utilisation
```bash
pip install pandas numpy matplotlib netCDF4
python run_evaluation.py                 # tout
# ou, dans Python : run(cfg, stages=["annual", "day"])
```
Test sans vos données : `python examples/make_demo_data.py demo_data` (jeu synthétique) puis pointer `cfg` vers `demo_data/`.

## Étapes et dossiers de sortie (dans l'ordre demandé)
| Étape | Dossier | Contenu |
|---|---|---|
| `annual` | 01_moyenne_annuelle | cycle mensuel moyen de toutes les variables (+ un fichier par variable dans `par_variable/`) ; métriques + IAV |
| `year` | 02_annee_exemple | une année complète, toutes les variables (+ un fichier par variable dans `par_variable/`) |
| `fluxes` | 03_flux_SW_LE_H | **6 graphiques par variable** (moyenne annuelle + vos 5 périodes) : SW↑, LE, H, Rn |
| `heatmaps` | 03b_heatmaps | RMSE / R² / biais par année × mois : LE, H, GPP, Rn, SW↑, LW↑ |
| `snow` | 04_neige | hauteur obs vs CLASSIC, variables de neige, dates début/fin, vérification d'une année, albédo vs neige |
| `others` | 05_autres | 6 graphiques des autres variables, cycle diurne + déphasage, phénologie GPP, réponse aux forçages, partition de l'ET (total/sol/végétation), NEE, eau du sol (couche 0 seule + autres couches ensemble), racines |
| `surface` | 06_Ts_vs_Rn | température de surface vs Rn : toute la période et période choisie (+ relation Ts = f(Rn)) |
| `budgets` | 07_bilans | fermeture du bilan d'énergie, **Rn cumulé (MJ m-2)** sur toute la période et une année : `energie_sans_G_obs/` et `energie_avec_G/` (G_J_ful vs gflx) ; bilan d'eau |
| `day` | 08_jour_LE | LE d'un jour donné vs température de l'air, SW↓ (et VPD) d'entrée |
| `confidence` | 09_confiance | gabarit de provenance/confiance + % de données valides |

Chaque figure est accompagnée de tableaux CSV (métriques, dates, cumuls).

## Rn cumulé : méthode
Rn = SW↓ − SW↑ + LW↓ − LW↑, sur les demi-heures communes obs/CLASSIC. Moyenne **pondérée mois × heure** (corrige le biais
dû aux trous des obs, surtout la nuit/l'hiver), puis cumul = moyenne × durée de la période (s) / 1e6 → **MJ m-2**.
La couverture (part de la série complète représentée) est affichée sur la figure.

## Ajouter / retirer une variable
Dans `cfg.variables` : `Variable("colonne_obs", "variable_classic", "unités", "Nom", "flux" | "other")`.
Si la variable CLASSIC n'est pas dans `cfg.classic_files`, ajouter `"nom": "fichier.nc"`.

## Structure du code
```
run_evaluation.py        ← configuration + lancement
classic_eval/
  config.py              EvalConfig, Period, Variable (+ valeurs par défaut)
  loaders.py             lecture CSV / NetCDF, conversions d'unités, variables dérivées (rsus, rlus, rn)
  prepare.py             alignement obs/sim (natif ou journalier)
  metrics.py             Biais, RMSE, MAE, r, R², NSE, KGE, déphasage, IAV
  style.py               couleurs et sauvegarde des figures
  evaluation.py          moyenne annuelle, année d'exemple, 6 graphiques par variable
  heatmaps.py            heatmaps mensuelles RMSE / R² / biais
  et_partition.py        ET observée vs CLASSIC total / sol / végétation
  surface.py             Ts vs Rn
  budgets.py             bilans d'énergie (Rn cumulé) et d'eau
  day_analysis.py        analyse d'un jour (LE vs forçages)
  temporal.py            cycle diurne, dates de neige, phénologie
  processes.py           albédo vs neige, réponse aux forçages
  snow.py / soil.py      neige ; eau du sol et racines (sorties CLASSIC seules)
  confidence.py          provenance et qualité des obs
  pipeline.py            enchaînement des étapes (chaque sous-étape est isolée)
```
En cas d'erreur dans une sous-étape, elle est signalée et les autres continuent (`EVAL_DEBUG=1` pour le détail).
