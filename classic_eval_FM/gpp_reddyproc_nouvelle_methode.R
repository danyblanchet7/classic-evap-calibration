# Test : retrouver le GPP_DT (Lasslop et al. 2010) du site Juvénile (FM) avec REddyProc.
# Entrée : EVAP2_Juvenile_pour_REddyProc.csv (extrait de EVAP_2.csv).
# NEE_J y est déjà filtré par ustar (la nuit, plus aucune donnée sous u* ~ 0.2 m/s),
# donc on n'estime pas de seuil ustar ici : on comble NEE puis on partitionne.
# Script non exécuté de mon côté (R indisponible) : si une erreur apparaît, copie-la-moi.

library(REddyProc)
packageVersion("REddyProc")   

d <- read.csv("C:/Users/danyblanchet7/Downloads/EVAP2_Juvenile_pour_REddyProc.csv")  ## Séléction des datas nécessaires pour le calcul du GPP et NEE
lat <- 47.28793; lon <- -71.16772   # coordonnées du site Juvénile 

# Horodatage : fin de période, étiquette "GMT" (le fuseau est donné à part, via TimeZoneHour)

stamp <- as.POSIXct(sprintf("%04d-%02d-%02d %02d:%02d", d$Year, d$Month, d$Day, d$Hour, d$Minute),
                    format = "%Y-%m-%d %H:%M", tz = "GMT")
stopifnot(all(diff(as.numeric(stamp)) == 1800))

# REddyProc veut des jours complets ---> j'ajoute l'enregistrement de 00:00 final (NA)
d <- rbind(d, d[nrow(d), ]); d[nrow(d), -(1:5)] <- NA
d$DateTime <- seq(stamp[1], by = 1800, length.out = nrow(d))

run_one <- function(h, tz) {
  E <- data.frame(
    DateTime = d$DateTime,
    NEE  = d$NEE_J,                              # umol m-2 s-1, déjà filtré ustar
    Rg   = d$Rsd_J_ful,                          # W m-2
    Tair = d[[paste0("Ta_", h, "m_J_ful")]] - 273.15,   # K -> degC
    VPD  = d[[paste0("VPD_", h, "m_J_ful")]] / 100      # Pa -> hPa
  )
  EP <- sEddyProc$new("FM-Juv", E, c("NEE", "Rg", "Tair", "VPD"))
  EP$sSetLocationInfo(LatDeg = lat, LongDeg = lon, TimeZoneHour = tz)
  EP$sMDSGapFill("Rg",   FillAll = FALSE, minNWarnRunLength = NA)
  EP$sMDSGapFill("Tair", FillAll = FALSE, minNWarnRunLength = NA)
  EP$sMDSGapFill("VPD",  FillAll = FALSE, minNWarnRunLength = NA)
  EP$sMDSGapFill("NEE",  FillAll = TRUE,  minNWarnRunLength = NA)
  EP$sGLFluxPartition(suffix = "")               # méthode de jour, Lasslop et al. 2010
  res <- EP$sExportResults()
  gcol <- grep("^GPP_DT", names(res), value = TRUE)
  gcol <- gcol[!grepl("_SD|fqc|flag", gcol)][1]
  list(gpp = res[[gcol]], col = gcol)
}

# Grille : hauteur du capteur Tair/VPD x fuseau (-5 = cohérent avec l'horloge du CSV, -4 = valeur de Pierre Erik)
grille <- expand.grid(h = c(3, 6, 11, 15), tz = c(-5, -4))
out <- list()
for (i in seq_len(nrow(grille))) {
  r  <- run_one(grille$h[i], grille$tz[i])
  ok <- is.finite(r$gpp) & is.finite(d$GPP_DT_J_gf2)
  out[[i]] <- data.frame(
    h = grille$h[i], tz = grille$tz[i], colonne = r$col, n = sum(ok),
    R2    = cor(r$gpp[ok], d$GPP_DT_J_gf2[ok])^2,
    biais = mean(r$gpp[ok] - d$GPP_DT_J_gf2[ok]),
    RMSE  = sqrt(mean((r$gpp[ok] - d$GPP_DT_J_gf2[ok])^2)),
    maxdiff = max(abs(r$gpp[ok] - d$GPP_DT_J_gf2[ok])))
  print(out[[i]])
}
resultats <- do.call(rbind, out)
print(resultats[order(-resultats$R2), ])   # la meilleure combinaison devrait avoir R2 ~ 1 et RMSE ~ 0
