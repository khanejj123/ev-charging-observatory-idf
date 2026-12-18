"""Télécharge les contours officiels 2026 ; préserve le dernier fichier valide."""
from datetime import datetime, timezone
from pathlib import Path
import json
import sys
import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.cartographie import valider_contours

DEST = ROOT / 'data' / 'geo' / 'idf_departements.geojson'
URL = ('https://contours-administratifs.s3.rbx.io.cloud.ovh.net/'
       '2026/geojson/departements-100m.geojson')
CODES = {'75','77','78','91','92','93','94','95'}

def main():
    print('Téléchargement des contours data.gouv.fr / Admin Express IGN, 2026 (100 m)…')
    response = requests.get(URL, timeout=(15, 70),
                            headers={'User-Agent': 'ProjetIA-S1-Ecole89/1.0'})
    response.raise_for_status()
    features = [f for f in response.json().get('features', [])
                if str(f.get('properties', {}).get('code')) in CODES]
    obj = {'type': 'FeatureCollection', 'features': features, 'source': {
        'nom': 'data.gouv.fr · Admin Express IGN · 2026 · généralisation 100 m',
        'url': URL,
        'catalogue': 'https://www.data.gouv.fr/datasets/contours-administratifs',
        'licence': 'ODbL',
        'telecharge_le': datetime.now(timezone.utc).isoformat(),
    }}
    valider_contours(obj)
    DEST.parent.mkdir(parents=True, exist_ok=True)
    temporary = DEST.with_suffix('.geojson.tmp')
    temporary.write_text(json.dumps(obj, ensure_ascii=False, separators=(',', ':')),
                         encoding='utf-8')
    temporary.replace(DEST)
    print(f'Carte sauvegardée : {DEST.relative_to(ROOT)}, {len(features)} départements réels.')

if __name__ == '__main__':
    try:
        main()
    except (requests.RequestException, ValueError, OSError) as error:
        print(f'[ERREUR] Contours non actualisés : {error}', file=sys.stderr)
        print('Le dernier fichier local est conservé. Import manuel : télécharger la ressource '
              f'{URL} et conserver les huit départements dans {DEST.relative_to(ROOT)}.', file=sys.stderr)
        sys.exit(1)
