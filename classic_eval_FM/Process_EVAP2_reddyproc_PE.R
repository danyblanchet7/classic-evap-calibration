#Script to process EVAP2 data with the REddyproc package. 

#This script takes the data from the Prepare_EVAP_data.m pipeline, right before
#the gap-filling step. It then proceeds to apply ustar filtering to NEE time 
#series, then gap-fills NEE, LE, H, and storage terms.  

#Reference Wutzler T, Lucas-Moffat A, Migliavacca M, Knauer J, Sickel K, Sigut, 
#Menzer O & Reichstein M (2018) Basic and extensible post-processing of eddy 
#covariance flux data with REddyProc. Biogeosciences, Copernicus, 15, 
#doi: 10.5194/bg-15-5015-2018

#Package help pages:
#help('REddyProc-package')
#vignette('useCase')

#Setting working directory
setwd("C:/Users/PEISA/Documents/R/EVAP")

#==============Installing necessary package and function==============#

library(REddyProc)
library(dplyr)

# Import Data -------------------------------------------------------------
fileName_J <- "C:/Users/PEISA/Documents/R/EVAP/Data_EVAP2_Juvenile_for_REddyproc.txt"
fileName_S <- "C:/Users/PEISA/Documents/R/EVAP/Data_EVAP2_Sapling_for_REddyproc.txt"
fileName_R <- "C:/Users/PEISA/Documents/R/EVAP/Data_EVAP2_Regeneration_for_REddyproc.txt"
fileName_N <- "C:/Users/PEISA/Documents/R/EVAP/Data_EVAP2_Neige_for_REddyproc.txt"

EddyData_J <- fLoadTXTIntoDataframe(fileName_J)
EddyData_S <- fLoadTXTIntoDataframe(fileName_S)
EddyData_R <- fLoadTXTIntoDataframe(fileName_R)
EddyData_N <- fLoadTXTIntoDataframe(fileName_N)

# Filter long runs with same values
EddyData_J <- filterLongRuns(EddyData_J, c("NEE",
                                           "co2flux_J",
                                           "err_co2flux_J",
                                           "co2strg_J",
                                           "H_J",
                                           "H_J_gf1",
                                           "err_H_J",
                                           "LE_J",
                                           "LE_J_gf1",
                                           "err_LE_J"))
EddyData_S <- filterLongRuns(EddyData_S, c("NEE",
                                           "co2flux_S",
                                           "err_co2flux_S",
                                           "co2strg_S", 
                                           "H_S",
                                           "H_S_gf1",
                                           "err_H_S",
                                           "LE_S",
                                           "LE_S_gf1",
                                           "err_LE_S"))
EddyData_R <- filterLongRuns(EddyData_R, c("NEE",
                                           "co2flux_R",
                                           "err_co2flux_R",
                                           "co2strg_R", 
                                           "H_R",
                                           "H_R_gf1",
                                           "err_H_R",
                                           "LE_R",
                                           "LE_R_gf1",
                                           "err_LE_R"))
EddyData_N <- filterLongRuns(EddyData_N, c("NEE",
                                           "co2flux_N",
                                           "err_co2flux_N",
                                           "co2strg_N", 
                                           "H_N",
                                           "H_N_gf1",
                                           "err_H_N",
                                           "LE_N",
                                           "LE_N_gf1",
                                           "err_LE_N"))

# Add time stamp in POSIX time format
EddyDataWithPosix_J <- fConvertTimeToPosix(
  EddyData_J, 'YDH',Year = 'Year',Day = 'DoY', Hour = 'Hour')
EddyDataWithPosix_S <- fConvertTimeToPosix(
  EddyData_S, 'YDH',Year = 'Year',Day = 'DoY', Hour = 'Hour')
EddyDataWithPosix_R <- fConvertTimeToPosix(
  EddyData_R, 'YDH',Year = 'Year',Day = 'DoY', Hour = 'Hour')
EddyDataWithPosix_N <- fConvertTimeToPosix(
  EddyData_N, 'YDH',Year = 'Year',Day = 'DoY', Hour = 'Hour')

rm(fileName_J,fileName_S,fileName_R,fileName_N)
rm(EddyData_J,EddyData_S,EddyData_R,EddyData_N)

# Set EProc class ---------------------------------------------------------

#Initializing R5 reference class
Variables_J <- c("co2flux_J",
                 "err_co2flux_J",
                 "co2strg_J",
                 "NEE",
                 "H_J",
                 "H_J_gf1",
                 "err_H_J",
                 "LE_J",
                 "LE_J_gf1",
                 "err_LE_J",
                 "Rg",
                 "Rn_J_ful",
                 "Tair",
                 "VPD",
                 "Ustar")

