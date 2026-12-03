# Diagnostic du flux de chaleur dans le sol (`GFLX`) dans CLASSIC

**État du diagnostic au 3 décembre 2026**

## 1. Objet du diagnostic

Le problème suivi ici concerne la variable `GFLX` dans les sorties
CLASSIC de la simulation à La Romaine.

La variable NetCDF est décrite comme :

-   **Nom de sortie :** `gflx`
-   **Nom dans le code :** `gflx_hh`
-   **Description NetCDF :** `Heat conduction between soil layers`
-   **Unité :** `W m-2`
-   **Fichier examiné :** `gflx_halfhourly.nc`

L'objectif est de comprendre pourquoi la variable `GFLX` est presque
entièrement manquante dans le fichier de sortie, alors que d'autres flux
sont bien présents.

> **Périmètre :** ce document porte uniquement sur le diagnostic de
> `GFLX`. Les anomalies de GPP évoquées dans les graphiques précédents
> provenaient d'une ancienne simulation incorrecte et ne font pas partie
> de ce diagnostic.

## 2. Constat dans le fichier NetCDF

Le fichier `gflx_halfhourly.nc` contient :

-   **700 800 pas de temps** ;
-   une période allant du **1er janvier 1984 au 31 décembre 2023** ;
-   un pas de temps de **30 minutes** ;
-   une variable `gflx(time, lat, lon)` ;
-   une valeur de remplissage `_FillValue = 1e38`.

### Nombre de valeurs valides

  Variable      Valeurs valides
  ---------- ------------------
  `gflx`       **20 / 700 800**
  `hfss`                 83 434
  `hfls`                 83 410
  `ts`                   83 359
  `rsds`                 83 394

Pour `gflx`, les **20 seules valeurs valides** se trouvent aux indices 0
à 19, soit du **1er janvier 1984 à 00:00 jusqu'à 09:30**. Les 700 780
autres valeurs sont manquantes (`_FillValue`).

Les autres variables citées ont donc des dizaines de milliers de valeurs
valides dans le même fichier. Le problème ne semble pas correspondre à
une absence générale d'écriture de toutes les sorties ou à une
simulation entièrement arrêtée après les dix premières heures.

## 3. Chaîne de traitement retracée dans le code

Les éléments suivants ont été retrouvés dans le code source.

``` text
waterBudgetDriver.f90
        |
        | calcul amont à examiner : GFLUX
        v
     GFLXGAT
        |
        | transfert dans mainCore.F90
        v
     GFLXROT
        |
        | agrégation par fraction de surface
        v
     GFLXROW
        |
        | écriture de la sortie
        v
  gflx_halfhourly.nc
```

### 3.1 Initialisation de `GFLXGAT`

Dans `classStateVars.f90` :

-   `GFLXGAT` est initialisé à zéro à la ligne **1183**.

Dans `mainCore.F90` :

-   `GFLXGAT` est transmis à `waterBudgetDriver` à la ligne **1310**.

**Point important :** l'initialisation à zéro est établie, mais elle ne
permet pas à elle seule de conclure que la variable reste à zéro. Il
faut vérifier que `waterBudgetDriver` lui attribue ensuite des valeurs à
chaque pas de temps.

### 3.2 Transfert vers `GFLXROT`

Dans `mainCore.F90`, ligne **2579** :

``` fortran
GFLXROT(ILMOS,JLMOS,L) = GFLXGAT(K,L)
```

Cette affectation transmet les valeurs de `GFLXGAT` vers `GFLXROT`.

### 3.3 Agrégation dans `GFLXROW`

Dans `classStateVars.f90` :

-   `GFLXROW` est déclaré à la ligne **726** ;
-   `GFLXROW` est initialisé à zéro à la ligne **1290**.

Dans `prepareOutputs.f90`, ligne **329**, l'agrégation utilise :

``` fortran
GFLXROW(I,:) = GFLXROW(I,:) + GFLXROT(I,M,J) * FAREROT(I,M)
```

