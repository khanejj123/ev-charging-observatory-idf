# ⚡ Projet IA S1 — Bornes de recharge en Île-de-France

**PRJ450 · École 89 · Master 1 Data & Intelligence Artificielle**

> Quels sont les départements d'Île-de-France où cofinancer en priorité de nouvelles bornes de recharge publiques en 2027, selon le nombre de points de charge pour les véhicules électriques et l'évolution du parc électrique ?

Observatoire d'aide à la décision : nettoyage de données publiques (Jupyter), indicateurs **séparés** (aucun score composite), estimation expérimentale du parc 2027 (ML) et dashboard Django avec carte, filtres avancés et export.

> **Important :** tout chiffre affiché avec le bandeau orange **MODE DÉMONSTRATION** est fictif. Les résultats livrés dans `resultats/` sont ceux du mode démonstration tant que les fichiers officiels n'ont pas été téléchargés et les notebooks relancés.

## 1. Démarrage sous Windows (VS Code)

1. Installer **Python 3.11+** et **VS Code** (extensions **Python** et **Jupyter**).
2. Ouvrir le dossier `Projet_IA_S1_VSCode_Django/` (celui qui contient `manage.py`).
3. Double-cliquer **`01_INSTALLER_ET_TELECHARGER_WINDOWS.bat`** : crée `.venv/`, installe les bibliothèques, télécharge les données officielles (IRVE, parc SDES, communes INSEE), actualise les contours et **exécute les deux notebooks**.
4. Double-cliquer **`02_DEMARRER_DJANGO_WINDOWS.bat`** puis ouvrir **http://127.0.0.1:8000/**.
5. Plus tard : **`03_ACTUALISER_DONNEES_WINDOWS.bat`** (retélécharge et recalcule) ou **`04_EXECUTER_ANALYSES_WINDOWS.bat`** (recalcule seulement).

macOS / Linux : `bash installer_mac_linux.sh`, puis `source .venv/bin/activate && python manage.py runserver`.

Dans VS Code, on peut aussi ouvrir `01_analyse_bornes_IDF.ipynb` puis `02_ml_parc_ve.ipynb`, choisir le noyau `.venv` et faire **Run All** (dans cet ordre).

### Si le téléchargement automatique échoue

Les sites officiels changent parfois leurs ressources. Le script l'indique ; il suffit alors de :

```powershell
# URL directe trouvée sur la fiche data.gouv.fr / DiDo
.\.venv\Scripts\python.exe telecharger_donnees.py --source parc --url-parc "https://…/fichier.csv"
.\.venv\Scripts\python.exe telecharger_donnees.py --source irve --url-irve "https://…/consolidation.csv"
```

ou de télécharger le CSV à la main, le renommer `irve_france.csv` / `parc_ve_france.csv` et le déposer dans `donnees_brutes/`. Si les en-têtes SDES ne sont pas reconnus, le notebook s'arrête en listant les colonnes : renseigner alors `COLONNES_PARC_IMPOSEES` en haut du notebook 01.

Modes : `PROJET_IA_S1_MODE=auto` (défaut : officiel si les deux CSV existent), `officiel` (refuse les données fictives) ou `demo`. Exemple : `python scripts/executer_notebooks.py --officiel`.

## 2. Organisation du dossier

```text
Projet_IA_S1_VSCode_Django/
├─ 01_analyse_bornes_IDF.ipynb       # nettoyage, indicateurs, 9 graphiques, carte, lectures
├─ 02_ml_parc_ve.ipynb               # ML expérimental : parc VE 2027, backtesting
├─ telecharger_donnees.py            # IRVE + SDES + communes INSEE (manifeste de provenance)
├─ 0x_*.bat, installer_mac_linux.sh  # installation, dashboard, actualisation, exécution
├─ src/
│  ├─ indicateurs.py                 # dictionnaire unique : définition, unité, date, source
│  ├─ pipeline.py                    # règles de nettoyage et de calcul (testées)
│  ├─ ml_parc.py                     # modèles, backtest, métriques, estimation 2027 (testés)
│  ├─ visualisations.py, cartographie.py  # graphiques Plotly et carte Leaflet partagés
├─ donnees_brutes/                   # CSV OFFICIELS téléchargés (non inclus)
├─ donnees_demo/                     # CSV FICTIFS (scripts/generer_donnees_demo.py)
├─ data/geo/idf_departements.geojson # contours IGN 2026 (aussi utilisés pour les surfaces)
├─ resultats/                        # sorties partagées notebooks → Django
│  ├─ indicateurs_departements_idf.csv, dictionnaire_indicateurs.csv
│  ├─ rapport_qualite.json, statut_donnees.json, lecture_resultats.md
│  ├─ parc_ve_departements_annees.csv   # historique utilisé par le ML
│  ├─ ml/                            # métriques, backtest, estimations 2027
│  └─ graphiques/                    # PNG + carte HTML autonome
├─ observatoire/                     # application Django (vues, gabarit, tests)
└─ scripts/                          # exécution des notebooks, tests, carte, démo
```

## 3. Sources

