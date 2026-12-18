"""Dashboard en lecture seule sur les fichiers produits par les notebooks.

Les filtres avancés (départements, critère, ordre, seuils, N) sont appliqués de la même
façon à la carte, aux graphiques, au tableau et à l'export CSV (fonction ``preparer``).
"""
from __future__ import annotations

import csv
import json
import math
from pathlib import Path

import pandas as pd
from django.http import FileResponse, Http404, HttpResponse
from django.urls import reverse
from django.shortcuts import render

from src.cartographie import charger_contours
from src.indicateurs import COLONNES_INDICATEURS, DEPS, dater
from src.visualisations import CRITERES, barres_idf, carte_idf, dispersion_idf, libelle_ratio

ROOT = Path(__file__).resolve().parents[1]
RESULTATS = ROOT / "resultats"
N_DEFAUT, N_MAX = 100, 10_000_000
OBLIGATOIRES = {"departement", "nom", "points_charge", "ve_precedent", "ve_recent",
                "evolution_ve_pct", "points_pour_100_ve", "variation_ve_absolue"}


# ---------------------------------------------------------------------------
# Lecture des fichiers
# ---------------------------------------------------------------------------
def _json(path: Path, defaut=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return defaut


def charger_indicateurs() -> pd.DataFrame:
    df = pd.read_csv(RESULTATS / "indicateurs_departements_idf.csv", dtype={"departement": str},
                     encoding="utf-8-sig")
    manquantes = OBLIGATOIRES - set(df.columns)
    if manquantes:
        raise ValueError(f"Colonnes manquantes : {sorted(manquantes)}. Relancer le notebook 01.")
    for col in COLONNES_INDICATEURS:  # anciens CSV : colonnes nouvelles absentes = non calculables
        if col not in df.columns:
            df[col] = float("nan")
    df["departement"] = df["departement"].str.zfill(2)
    df = df[df["departement"].isin(DEPS)].copy()
    for col in COLONNES_INDICATEURS[2:]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def charger_ml() -> dict | None:
    statut = _json(RESULTATS / "ml" / "statut_ml.json")
    if not statut:
        return None
    pred = RESULTATS / "ml" / "predictions_parc_2027.csv"
    met = RESULTATS / "ml" / "metriques_backtest.csv"
    if statut.get("faisable") and pred.is_file():
        statut["predictions"] = pd.read_csv(pred, dtype={"departement": str}, encoding="utf-8-sig")
        statut["metriques"] = (pd.read_csv(met, encoding="utf-8-sig").to_dict("records")
                               if met.is_file() else [])
    return statut


# ---------------------------------------------------------------------------
# Filtres avancés
# ---------------------------------------------------------------------------
def _nombre(texte):
    try:
        x = float(str(texte).replace(",", ".").replace(" ", ""))
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def lire_filtres(get) -> dict:
    """Lit et valide les paramètres GET ; toute valeur invalide revient au défaut (jamais d'erreur 500)."""
    deps = [d for d in get.getlist("deps") if d in DEPS] or list(DEPS)
    critere = get.get("critere") if get.get("critere") in CRITERES else "points_charge"
    ordre = get.get("ordre") if get.get("ordre") in ("priorite", "asc", "desc") else "priorite"
    n = _nombre(get.get("n", N_DEFAUT))
    erreurs = []
    if n is None or n <= 0 or n != int(n) or n > N_MAX:
        if "n" in get:
            erreurs.append(f"N doit être un entier strictement positif (≤ {N_MAX:,}) : N = {N_DEFAUT} utilisé.".replace(",", " "))
        n = N_DEFAUT
    smin, smax = _nombre(get.get("seuil_min")), _nombre(get.get("seuil_max"))
    if smin is not None and smax is not None and smin > smax:
        erreurs.append("Seuil minimum supérieur au maximum : seuils ignorés.")
        smin = smax = None
    dep = get.get("dep") if get.get("dep") in DEPS else deps[0]
    return {"deps": deps, "critere": critere, "ordre": ordre, "n": int(n), "seuil_min": smin,
            "seuil_max": smax, "dep": dep, "erreurs": erreurs,
            "actif": len(deps) < len(DEPS) or smin is not None or smax is not None
                     or ordre != "priorite" or int(n) != N_DEFAUT}


def preparer(df: pd.DataFrame, f: dict) -> pd.DataFrame:
    """Applique N, la sélection, les seuils (sur le critère, dans l'unité affichée) et l'ordre."""
    df = df.copy()
    df["points_pour_100_ve"] = df["points_pour_100_ve"] * f["n"] / 100  # N change l'échelle seulement
    df = df[df["departement"].isin(f["deps"])]
    valeurs = df[f["critere"]]
    if f["seuil_min"] is not None:
        df = df[valeurs >= f["seuil_min"]]
    if f["seuil_max"] is not None:
        df = df[valeurs.loc[df.index] <= f["seuil_max"]]
    croissant = CRITERES[f["critere"]][2] if f["ordre"] == "priorite" else f["ordre"] == "asc"
    return df.sort_values([f["critere"], "departement"], ascending=[croissant, True], na_position="last")


def libelles(n: int) -> dict:
    return {k: (libelle_ratio(n) if k == "points_pour_100_ve" else v[0]) for k, v in CRITERES.items()}


# ---------------------------------------------------------------------------
# Vues
# ---------------------------------------------------------------------------
def accueil(request):
    statut = _json(RESULTATS / "statut_donnees.json", {}) or {}
    f = lire_filtres(request.GET)
    contexte = {"criteres": libelles(f["n"]), "critere": f["critere"], "filtres": f,
                "deps_tous": DEPS, "statut": statut or {"fictif": True, "mode": "non préparé"},
                "manque_donnees": True}
    if not statut or not (RESULTATS / "indicateurs_departements_idf.csv").is_file():
        return render(request, "observatoire/accueil.html", contexte)
    try:
        complet = charger_indicateurs()
    except (ValueError, OSError) as err:
        return render(request, "observatoire/accueil.html", {**contexte, "erreur": str(err)})
    if complet.empty:
        return render(request, "observatoire/accueil.html", {**contexte, "erreur": "Aucun département dans le CSV."})

    vue = preparer(complet, f)
    echelle = complet.assign(points_pour_100_ve=complet["points_pour_100_ve"] * f["n"] / 100)
    geojson = charger_contours()
    carte = carte_idf(echelle, f["critere"], geojson=geojson, departement=f["dep"], statut=statut,
                      actifs=set(vue["departement"]), n=f["n"],
                      bornes_url=reverse("bornes_json") if (RESULTATS / "bornes_idf.json").is_file() else None
                      ).to_html(full_html=False, include_assets=False)
    unite = CRITERES[f["critere"]][1].replace("N VE", f"{f['n']} VE")
    selected = echelle[echelle["departement"] == f["dep"]].iloc[0].to_dict()

    colonnes_tableau = ["points_charge", "evolution_points_pct", "ve_recent", "evolution_ve_pct",
                        "points_pour_100_ve", "points_pour_10000_hab", "points_par_100_km2"]
    dico = dater(statut)
    tableau = []
    for rang, (_, r) in enumerate(vue.iterrows(), 1):
        cellules = []
        for c in colonnes_tableau:
            v = r[c]
            d = dico[c]["decimales"]
            cellules.append(None if pd.isna(v) else (int(round(v)) if d == 0 else round(float(v), d)))
        tableau.append({"rang": rang, "departement": r["departement"], "nom": r["nom"],
                        "cellules": cellules, "selectionne": r["departement"] == f["dep"]})

    ml = charger_ml()
    if ml and ml.get("predictions") is not None:
        p = ml["predictions"]
        ml["lignes"] = p[p["departement"].isin(f["deps"])].to_dict("records")
        del ml["predictions"]

    query = request.GET.copy()
    query.pop("dep", None)
    contexte.update({
        "manque_donnees": False, "nom_critere": libelles(f["n"])[f["critere"]], "departement": f["dep"],
        "selected": selected, "carte_html": carte, "carte_contours": geojson is not None,
        "barres_html": _figure_html(barres_idf(vue, f["critere"], unite), "graphe-barres") if len(vue) else "",
        "dispersion_html": _figure_html(dispersion_idf(vue), "graphe-dispersion") if len(vue) else "",
        "tableau": tableau, "entetes": [libelles(f["n"])[c] for c in colonnes_tableau],
        "annee_recente": statut.get("annee_recente", "?"), "annee_precedente": statut.get("annee_precedente", "?"),
        "total_pdc": int(vue["points_charge"].sum()), "total_ve": int(vue["ve_recent"].sum()),
        "total_departements": len(vue), "dictionnaire": [{"code": k, **v, "label": libelles(f["n"])[k],
            "unite": v["unite"].replace("N VE", f"{f['n']} VE")} for k, v in dico.items()],
        "qualite": _json(RESULTATS / "rapport_qualite.json", {}) or {}, "ml": ml,
        "query_export": request.GET.urlencode(), "query_sans_dep": query.urlencode(),
    })
    return render(request, "observatoire/accueil.html", contexte)


def _figure_html(fig, div_id):
    fig.update_layout(autosize=True)
    return fig.to_html(full_html=False, include_plotlyjs=False, div_id=div_id,
                       config={"displaylogo": False, "responsive": True,
                               "modeBarButtonsToRemove": ["lasso2d", "select2d"]})


def telecharger_resultats(request):
    """Export CSV des lignes filtrées, avec mode, millésimes, sources et filtres appliqués."""
    if not (RESULTATS / "indicateurs_departements_idf.csv").is_file():
        raise Http404("Exécutez le notebook au préalable.")
    statut = _json(RESULTATS / "statut_donnees.json", {}) or {}
    f = lire_filtres(request.GET)
    vue = preparer(charger_indicateurs(), f).rename(columns={"points_pour_100_ve": f"points_pour_{f['n']}_ve"})
    filtres = (f"departements={'+'.join(f['deps'])}; critere={f['critere']}; ordre={f['ordre']}; "
               f"seuil_min={f['seuil_min']}; seuil_max={f['seuil_max']}; N={f['n']}")
    vue = vue.assign(
        mode="DEMONSTRATION FICTIVE" if statut.get("fictif", True) else "officiel",
        parc_sdes_au=f"01/01/{statut.get('annee_recente', '?')}",
        extraction_irve=statut.get("date_irve", "?"),
        base_ratio=statut.get("base_ratio", "?"),
        sources="IRVE consolidé (data.gouv.fr); SDES parc de véhicules (DiDo); INSEE populations (geo.api.gouv.fr); IGN Admin Express",
        filtres=filtres)
    reponse = HttpResponse(content_type="text/csv; charset=utf-8")
    reponse["Content-Disposition"] = 'attachment; filename="indicateurs_departements_idf_filtres.csv"'
    reponse.write("﻿")  # Excel reconnaît l'UTF-8
    vue.round(4).to_csv(reponse, index=False, sep=";", decimal=",", quoting=csv.QUOTE_MINIMAL)
    return reponse


def bornes_json(request):
    """Points de charge localisés (lat, lon, département, kW) pour les points rouges de la carte."""
    fichier = RESULTATS / "bornes_idf.json"
    if not fichier.is_file():
        raise Http404("Relancer le notebook 01 pour produire resultats/bornes_idf.json.")
    return FileResponse(fichier.open("rb"), content_type="application/json")