Variables_S <- c("co2flux_S",
                 "err_co2flux_S",
                 "co2strg_S",
                 "NEE",
                 "H_S",
                 "H_S_gf1",
                 "err_H_S",
                 "LE_S",
                 "LE_S_gf1",
                 "err_LE_S",
                 "Rg",
                 "Rn_S_ful",
                 "Tair",
                 "VPD",
                 "Ustar")

Variables_R <- c("co2flux_R",
                 "err_co2flux_R",
                 "co2strg_R",
                 "NEE",
                 "H_R",
                 "H_R_gf1",
                 "err_H_R",
                 "LE_R",
                 "LE_R_gf1",
                 "err_LE_R",
                 "Rg",
                 "Rn_R_ful",
                 "Tair",
                 "VPD",
                 "Ustar")

Variables_N <- c("co2flux_N",
                 "err_co2flux_N",
                 "co2strg_N",
                 "NEE",
                 "H_N",
                 "H_N_gf1",
                 "err_H_N",
                 "LE_N",
                 "LE_N_gf1",
                 "err_LE_N",
                 "Rg",
                 "Rn_N_ful",
                 "Tair",
                 "VPD",
                 "Ustar")

EProc_J <- sEddyProc$new(
  'FM-Juv', EddyDataWithPosix_J, Variables_J)

EProc_S <- sEddyProc$new(
  'FM-Sap', EddyDataWithPosix_S, Variables_S)

EProc_R <- sEddyProc$new(
  'FM-Reg', EddyDataWithPosix_R, Variables_R)

EProc_N <- sEddyProc$new(
  'FM-Nei', EddyDataWithPosix_N, Variables_N)

EProc_J$sSetLocationInfo(LatDeg = 47.28793, LongDeg = -71.16772, TimeZoneHour = -4)
EProc_S$sSetLocationInfo(LatDeg = 47.28479, LongDeg = -71.15144, TimeZoneHour = -4)
EProc_R$sSetLocationInfo(LatDeg = 47.26727, LongDeg = -71.17512, TimeZoneHour = -4)
EProc_N$sSetLocationInfo(LatDeg = 47.32254, LongDeg = -71.15121, TimeZoneHour = -4)

# Plot initial footprints -------------------------------------------------

# for(i in 1:length(Variables_J))
# {
#   EProc_J$sPlotFingerprint(Var = Variables_J[i],
#                          Dir = paste("Fingerprints_EVAP2/"))
# }
# 
# for(i in 1:length(Variables_S))
# {
#   EProc_S$sPlotFingerprint(Var = Variables_S[i],
#                            Dir = paste("Fingerprints_EVAP2/"))
# }
# 
# for(i in 1:length(Variables_R))
# {
#   EProc_R$sPlotFingerprint(Var = Variables_R[i],
#                            Dir = paste("Fingerprints_EVAP2/"))
# }
# 
# for(i in 1:length(Variables_N))
# {
#   EProc_N$sPlotFingerprint(Var = Variables_N[i],
#                            Dir = paste("Fingerprints_EVAP2/"))
# }

# UStar Filtering ---------------------------------------------------------

EProc_J$sEstimateUstarScenarios(
  nSample = 100L, 
  probs = c(0.05, 0.5, 0.95))

EProc_S$sEstimateUstarScenarios(
  nSample = 100L, 
  probs = c(0.05, 0.5, 0.95))

EProc_R$sEstimateUstarScenarios(
  nSample = 100L, 
  probs = c(0.05, 0.5, 0.95))

EProc_N$sEstimateUstarScenarios(
  nSample = 100L, 
  probs = c(0.05, 0.5, 0.95))

ustar_th_J <- EProc_J$sGetEstimatedUstarThresholdDistribution()
ustar_th_S <- EProc_S$sGetEstimatedUstarThresholdDistribution()
ustar_th_R <- EProc_R$sGetEstimatedUstarThresholdDistribution()
ustar_th_N <- EProc_N$sGetEstimatedUstarThresholdDistribution()

EProc_J$useSeaonsalUStarThresholds()
EProc_S$useSeaonsalUStarThresholds()
EProc_R$useSeaonsalUStarThresholds()
EProc_N$useSeaonsalUStarThresholds()

# Gap-filling including UStar filtering -----------------------------------