La valeur de sortie est donc construite à partir de `GFLXROT`, pondéré
par `FAREROT`.

### 3.4 Écriture de la sortie

Dans `prepareOutputs.f90` :

-   la sortie sur grille utilise `GFLXROW` à la ligne **427** ;
-   une sortie à l'échelle des tuiles utilise également `GFLXROT` à la
    ligne **499**.

Dans `outputManager.f90`, la routine `writeOutput1D` se trouve aux
lignes **781--847**. L'examen réalisé indique qu'elle transmet
directement les données reçues à la routine NetCDF (`ncPutVar`).

À ce stade, aucun calcul physique propre à `GFLX` n'a été identifié dans
`writeOutput1D`. La priorité est donc de vérifier les valeurs calculées
et transmises en amont de l'écriture.

## 4. Diagnostic provisoire

### Ce qui est établi

1.  Le fichier NetCDF contient 700 800 pas de temps, mais seulement 20
    valeurs valides pour `gflx`.
2.  Ces 20 valeurs correspondent exclusivement aux dix premières heures
    de la simulation.
3.  D'autres variables (`hfss`, `hfls`, `ts`, `rsds`) contiennent
    chacune environ 83 000 valeurs valides.
4.  `GFLXGAT` est initialisé à zéro, puis transmis à
    `waterBudgetDriver`.
5.  `GFLXGAT` est transféré vers `GFLXROT` dans `mainCore.F90`.
6.  `GFLXROT` est agrégé dans `GFLXROW` avec le poids `FAREROT`.
7.  `GFLXROW` est ensuite fourni à la routine d'écriture NetCDF.
8.  La routine `writeOutput1D` semble écrire les données qui lui sont
    fournies, sans recalcul spécifique de `GFLX`.

### Ce qui n'est pas encore établi

-   Est-ce que `waterBudgetDriver` calcule effectivement `GFLUX` à
    chaque pas de temps ?
-   Est-ce que le résultat de ce calcul est bien transféré dans
    `GFLXGAT` à chaque appel ?
-   Existe-t-il des conditions (`if`, branches, options ou masques) qui
    empêchent cette affectation après les premiers pas de temps ?
-   Les dimensions et indices utilisés pour `GFLUX`, `GFLXGAT` et
    `GFLXROT` sont-ils cohérents ?
-   `GFLXROW` est-il correctement réinitialisé et agrégé à chaque pas de
    temps de sortie ?
-   Le problème apparaît-il déjà dans les variables intermédiaires,
    avant l'écriture NetCDF ?
-   Pourquoi les premières 20 valeurs sont-elles présentes, puis les
    suivantes manquantes ?

**Conclusion provisoire :** le diagnostic n'a pas encore démontré que le
problème vient de la routine d'écriture NetCDF. La piste prioritaire est
le calcul de `GFLUX` dans `waterBudgetDriver.f90`, puis son transfert
vers `GFLXGAT`. Il faut suivre la valeur de la variable à chaque étape
avant de conclure.

## 5. Prochaines vérifications

### Étape 1 --- Examiner le calcul physique de `GFLUX`

Dans le dépôt `~/CLASSIC` :

``` bash
cd ~/CLASSIC

grep -Rni "GFLUX" src/
sed -n '1080,1135p' src/driver/waterBudgetDriver.f90
```

Les lignes autour de **1109--1110** de `waterBudgetDriver.f90` ont été
identifiées comme une zone à examiner. Il faut lire le contexte complet
pour comprendre :

-   où `GFLUX` est calculé ;
-   quelles variables entrent dans son calcul ;
-   dans quelles conditions le calcul est exécuté ;
-   si toutes les branches attribuent une valeur à `GFLUX`.

Vérifier également toutes les occurrences de `GFLXGAT` :

``` bash
grep -Rni "GFLXGAT" src/
```

