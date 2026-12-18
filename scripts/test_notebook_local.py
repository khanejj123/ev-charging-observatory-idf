"""Test d'intégration des deux notebooks sur données fictives. Ne télécharge rien.

Les copies exécutées sont enregistrées dans resultats/ (les notebooks sources ne sont pas modifiés).
"""
from pathlib import Path
import os

import nbformat
from nbclient import NotebookClient

ROOT = Path(__file__).resolve().parents[1]
os.environ["PROJET_IA_S1_MODE"] = "demo"
for source, copie in [("01_analyse_bornes_IDF.ipynb", "01_analyse_EXECUTE_DEMO.ipynb"),
                      ("02_ml_parc_ve.ipynb", "02_ml_EXECUTE_DEMO.ipynb")]:
    nb = nbformat.read(ROOT / source, as_version=4)
    NotebookClient(nb, timeout=600, kernel_name="python3", resources={"metadata": {"path": str(ROOT)}}).execute()
    nbformat.write(nb, ROOT / "resultats" / copie)
    print(f"OK : {source} exécuté sans exception sur des données fictives")
