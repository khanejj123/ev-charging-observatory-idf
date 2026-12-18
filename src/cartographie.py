"""Une même carte Leaflet pour Django, Jupyter et l'export HTML autonome."""
from html import escape
from pathlib import Path
import json
import math

import pandas as pd

from src.indicateurs import DICTIONNAIRE
from src.visualisations import DEPS, COORD, CRITERES, libelle_ratio

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / 'observatoire' / 'static'
CONTOURS = ROOT / 'data' / 'geo' / 'idf_departements.geojson'


def valider_contours(geojson):
    """Refuse les contours incomplets, doublons, géométries vides ou hors WGS84."""
    if not isinstance(geojson, dict) or geojson.get('type') != 'FeatureCollection':
        raise ValueError('Le fichier de contours doit être une FeatureCollection GeoJSON.')
    features = geojson.get('features', [])
    codes = [str(f.get('properties', {}).get('code')) for f in features]
    if len(codes) != 8 or set(codes) != set(DEPS):
        raise ValueError('Les contours doivent contenir les huit départements IDF, sans doublon.')

    def verifier_positions(coordinates, depth):
        if not isinstance(coordinates, list) or not coordinates:
            raise ValueError('Coordonnées géographiques absentes.')
        if depth:
            for child in coordinates:
                verifier_positions(child, depth - 1)
        else:
            if len(coordinates) < 4 or coordinates[0] != coordinates[-1]:
                raise ValueError('Un anneau GeoJSON doit être fermé et contenir au moins quatre positions.')
            for position in coordinates:
                if len(position) < 2 or not all(isinstance(v, (int, float)) and math.isfinite(v)
                                               for v in position[:2]):
                    raise ValueError('Position géographique invalide.')
                if not (-180 <= position[0] <= 180 and -90 <= position[1] <= 90):
                    raise ValueError('Les contours doivent utiliser des coordonnées WGS84.')

    for feature in features:
        geometry = feature.get('geometry') or {}
        if geometry.get('type') not in ('Polygon', 'MultiPolygon'):
            raise ValueError('Les départements doivent être des polygones ou multipolygones.')
        verifier_positions(geometry.get('coordinates'), 1 if geometry['type'] == 'Polygon' else 2)
    return geojson


def charger_contours():
    try:
        return valider_contours(json.loads(CONTOURS.read_text(encoding='utf-8')))
    except (OSError, ValueError, TypeError, AttributeError):
        return None


def _nombre(value):
    try:
        number = float(value)
    except (ValueError, TypeError):
        return None
    return number if math.isfinite(number) else None


class CarteIDF:
    def __init__(self, df: pd.DataFrame, critere='points_charge', *, geojson=None,
                 figure_title=None, departement='75', statut=None, actifs=None, n=100, bornes_url=None):
        if critere not in CRITERES:
            raise ValueError('Critère non reconnu')
        contours = charger_contours() if geojson is None else valider_contours(geojson)
        records = {}
        for _, row in df.iterrows():
            code = str(row['departement']).zfill(2)
            if code not in DEPS:
                continue
            if code in records:
                raise ValueError(f'Département en double dans les indicateurs : {code}')
            records[code] = {
                'departement': code, 'nom': DEPS[code], 'centre': COORD[code],
                'actif': actifs is None or code in actifs,
                **{key: _nombre(row.get(key)) for key in CRITERES},
            }
        self.title = figure_title or 'La recharge électrique en Île-de-France'
        self.payload = {
            'geojson': contours, 'departements': records, 'critere': critere,
            'criteres': {code: {'label': libelle_ratio(n) if code == 'points_pour_100_ve' else info[0],
                                'unite': info[1].replace('N VE', f'{n} VE'),
                                'decimales': DICTIONNAIRE[code]['decimales']}
                         for code, info in CRITERES.items()},
            'details': ['points_charge', 'evolution_points_pct', 've_recent', 'evolution_ve_pct',
                        'points_pour_100_ve', 'points_pour_10000_hab'],
            'selection': departement if departement in records else next(iter(records), None),
            'statut': statut or {'fictif': True, 'mode': 'non renseigné'},
            'bornes_url': bornes_url,
        }

    def to_html(self, *, full_html=True, include_assets=True):
        payload = json.dumps(self.payload, ensure_ascii=False, allow_nan=False)
        for character, escaped in (('&', '\\u0026'), ('<', '\\u003c'), ('>', '\\u003e')):
            payload = payload.replace(character, escaped)
        fragment = (ROOT / 'src' / 'templates' / 'carte_idf.html').read_text(encoding='utf-8')
        fragment = fragment.replace('__MAP_DATA__', payload)
        if include_assets:
            css = (STATIC / 'vendor' / 'leaflet' / 'leaflet.css').read_text(encoding='utf-8')
            css += '\n' + (STATIC / 'observatoire' / 'carte.css').read_text(encoding='utf-8')
            library = (STATIC / 'vendor' / 'leaflet' / 'leaflet.js').read_text(encoding='utf-8')
            script = (STATIC / 'observatoire' / 'carte.js').read_text(encoding='utf-8')
            fragment = f'<style>{css}</style>\n{fragment}\n<script>{library}\n</script>\n<script>{script}\n</script>'
        if not full_html:
            return fragment
        return ('<!doctype html><html lang="fr"><head><meta charset="utf-8">'
                '<meta name="viewport" content="width=device-width,initial-scale=1">'
                f'<title>{escape(self.title)}</title></head>'
                f'<body class="idf-map-standalone">{fragment}</body></html>')

    def write_html(self, file, **kwargs):
        Path(file).write_text(self.to_html(), encoding='utf-8')

    def show(self):
        from IPython.display import HTML, display
        display(HTML(self._repr_html_()))

    def _repr_html_(self):
        return (f'<iframe title="{escape(self.title, quote=True)}" '
                f'srcdoc="{escape(self.to_html(), quote=True)}" '
                'style="width:100%;height:860px;border:0;border-radius:12px" '
                'allowfullscreen></iframe>')
