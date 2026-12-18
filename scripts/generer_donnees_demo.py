"""Génère les jeux FICTIFS de donnees_demo/ (graine fixe, reproductible).

Les valeurs sont inventées pour tester le code, jamais pour conclure sur un département.
Elles imitent la structure des fichiers officiels et contiennent volontairement des
anomalies (doublons, codes absents ou erronés, accès réservé, dates manquantes) afin que
le rapport qualité ait quelque chose à compter.

    python scripts/generer_donnees_demo.py
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "donnees_demo"
rng = np.random.default_rng(2026)

# Deux communes par département (codes INSEE réels, effectifs fictifs).
COMMUNES = {
    "75": ["75056", "75115"], "77": ["77288", "77108"], "78": ["78646", "78297"],
    "91": ["91228", "91377"], "92": ["92050", "92026"], "93": ["93008", "93066"],
    "94": ["94028", "94068"], "95": ["95500", "95018"],
}
# Paramètres fictifs : points en 2026, VE en 2026, population fictive.
PARAM = {
    "75": (5200, 52000, 2_100_000), "77": (2300, 30000, 1_440_000), "78": (2900, 41000, 1_450_000),
    "91": (2100, 29000, 1_310_000), "92": (4300, 56000, 1_630_000), "93": (1900, 21000, 1_670_000),
    "94": (2400, 28000, 1_420_000), "95": (1600, 19000, 1_260_000),
}
ANNEES = range(2015, 2027)


def tirages_dans_departements():
    """Positions FICTIVES tirées au hasard dans les vrais contours de chaque département."""
    import json
    from matplotlib.path import Path as Chemin
    geo = json.loads((ROOT / "data" / "geo" / "idf_departements.geojson").read_text(encoding="utf-8"))
    formes = {}
    for f in geo["features"]:
        g = f["geometry"]
        polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
        formes[f["properties"]["code"]] = [Chemin(np.array(p[0])[:, :2]) for p in polys]

    def tirer(dep):
        pts = np.vstack([c.vertices for c in formes[dep]])
        (x0, y0), (x1, y1) = pts.min(0), pts.max(0)
        while True:
            x, y = rng.uniform(x0, x1), rng.uniform(y0, y1)
            if any(c.contains_point((x, y)) for c in formes[dep]):
                return round(float(x), 5), round(float(y), 5)
    return tirer


def irve():
    tirer = tirages_dans_departements()
    lignes = []
    for dep, (n, _, _) in PARAM.items():
        # Mises en service étalées et accélérées dans le temps.
        jours = (rng.beta(3.2, 1.0, n) * (pd.Timestamp("2026-10-31") - pd.Timestamp("2016-01-01")).days).astype(int)
        dates = pd.Timestamp("2016-01-01") + pd.to_timedelta(jours, unit="D")
        for i in range(n):
            station = f"FRDEM{dep}S{i // 4:05d}"
            if i % 4 == 0:  # les 4 points d'une station partagent sa position
                lon, lat = tirer(dep)
                kw = float(rng.choice([7.4, 11, 22, 22, 50, 150], p=[.25, .2, .3, .1, .1, .05]))
            lignes.append({
                "nom_amenageur": "AMENAGEUR FICTIF", "id_station_itinerance": station,
                "id_station_local": f"ST-{dep}-{i // 4:05d}",
                "code_insee_commune": COMMUNES[dep][i % 2], "nbre_pdc": 4,
                "id_pdc_itinerance": f"{station}P{i % 4}", "id_pdc_local": f"PDC-{dep}-{i:05d}",
                "condition_acces": "Accès réservé" if rng.random() < 0.08 else "Accès libre",
                "date_mise_en_service": "" if rng.random() < 0.05 else dates[i].strftime("%Y-%m-%d"),
                "date_maj": "2026-11-01", "puissance_nominale": kw,
                "consolidated_longitude": lon, "consolidated_latitude": lat,
            })
    df = pd.DataFrame(lignes)
    anomalies = [
        {**lignes[0], "date_maj": "2026-11-05"},                  # doublon d'identifiant
        {**lignes[1], "date_maj": "2026-11-05"},
        {**lignes[2], "id_pdc_itinerance": "", "id_pdc_local": ""},  # sans identifiant
        {**lignes[3], "code_insee_commune": "", "id_pdc_itinerance": "X1"},         # code absent
        {**lignes[4], "code_insee_commune": "INVALIDE", "id_pdc_itinerance": "X2"}, # code invalide
        {**lignes[5], "code_insee_commune": "33063", "id_pdc_itinerance": "X3"},    # hors IDF
        {**lignes[6], "code_insee_commune": "75015", "id_pdc_itinerance": "X4"},    # code postal
    ]
    return pd.concat([df, pd.DataFrame(anomalies)], ignore_index=True)


def parc():
    lignes = []
    for dep, (_, ve_2026, _) in PARAM.items():
        croissance = rng.uniform(0.17, 0.30)
        for annee in ANNEES:
            # Courbe en S fictive : forte hausse puis ralentissement.
            facteur = 1 / (1 + np.exp(-(annee - 2023.5) * 0.55))
            total = ve_2026 * facteur / (1 / (1 + np.exp(-(2026 - 2023.5) * 0.55)))
            total *= (1 + croissance) ** ((annee - 2026) * 0.15) * rng.normal(1, 0.015)
            for k, code in enumerate(COMMUNES[dep]):
                part = 0.6 if k == 0 else 0.4
                lignes += [
                    {"code_commune": code, "annee": annee, "energie": "Electrique", "type_vehicule": "VP", "parc": round(total * part)},
                    {"code_commune": code, "annee": annee, "energie": "Hybride rechargeable", "type_vehicule": "VP", "parc": round(total * part * 0.7)},
                    {"code_commune": code, "annee": annee, "energie": "Electrique", "type_vehicule": "VUL", "parc": round(total * part * 0.09)},
                ]
    return pd.DataFrame(lignes)


def communes():
    lignes = []
    for dep, (_, _, pop) in PARAM.items():
        for k, code in enumerate(COMMUNES[dep]):
            lignes.append({"code_commune": code, "nom": f"Commune fictive {code}", "departement": dep,
                           "population": round(pop * (0.6 if k == 0 else 0.4))})
    return pd.DataFrame(lignes)


if __name__ == "__main__":
    DEMO.mkdir(exist_ok=True)
    irve().to_csv(DEMO / "irve_france.csv", index=False)
    parc().to_csv(DEMO / "parc_ve_france.csv", index=False)
    communes().to_csv(DEMO / "communes_idf.csv", index=False)
    print("Jeux fictifs régénérés dans", DEMO.relative_to(ROOT))
