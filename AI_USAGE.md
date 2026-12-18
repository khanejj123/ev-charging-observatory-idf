# Déclaration d'utilisation de l'IA générative

Ce projet (architecture VS Code/Jupyter/Django, script de téléchargement, notebook amendé, carte et dashboard de démonstration) a été élaboré avec l'assistance de ChatGPT / OpenAI (novembre 2026).

## Ce qui a été assisté
- Proposition d'architecture, code Python, intégration Django et Plotly.
- Remplacement du fond vert de la carte par un plan routier Leaflet / OpenStreetMap, intégration des contours départementaux officiels 2026, export HTML autonome et vérifications sur navigateur. Les données des indicateurs n'ont pas été remplacées par des valeurs inventées ; le mode de démonstration reste signalé.
- Rédaction de la documentation et des tests.
- Mise en page du bandeau d'accueil et intégration de l'animation de recharge à Paris fournie par l'utilisateur, avec commandes de lecture et respect des préférences de réduction des animations. Le GIF est conservé à l'identique ; l'image fixe est extraite de sa première frame.
- Jeux de démonstration **fictifs** issus du prototype de test ; en aucun cas des constats sur les départements.

## Assistance Claude (Anthropic), novembre 2026
- Relecture critique du projet, puis refonte : modules `src/pipeline.py`, `src/indicateurs.py`, `src/ml_parc.py`, notebooks 01 et 02 réécrits autour de ces modules.
- Ajouts : filtre d'accès public, référentiel communal INSEE, alignement des dates IRVE/SDES, évolution des points de charge, ratios par habitant et par km², filtres avancés et export filtré du dashboard, sections qualité/dictionnaire/ML, module ML avec backtesting, script d'exécution des notebooks, régénération des données fictives, tests (28).
- Aucune donnée officielle n'a été téléchargée ni vérifiée par l'assistant (accès réseau indisponible) : les résultats livrés sont ceux du mode démonstration.

- Nouveau style du dashboard (barre de navigation, introduction vidéo plein écran) ; la vidéo est une animation originale générée par script, sans contenu tiers.

## À faire par les étudiants
- Exécuter les installations, télécharger et auditer les fichiers officiels.
- Vérifier le schéma DiDo/SDES, les unités, le périmètre VP électriques, les dates et les données manquantes.
- Contrôler par eux-mêmes les graphiques, interprétations et sources ; pouvoir expliquer chaque transformation.
- Documenter les contributions réelles de chaque membre.
- Ne pas affirmer que le dashboard ou les sources en ligne sont vérifiés en production.
