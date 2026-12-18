import copy
import json
from pathlib import Path
import re
from unittest.mock import patch

import pandas as pd
from django.test import SimpleTestCase

from src.cartographie import CarteIDF, charger_contours, valider_contours
from src.visualisations import DEPS


class CartographieTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.df = pd.DataFrame([
            {'departement': code, 'points_charge': index * 10,
             've_recent': index * 100, 'evolution_ve_pct': -5 + index,
             'points_pour_100_ve': 10, 'variation_ve_absolue': index}
            for index, code in enumerate(DEPS, 1)
        ])

    def test_huit_vrais_contours_locaux(self):
        contours = charger_contours()
        self.assertIsNotNone(contours)
        self.assertEqual({f['properties']['code'] for f in contours['features']}, set(DEPS))
        self.assertIn('2026', contours['source']['nom'])
        self.assertTrue(all(len(json.dumps(f['geometry'])) > 500 for f in contours['features']))

    def test_contours_incomplets_doublons_et_coordonnees_invalides_rejetes(self):
        contours = charger_contours()
        incomplete = copy.deepcopy(contours)
        incomplete['features'].pop()
        duplicate = copy.deepcopy(contours)
        duplicate['features'][0] = duplicate['features'][1]
        invalid = copy.deepcopy(contours)
        invalid['features'][0]['geometry'] = {'type': 'Polygon', 'coordinates': [
            [[200, 48], [201, 48], [201, 49], [200, 48]]
        ]}
        for example in (incomplete, duplicate, invalid):
            with self.subTest(example=example['features'][0]['properties']['code']):
                with self.assertRaises(ValueError):
                    valider_contours(example)

    def test_valeurs_absentes_et_croissance_negative_preservees(self):
        df = self.df.copy()
        df.loc[0, 'points_pour_100_ve'] = float('nan')
        data = CarteIDF(df).payload['departements']['75']
        self.assertIsNone(data['points_pour_100_ve'])
        self.assertEqual(data['evolution_ve_pct'], -4)
        self.assertEqual(data['points_charge'], 10)

    def test_export_autonome_inclut_leaflet_et_geojson_sans_plotly(self):
        html = CarteIDF(self.df, statut={'fictif': True}).to_html()
        self.assertIn('Leaflet 1.9.4', html)
        self.assertIn('tile.openstreetmap.org', html)
        self.assertNotIn('cdn.plot.ly', html)
        data = json.loads(re.search(r'id="idf-map-data">(.*?)</script>', html, re.S).group(1))
        self.assertEqual(len(data['geojson']['features']), 8)
        self.assertTrue(data['statut']['fictif'])

    def test_json_ne_peut_pas_fermer_script(self):
        html = CarteIDF(self.df, statut={'fictif': True, 'note': '</script><script>bad()</script>'}).to_html(include_assets=False)
        self.assertNotIn('<script>bad()', html)
        self.assertIn('\\u003c/script', html)

    def test_contours_absents_ne_font_pas_echouer_la_carte(self):
        with patch('src.cartographie.CONTOURS', Path('fichier-de-contours-inexistant.geojson')):
            carte = CarteIDF(self.df)
        self.assertIsNone(carte.payload['geojson'])
        self.assertEqual(len(carte.payload['departements']), 8)

    def test_django_selection_critere_et_graphes(self):
        response = self.client.get('/', {'dep': '95', 'critere': 'evolution_ve_pct'})
        self.assertEqual(response.status_code, 200)
        html = response.content.decode()
        data = json.loads(re.search(r'id="idf-map-data">(.*?)</script>', html, re.S).group(1))
        self.assertEqual(data['selection'], '95')
        self.assertEqual(data['critere'], 'evolution_ve_pct')
        self.assertEqual(len(data['geojson']['features']), 8)
        self.assertIn('graphe-barres', html)
        self.assertIn('graphe-dispersion', html)

    def test_critere_inconnu_rejete(self):
        with self.assertRaises(ValueError):
            CarteIDF(self.df, 'inconnu')
