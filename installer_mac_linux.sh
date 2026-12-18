#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python manage.py migrate --noinput
python telecharger_donnees.py || echo 'Téléchargement officiel non disponible : mode demo possible.'
python scripts/telecharger_carte.py || echo 'Contours non actualisés : le dernier fichier local est conservé.'
python scripts/executer_notebooks.py || echo 'Exécution automatique impossible : ouvrir les notebooks dans VS Code (Run All).'
echo 'Dashboard : python manage.py runserver'