Le but est de localiser l'affectation effective de `GFLXGAT` à partir de
`GFLUX` et de vérifier qu'elle est exécutée à chaque pas de temps.

### Étape 2 --- Suivre la valeur dans `mainCore.F90`

Vérifier l'appel à `waterBudgetDriver` autour de la ligne 1310 et
l'affectation à `GFLXROT` autour de la ligne 2579.

Il faudra confirmer que les indices `K`, `L`, `ILMOS`, `JLMOS` et `M`
correspondent bien aux dimensions attendues et que les valeurs ne
deviennent pas manquantes lors du transfert.

### Étape 3 --- Vérifier l'agrégation de `GFLXROW`

Examiner le contexte complet autour de la ligne 329 de
`prepareOutputs.f90`, notamment :

-   l'initialisation ou la remise à zéro de `GFLXROW` avant
    l'accumulation ;
-   les boucles sur les tuiles ;
-   les valeurs de `FAREROT` ;
-   les indices utilisés dans l'accumulation ;
-   le moment où `GFLXROW` est envoyé à la routine d'écriture.

### Étape 4 --- Localiser précisément l'apparition des valeurs manquantes

L'idéal est de contrôler, sur les premiers pas de temps puis après les
dix premières heures, les valeurs de :

1.  `GFLUX` dans `waterBudgetDriver` ;
2.  `GFLXGAT` à la sortie de `waterBudgetDriver` ;
3.  `GFLXROT` après son affectation dans `mainCore.F90` ;
4.  `GFLXROW` après agrégation dans `prepareOutputs.f90` ;
5.  `gflx` dans le fichier NetCDF.

Cela permettra de déterminer à quelle étape les valeurs cessent d'être
valides.

## 6. Fichiers et lignes à garder sous la main

  ---------------------------------------------------------------------------------------
  Fichier                                             Lignes / zone Élément à suivre
  ------------------------------------ ---------------------------- ---------------------
  `src/driver/waterBudgetDriver.f90`           autour de 1109--1110 Calcul de `GFLUX` et
                                                                    transfert vers
                                                                    `GFLXGAT`

  `src/base/mainCore.F90`                                      1310 Appel à
                                                                    `waterBudgetDriver`

  `src/base/mainCore.F90`                                      2579 Transfert `GFLXGAT` →
                                                                    `GFLXROT`

  `src/driver/classStateVars.f90`                   726, 1183, 1290 Déclarations et
                                                                    initialisations de
                                                                    `GFLXROW` et
                                                                    `GFLXGAT`

  `src/driver/prepareOutputs.f90`                               329 Agrégation de
                                                                    `GFLXROW`

  `src/driver/prepareOutputs.f90`                          427, 499 Écriture des sorties
                                                                    grille et tuiles

  `src/driver/outputManager.f90`                           781--847 `writeOutput1D` et
                                                                    écriture NetCDF
  ---------------------------------------------------------------------------------------

*Les chemins et numéros de lignes sont ceux relevés pendant l'inspection
du dépôt ; ils pourront évoluer si le code est modifié.*

------------------------------------------------------------------------

## 7. Hypothèse de travail actuelle

La priorité est de vérifier si `GFLUX` est correctement calculé et si sa
valeur est bien affectée à `GFLXGAT` à chaque pas de temps.

Si `GFLXGAT` est déjà manquant ou nul après les premières heures, le
problème se situe en amont de `mainCore.F90` et de l'écriture NetCDF.

Si `GFLXGAT` reste valide mais que `GFLXROT` ou `GFLXROW` devient
manquant, le problème se situe dans le transfert ou l'agrégation.

Si `GFLXROW` reste valide jusqu'à l'écriture mais que le fichier
contient des valeurs manquantes, il faudra alors reprendre l'analyse de
la chaîne d'écriture NetCDF.

**Aucune modification du code ou des paramètres physiques n'est
justifiée avant d'avoir localisé précisément l'étape où les valeurs de
`GFLX` disparaissent.**