# Gap-fill NEE and co2flux with ustar filtering
EProc_J$sMDSGapFillUStarScens('NEE')
EProc_J$sMDSGapFillUStarScens('co2flux_J')
EProc_J$sMDSGapFillUStarScens('err_co2flux_J')

EProc_S$sMDSGapFillUStarScens('NEE')
EProc_S$sMDSGapFillUStarScens('co2flux_S')
EProc_S$sMDSGapFillUStarScens('err_co2flux_S')

EProc_R$sMDSGapFillUStarScens('NEE')
EProc_R$sMDSGapFillUStarScens('co2flux_R')
EProc_R$sMDSGapFillUStarScens('err_co2flux_R')

EProc_N$sMDSGapFillUStarScens('NEE')
EProc_N$sMDSGapFillUStarScens('co2flux_N')
EProc_N$sMDSGapFillUStarScens('err_co2flux_N')

# Plot gap-filled footprints NEE and co2flux -----------------------------------------------------------

# EProc_J$sPlotFingerprint(Var = 'NEE_uStar_f',
#                         Dir = paste("Fingerprints_EVAP2/"))
# EProc_J$sPlotFingerprint(Var = 'co2flux_J_uStar_f',
#                         Dir = paste("Fingerprints_EVAP2/"))
# EProc_J$sPlotFingerprint(Var = 'err_co2flux_J_uStar_f',
#                         Dir = paste("Fingerprints_EVAP2/"))
# 
# EProc_S$sPlotFingerprint(Var = 'NEE_uStar_f',
#                         Dir = paste("Fingerprints_EVAP2/"))
# EProc_S$sPlotFingerprint(Var = 'co2flux_S_uStar_f',
#                         Dir = paste("Fingerprints_EVAP2/"))
# EProc_S$sPlotFingerprint(Var = 'err_co2flux_S_uStar_f',
#                         Dir = paste("Fingerprints_EVAP2/"))
# 
# EProc_R$sPlotFingerprint(Var = 'NEE_uStar_f',
#                         Dir = paste("Fingerprints_EVAP2/"))
# EProc_R$sPlotFingerprint(Var = 'co2flux_R_uStar_f',
#                         Dir = paste("Fingerprints_EVAP2/"))
# EProc_R$sPlotFingerprint(Var = 'err_co2flux_R_uStar_f',
#                         Dir = paste("Fingerprints_EVAP2/"))
# 
# EProc_N$sPlotFingerprint(Var = 'NEE_uStar_f',
#                         Dir = paste("Fingerprints_EVAP2/"))
# EProc_N$sPlotFingerprint(Var = 'co2flux_N_uStar_f',
#                         Dir = paste("Fingerprints_EVAP2/"))
# EProc_N$sPlotFingerprint(Var = 'err_co2flux_N_uStar_f',
#                         Dir = paste("Fingerprints_EVAP2/"))

# Gap-filling without Ustar filtering -------------------------------------

Variablestgf_J <- c("co2strg_J",
                 "H_J",
                 "H_J_gf1",
                 "err_H_J",
                 "LE_J",
                 "LE_J_gf1",
                 "err_LE_J")

Variablestgf_S <- c("co2strg_S",
                 "H_S",
                 "H_S_gf1",
                 "err_H_S",
                 "LE_S",
                 "LE_S_gf1",
                 "err_LE_S")

Variablestgf_R <- c("co2strg_R",
                    "H_R",
                    "H_R_gf1",
                    "err_H_R",
                    "LE_R",
                    "LE_R_gf1",
                    "err_LE_R")

Variablestgf_N <- c("co2strg_N",
                    "H_N",
                    "H_N_gf1",
                    "err_H_N",
                    "LE_N",
                    "LE_N_gf1",
                    "err_LE_N")

for(i in 1:length(Variablestgf_J))
{
  EProc_J$sMDSGapFill(Var = Variablestgf_J[i],
                    V1 = "Rn_J_ful",
                    V2 = "VPD",
                    V3 = "Tair")
}

for(i in 1:length(Variablestgf_S))
{
  EProc_S$sMDSGapFill(Var = Variablestgf_S[i],
                      V1 = "Rn_S_ful",
                      V2 = "VPD",
                      V3 = "Tair")
}

for(i in 1:length(Variablestgf_R))
{
  EProc_R$sMDSGapFill(Var = Variablestgf_R[i],
                      V1 = "Rn_R_ful",
                      V2 = "VPD",
                      V3 = "Tair")
}

