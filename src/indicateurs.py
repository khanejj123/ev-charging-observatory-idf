"""Dictionnaire unique des indicateurs, partagé par le notebook, la carte et Django.

Chaque indicateur affiché expose sa définition, son unité, sa date de référence
et sa source (critère de succès n° 2 de la note de cadrage). La date est un
gabarit complété avec les millésimes réellement utilisés (voir ``dater``).
"""
from __future__ import annotations

DEPS = {"75": "Paris", "77": "Seine-et-Marne", "78": "Yvelines", "91": "Essonne",
        "92": "Hauts-de-Seine", "93": "Seine-Saint-Denis", "94": "Val-de-Marne",
        "95": "Val-d'Oise"}

# priorite_croissant = True : une valeur FAIBLE attire l'attention (ex. peu de points).
# Ce sens sert uniquement d'ordre de lecture par défaut, jamais de score.
DICTIONNAIRE = {
    "points_charge": {
        "label": "Points de charge publics (instantané)",
        "definition": "Points de charge distincts en accès libre recensés dans le fichier IRVE téléchargé.",
        "unite": "points", "decimales": 0, "priorite_croissant": True,
        "source": "IRVE consolidé (data.gouv.fr)", "date": "Extraction IRVE du {date_irve}",
    },
    "points_charge_ref": {
        "label": "Points publics en service au 1er janvier",
        "definition": "Points en accès libre dont la date de mise en service est antérieure au 1er janvier {annee_recente} (même date que le parc).",
        "unite": "points", "decimales": 0, "priorite_croissant": True,
        "source": "IRVE consolidé (data.gouv.fr)", "date": "1er janvier {annee_recente}",
    },
    "evolution_points_pct": {
        "label": "Évolution des points publics",
        "definition": "(points en service au 01/01/{annee_recente} / points en service au 01/01/{annee_precedente} − 1) × 100, d'après les dates de mise en service.",
        "unite": "%", "decimales": 1, "priorite_croissant": True,
        "source": "IRVE consolidé (data.gouv.fr)", "date": "{annee_precedente} → {annee_recente}",
    },
    "ve_recent": {
        "label": "Parc de voitures 100 % électriques",
        "definition": "Voitures particulières (VP) 100 % électriques immatriculées dans le département.",
        "unite": "véhicules", "decimales": 0, "priorite_croissant": False,
        "source": "SDES, parc de véhicules routiers (DiDo)", "date": "1er janvier {annee_recente}",
    },
    "evolution_ve_pct": {
        "label": "Évolution du parc électrique",
        "definition": "(VE au 01/01/{annee_recente} / VE au 01/01/{annee_precedente} − 1) × 100.",
        "unite": "%", "decimales": 1, "priorite_croissant": False,
        "source": "SDES, parc de véhicules routiers (DiDo)", "date": "{annee_precedente} → {annee_recente}",
    },
    "variation_ve_absolue": {
        "label": "Variation absolue du parc électrique",
        "definition": "VE au 01/01/{annee_recente} − VE au 01/01/{annee_precedente}.",
        "unite": "véhicules", "decimales": 0, "priorite_croissant": False,
        "source": "SDES, parc de véhicules routiers (DiDo)", "date": "{annee_precedente} → {annee_recente}",
    },
    "points_pour_100_ve": {
        "label": "Points pour N véhicules électriques",
        "definition": "Points publics / VE × N. Numérateur : {base_ratio}. Changer N change l'échelle, jamais le classement.",
        "unite": "points / N VE", "decimales": 2, "priorite_croissant": True,
        "source": "IRVE + SDES", "date": "Parc au 1er janvier {annee_recente}",
    },
    "points_pour_10000_hab": {
        "label": "Points pour 10 000 habitants",
        "definition": "Points publics (instantané) / population municipale × 10 000.",
        "unite": "points / 10 000 hab.", "decimales": 2, "priorite_croissant": True,
        "source": "IRVE + INSEE (populations légales, geo.api.gouv.fr)", "date": "Population {annee_population}",
    },
    "ve_pour_1000_hab": {
        "label": "VE pour 1 000 habitants",
        "definition": "VP électriques / population municipale × 1 000 : diffusion de l'électrique dans la population.",
        "unite": "VE / 1 000 hab.", "decimales": 2, "priorite_croissant": False,
        "source": "SDES + INSEE", "date": "Parc au 1er janvier {annee_recente}",
    },
    "points_par_100_km2": {
        "label": "Points pour 100 km²",
        "definition": "Points publics (instantané) / surface du département × 100 (surface calculée sur les contours IGN).",
        "unite": "points / 100 km²", "decimales": 1, "priorite_croissant": True,
        "source": "IRVE + Admin Express IGN", "date": "Contours 2026",
    },
}

# Colonnes du CSV d'indicateurs départementaux produit par le notebook.
COLONNES_INDICATEURS = ["departement", "nom", "points_charge", "points_charge_ref",
                        "points_charge_ref_precedent", "evolution_points_pct",
                        "part_points_sans_date_pct", "ve_precedent", "ve_recent",
                        "evolution_ve_pct", "variation_ve_absolue", "points_pour_100_ve",
                        "population", "surface_km2", "points_pour_10000_hab",
                        "ve_pour_1000_hab", "points_par_100_km2"]


class _Defaut(dict):
    def __missing__(self, key):
        return "?"


def dater(statut: dict | None) -> dict:
    """Retourne le dictionnaire avec définitions et dates complétées par le statut."""
    valeurs = _Defaut(statut or {})
    sortie = {}
    for code, meta in DICTIONNAIRE.items():
        sortie[code] = {**meta, "definition": meta["definition"].format_map(valeurs),
                        "date": meta["date"].format_map(valeurs)}
    return sortie
