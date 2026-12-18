"""Test sans Django et sans Internet : python scripts/test_cartes.py"""
from pathlib import Path
import pandas as pd
import json, sys
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from src.visualisations import DEPS, CRITERES, carte_idf, barres_idf, dispersion_idf
file=root/'resultats'/'indicateurs_departements_idf.csv'
df=pd.read_csv(file,dtype={'departement':str})
assert len(df)==8
for critere in CRITERES:
    fig=carte_idf(df,critere)
    assert set(fig.payload['departements']) == set(DEPS)
    assert len(fig.payload['geojson']['features']) == 8
    assert fig.payload['critere'] == critere
    assert barres_idf(df,critere).data[0].type=='bar'
assert dispersion_idf(df).data[0].type=='scatter'
html = carte_idf(df).to_html()
assert 'Leaflet 1.9.4' in html
assert 'tile.openstreetmap.org' in html
assert 'cdn.plot.ly' not in html
print(f'OK : carte Leaflet autonome, huit vrais contours, {len(CRITERES)} indicateurs, barres et dispersion')
