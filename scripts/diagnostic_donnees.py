"""Affiche ce que le pipeline comprend des fichiers de donnees_brutes/ (à coller en cas d'erreur).

    python scripts/diagnostic_donnees.py
"""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import pandas as pd
from src import pipeline as pl

BRUT = ROOT / "donnees_brutes"
for nom in ("irve_france.csv", "parc_ve_france.csv", "communes_idf.csv"):
    f = BRUT / nom
    print(f"\n=== {nom}")
    if not f.exists():
        print("ABSENT"); continue
    enc, sep = pl.format_csv(f)
    cols = pl.colonnes_csv(f)
    print(f"{f.stat().st_size / 1e6:.1f} Mo — encodage {enc}, séparateur {sep!r}")
    print("Colonnes :", cols)
    echantillon = pd.read_csv(f, encoding=enc, sep=sep, dtype=str, nrows=2000, keep_default_na=False)
    if nom == "parc_ve_france.csv":
        try:
            m = pl.colonnes_parc(cols)
            print("Correspondance détectée :", m)
            for cle in ("energie", "type"):
                if m.get(cle):
                    print(f"Valeurs de {m[cle]} :", echantillon[m[cle]].value_counts().head(15).to_dict())
        except ValueError as e:
            print("ERREUR de détection :", e)
    elif nom == "irve_france.csv":
        for c in ("condition_acces", "date_mise_en_service", "code_insee_commune"):
            if c in echantillon:
                print(f"{c} :", echantillon[c].value_counts().head(6).to_dict())
