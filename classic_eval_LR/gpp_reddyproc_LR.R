# =============================================================================
# GPP (partition diurne de Lasslop et al. 2010) avec REddyProc
# Site : Riviére Bernard
#
# Ajoute au fichier Bernard_spruce_moss.csv les colonnes : GPP_DT, Reco_DT, NEE_f, NEE_fqc, GPP_DT_ok
# Unités : µmol CO2 m-2 s-1  
# =============================================================================
library(REddyProc)
library(readr)


file_in  <- "Bernard_spruce_moss.csv"
file_out <- "Bernard_spruce_moss_GPP.csv"


LAT  <- 50.9021
LON  <- -63.405
TZ_H <- -5          # décalage de l'horodatage par rapport à UTC (heure standard,
                    # sans heure d'été). 

# REddyProc attend l'heure de FIN de période (1er enregistrement = 00:30) si les horodatages de ton fichier sont des débuts de période, mettre TRUE.
TS_DEBUT_PERIODE <- FALSE
# -----------------------------------------------------------------------------

# 1) Lecture --------------------------------------------------------------
raw <- read_csv(file_in, guess_max = 200000, show_col_types = FALSE,
                col_types = cols(timestamp = col_character(), .default = col_guess()))
raw$.row <- seq_len(nrow(raw))

ts_all <- as.POSIXct(raw$timestamp, format = "%Y-%m-%d %H:%M:%S", tz = "GMT")
# (REddyProc travaille avec l'heure locale standard étiquetée "GMT")
if (TS_DEBUT_PERIODE) ts_all <- ts_all + 30 * 60

# REddyProc exige des journées complètes : 1er enregistrement à 00:30, dernier à 00:00.
# (les lignes retirées gardent simplement des NA dans les nouvelles colonnes)
hm    <- format(ts_all, "%H:%M")
first <- which(hm == "00:30")[1]
last  <- tail(which(hm == "00:00"), 1)
sel   <- first:last
rawS  <- raw[sel, ]
ts    <- ts_all[sel]

# 2) Variables d'entrée REddyProc ----------------------------------------------
# NEE = flux turbulent + stockage.  CO2_flux est déjà filtré u* / qualité
# (friction_vel_thresholds) dans ce fichier : pas de refiltre.
# CO2_strg_gf_mds = stockage gap-filled (identique à CO2_strg là où mesuré).
Eddy <- data.frame(
  DateTime = ts,
  NEE   = rawS$CO2_flux + rawS$CO2_strg_gf_mds,   # µmol m-2 s-1
  Rg    = pmax(rawS$rad_shortwave_down_CNR4, 0),  # W m-2 (petits négatifs -> 0)
  Tair  = rawS$air_temp_HMP45C,                   # °C
  VPD   = rawS$air_vpd / 100,                     # Pa -> hPa
  Ustar = rawS$friction_velocity                  # m s-1
)

# Mêmes protections que le script de Pierre Erik : retirer les longues
# séquences de valeurs identiques (capteur figé)
Eddy <- filterLongRuns(Eddy, "NEE")

# 3) Objet REddyProc -------------------------------------------------------------
EProc <- sEddyProc$new("Bernard", Eddy, c("NEE", "Rg", "Tair", "VPD", "Ustar"))
EProc$sSetLocationInfo(LatDeg = LAT, LongDeg = LON, TimeZoneHour = TZ_H)

# 4) Gap-filling (MDS) ------------------------------------------------------------
# Rg, Tair, VPD doivent être complets avant la partition
EProc$sMDSGapFill("Rg",   FillAll = FALSE, minNWarnRunLength = NA)
EProc$sMDSGapFill("Tair", FillAll = FALSE, minNWarnRunLength = NA)
EProc$sMDSGapFill("VPD",  FillAll = FALSE, minNWarnRunLength = NA)
EProc$sMDSGapFill("NEE")                    # -> NEE_f, NEE_fqc, NEE_fsd

# 5) Partition diurne (Lasslop et al. 2010) ---------------------------------------
EProc$sGLFluxPartition(suffix = "", isVerbose = FALSE)   # -> GPP_DT, Reco_DT, ...

# 6) Export : ajout des colonnes au fichier d'origine ------------------------------
res <- EProc$sExportResults()                 # résultats (même ordre que les données)
dat <- EProc$sExportData()                    # contient les dates (sDateTime)
# alignement par date
idx <- match(as.numeric(ts_all), as.numeric(dat$DateTime))
if (anyNA(idx)) warning("Des horodatages du fichier n'ont pas été retrouvés dans REddyProc")
out <- raw
out$GPP_DT  <- res$GPP_DT[idx]
out$Reco_DT <- res$Reco_DT[idx]
out$NEE_f   <- res$NEE_f[idx]
out$NEE_fqc <- res$NEE_fqc[idx]
# 1 = NEE disponible ou comblé par MDS ; 0 = long trou NEE non comblé : le GPP/Reco
# y sont extrapolés à partir des fenêtres voisines -> à utiliser avec prudence
out$GPP_DT_ok <- as.integer(!is.na(out$NEE_f))
out$.row <- NULL
write_csv(out, file_out, na = "")
cat("Fichier écrit :", file_out, "\n")

# Contrôle rapide
cat(sprintf("GPP moyen (µmol m-2 s-1) = %.2f ; somme annuelle moyenne = %.0f gC m-2 an-1\n",
            mean(out$GPP_DT, na.rm = TRUE),
            mean(out$GPP_DT, na.rm = TRUE) * 12e-6 * 365.25 * 86400))