for(i in 1:length(Variablestgf_N))
{
  EProc_N$sMDSGapFill(Var = Variablestgf_N[i],
                      V1 = "Rn_N_ful",
                      V2 = "VPD",
                      V3 = "Tair")
}

# Plot gap-filled footprints -------------------------------------------------

# for(i in 1:length(Variablestgf_J))
# {
#   EProc_J$sPlotFingerprint(Var = paste(Variablestgf_J[i],"_f", sep=""),
#                          Dir = paste("Fingerprints_EVAP2/"))
# }
# 
# for(i in 1:length(Variablestgf_S))
# {
#   EProc_S$sPlotFingerprint(Var = paste(Variablestgf_S[i],"_f", sep=""),
#                            Dir = paste("Fingerprints_EVAP2/"))
# }
# 
# for(i in 1:length(Variablestgf_R))
# {
#   EProc_R$sPlotFingerprint(Var = paste(Variablestgf_R[i],"_f", sep=""),
#                            Dir = paste("Fingerprints_EVAP2/"))
# }
# 
# for(i in 1:length(Variablestgf_N))
# {
#   EProc_N$sPlotFingerprint(Var = paste(Variablestgf_N[i],"_f", sep=""),
#                            Dir = paste("Fingerprints_EVAP2/"))
# }

# NEE partitioning --------------------------------------------------------

# Rg, Tair, and VPD need to be filled first.
EProc_J$sMDSGapFill('Rg', FillAll = FALSE, minNWarnRunLength = NA)
EProc_J$sMDSGapFill('Tair', FillAll = FALSE, minNWarnRunLength = NA)
EProc_J$sMDSGapFill('VPD', FillAll = FALSE, minNWarnRunLength = NA)

EProc_S$sMDSGapFill('Rg', FillAll = FALSE, minNWarnRunLength = NA)
EProc_S$sMDSGapFill('Tair', FillAll = FALSE, minNWarnRunLength = NA)
EProc_S$sMDSGapFill('VPD', FillAll = FALSE, minNWarnRunLength = NA)

EProc_R$sMDSGapFill('Rg', FillAll = FALSE, minNWarnRunLength = NA)
EProc_R$sMDSGapFill('Tair', FillAll = FALSE, minNWarnRunLength = NA)
EProc_R$sMDSGapFill('VPD', FillAll = FALSE, minNWarnRunLength = NA)

EProc_N$sMDSGapFill('Rg', FillAll = FALSE, minNWarnRunLength = NA)
EProc_N$sMDSGapFill('Tair', FillAll = FALSE, minNWarnRunLength = NA)
EProc_N$sMDSGapFill('VPD', FillAll = FALSE, minNWarnRunLength = NA)

# Partition with nighttime method (Reichstein et al. 2005 Global Change Biology)
EProc_J$sMRFluxPartitionUStarScens()
EProc_S$sMRFluxPartitionUStarScens()
EProc_R$sMRFluxPartitionUStarScens()
EProc_N$sMRFluxPartitionUStarScens()

# Partition with daytime method (Lasslop et al. 2010 Global Change Biology)
EProc_J$sGLFluxPartitionUStarScens()
EProc_S$sGLFluxPartitionUStarScens()
EProc_R$sGLFluxPartitionUStarScens()
EProc_N$sGLFluxPartitionUStarScens()

# Saving results ----------------------------------------------------------

#Saving results that are stored in the reference class into an object
EddyDataGF_J <- EProc_J$sExportResults()
EddyDataGF_S <- EProc_S$sExportResults()
EddyDataGF_R <- EProc_R$sExportResults()
EddyDataGF_N <- EProc_N$sExportResults()

#Exporting results as a .csv file
fWriteDataframeToFile(EddyDataGF_J, "Data_EVAP2_Juvenile_for_REddyproc_GF.txt", 
                      Dir = "C:/Users/PEISA/Documents/R/EVAP/")
fWriteDataframeToFile(EddyDataGF_S, "Data_EVAP2_Sapling_for_REddyproc_GF.txt", 
                      Dir = "C:/Users/PEISA/Documents/R/EVAP/")
fWriteDataframeToFile(EddyDataGF_R, "Data_EVAP2_Regeneration_for_REddyproc_GF.txt", 
                      Dir = "C:/Users/PEISA/Documents/R/EVAP/")
fWriteDataframeToFile(EddyDataGF_N, "Data_EVAP2_Neige_for_REddyproc_GF.txt", 
                      Dir = "C:/Users/PEISA/Documents/R/EVAP/")