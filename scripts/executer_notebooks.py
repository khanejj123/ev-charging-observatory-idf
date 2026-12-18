"""Exécute les deux notebooks dans l'ordre (équivalent de « Run All ») et enregistre leurs sorties.

    python scripts/executer_notebooks.py            # mode auto : officiel si les CSV sont là
    python scripts/executer_notebooks.py --demo     # force les données fictives
"""
import argparse
import os
from pathlib import Path

import nbformat
from nbclient import NotebookClient

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOKS = ["01_analyse_bornes_IDF.ipynb", "02_ml_parc_ve.ipynb"]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--demo", action="store_true", help="forcer le mode démonstration fictif")
    p.add_argument("--officiel", action="store_true", help="refuser les données fictives")
    args = p.parse_args()
    os.environ["PROJET_IA_S1_MODE"] = "demo" if args.demo else "officiel" if args.officiel else "auto"
    for nom in NOTEBOOKS:
        print(f"Exécution de {nom}…", flush=True)
        nb = nbformat.read(ROOT / nom, as_version=4)
        NotebookClient(nb, timeout=1800, kernel_name="python3",
                       resources={"metadata": {"path": str(ROOT)}}).execute()
        nbformat.write(nb, ROOT / nom)
        print(f"  OK : {nom} (sorties enregistrées dans le notebook)")
    print("Résultats prêts dans resultats/. Lancer le dashboard : python manage.py runserver")


if __name__ == "__main__":
    main()