| Donnée | Source | Rôle |
|---|---|---|
| Points de charge | [IRVE consolidé, data.gouv.fr](https://www.data.gouv.fr/datasets/beta-bases-nationales-des-points-de-recharge-pour-vehicules-electriques-en-france-irve) (statique) | points publics, accès, dates de mise en service |
| Parc de véhicules | [SDES, parc de véhicules routiers (DiDo)](https://www.data.gouv.fr/datasets/parc-de-vehicules-routiers) | VP 100 % électriques par commune et par année |
| Population | INSEE, populations légales via [geo.api.gouv.fr](https://geo.api.gouv.fr) | ratios par habitant, contrôle des codes communes |
| Contours | [Admin Express IGN 2026](https://www.data.gouv.fr/datasets/contours-administratifs) (ODbL) | carte et surfaces |

`donnees_brutes/sources_telechargement.json` enregistre l'URL, la date et l'empreinte SHA-256 de chaque fichier. L'identifiant DiDo du parc est **à vérifier à la première exécution**.

## 4. Méthode

**Nettoyage IRVE** (`pipeline.nettoyer_irve`) : une ligne = un point de charge ; `nbre_pdc` n'est jamais additionné ; points à **accès réservé exclus** (`condition_acces`) ; codes communes absents, invalides ou **absents du référentiel INSEE** (ex. code postal saisi) comptés et jamais attribués ; doublons d'identifiant supprimés (mise à jour la plus récente conservée).

**Nettoyage SDES** (`pipeline.nettoyer_parc`) : VP 100 % électriques (hybrides et VUL exclus), formats long ou large (`PARC_2024`…) ; une valeur secrète reste manquante, jamais 0.

**Alignement des dates** : le parc est mesuré au 1er janvier, l'IRVE à la date du téléchargement. Les dates de mise en service permettent de compter les points **en service au 1er janvier** des deux années du parc, d'où l'**évolution des points de charge**. Le ratio points/VE utilise ces dates alignées si au plus 10 % des points n'ont pas de date, sinon l'instantané ; le choix est affiché.

**Indicateurs** (définitions complètes dans le dashboard et `resultats/dictionnaire_indicateurs.csv`) : points publics (instantané et au 1er janvier), évolution des points, parc VE, évolution du parc, variation absolue, points pour N VE, points pour 10 000 habitants, VE pour 1 000 habitants, points pour 100 km². Les volumes seuls favorisent les petits territoires : les ratios par habitant et par km² corrigent cet effet.

**Aide à la décision** : quatre lectures séparées (volume, dynamique, couverture par VE, par habitant). Un département présent dans le top 3 de plusieurs lectures est un **signal à examiner**, pas une décision.

**ML expérimental** (`02_ml_parc_ve.ipynb`) : deux références naïves, régressions linéaire et log-linéaire, Random Forest sur le panel des 8 départements ; backtesting chronologique à origine glissante (aucune donnée future dans l'entraînement), MAE/RMSE/MAPE, intervalle empirique. Si une référence naïve gagne, c'est un résultat honnête à présenter tel quel. Si l'historique est trop court, aucune estimation n'est publiée. L'estimation n'entre dans aucun classement.

## 5. Dashboard

- **Filtres avancés** : départements, critère, ordre (sens de lecture, croissant, décroissant), seuils min/max, **N libre** (entier > 0) et **Réinitialiser**. Ils s'appliquent à la carte (départements hors sélection grisés), aux graphiques, au tableau et à l'**export CSV**, qui contient aussi le mode, les millésimes, les sources et les filtres.
- **Introduction vidéo** plein écran : animation originale générée par `scripts/generer_video_intro.py` (contours IGN réels, lumières décoratives qui ne sont pas des bornes réelles), stockée localement (`observatoire/static/observatoire/video/`), avec bouton Pause et arrêt automatique si l'utilisateur demande de réduire les animations.
- **Carte** Leaflet, ergonomie proche de Google Maps : recherche d'adresse avec autocomplétion (Géoplateforme IGN, sans clé) qui indique les points de charge à moins de 500 m, vignette Plan/Satellite, bouton « Ma position », Ctrl + molette pour zoomer, lien « Itinéraire » sur chaque borne. 10 thèmes de fond sans clé API dans la liste « Thème de la carte » (Plan IGN par défaut, satellite + rues, plan routier, rues OpenStreetMap / OSM France, photos aériennes IGN + rues, gris clair, sombre, relief, pistes cyclables), zoom jusqu'au niveau de la rue ; le choix est mémorisé dans le navigateur. Les 20 000 points sont dessinés sur un seul canvas (seuls les points visibles) pour une carte fluide. Internet requis pour le fond ; contours et indicateurs restent hors ligne. Le site envoie l'origine (`SECURE_REFERRER_POLICY`) exigée par les serveurs de tuiles OSM.
- Sections **Estimation 2027**, **Qualité des données** (compteurs du rapport qualité) et **Dictionnaire** (définition, unité, date, source de chaque indicateur).

## 6. Tests

```powershell
python manage.py check
python manage.py test observatoire          # 28 tests : nettoyage, indicateurs, ML, dashboard, carte
python scripts/test_notebook_local.py       # exécute les 2 notebooks sur données fictives
python scripts/test_cartes.py
```

Les tests couvrent notamment : exclusion de l'accès réservé, codes jamais attribués au hasard, doublons, dates françaises, format SDES large, secret statistique, choix de la base du ratio, invariance du classement quand N change, absence de fuite de données futures dans le backtest, filtres et export.

## 7. Limites

IRVE : instantané (les points fermés avant le téléchargement manquent dans l'historique reconstitué) ; parc localisé à l'adresse d'immatriculation ; recharge privée, puissance, disponibilité et fréquentation non mesurées ; millésimes SDES récents révisables ; aucune causalité entre bornes et achats de véhicules ; aucun calcul de budget.
