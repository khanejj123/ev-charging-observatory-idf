"""Recrée uniquement la carte HTML à partir des résultats existants."""
from pathlib import Path
import json
import sys
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.visualisations import carte_idf


def main():
    resultats = ROOT / 'resultats'
    df = pd.read_csv(resultats / 'indicateurs_departements_idf.csv',
                     dtype={'departement': str}, encoding='utf-8-sig')
    statut = json.loads((resultats / 'statut_donnees.json').read_text(encoding='utf-8'))
    destination = resultats / 'graphiques' / '08_carte_interactive_idf.html'
    destination.parent.mkdir(parents=True, exist_ok=True)
    carte_idf(df, statut=statut).write_html(destination)
    print(f'Carte Leaflet enregistrée : {destination.relative_to(ROOT)}')


if __name__ == '__main__':
    main()
