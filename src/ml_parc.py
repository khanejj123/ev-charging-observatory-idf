"""Estimation EXPÉRIMENTALE du parc de VP électriques en 2027 par département.

Méthode (note de cadrage, §8) :
1. plusieurs modèles simples, dont deux références naïves ;
2. backtesting chronologique à origine glissante : à chaque origine T, on n'utilise que les
   années <= T pour prévoir T + h, avec h l'horizon réellement demandé (2027 - dernière année) ;
3. métriques MAE, RMSE et MAPE ; le modèle retenu est celui de plus faible MAPE (les
   départements ont des tailles très différentes, l'erreur relative est donc comparable) ;
4. intervalle empirique à partir des erreurs relatives observées en backtest.

Ce n'est pas une prévision officielle : une estimation distincte des observations, à
présenter avec ses erreurs. Elle ne sert ni à classer, ni à calculer un budget.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression

FENETRE_TENDANCE = 5
HISTORIQUE_MIN = 4


def matrice_parc(parc_dep_annee: pd.DataFrame) -> pd.DataFrame:
    """Années x départements, en ne gardant que les années complètes et strictement positives."""
    pivot = parc_dep_annee.pivot(index="annee", columns="departement", values="vehicules_electriques")
    pivot = pivot.sort_index().astype(float)
    pivot = pivot[(pivot > 0).all(axis=1)]
    # On exige une série d'années consécutives se terminant à la dernière année.
    annees = list(pivot.index)
    debut = len(annees) - 1
    while debut > 0 and annees[debut - 1] == annees[debut] - 1:
        debut -= 1
    return pivot.iloc[debut:]


# --- Modèles : chacun reçoit l'historique (années x départements) et un horizon h -------------
def m_naif(hist: pd.DataFrame, h: int) -> pd.Series:
    """Référence 1 : le parc reste à sa dernière valeur."""
    return hist.iloc[-1]


def m_croissance_recente(hist: pd.DataFrame, h: int) -> pd.Series:
    """Référence 2 : la dernière croissance annuelle se répète h fois."""
    return hist.iloc[-1] * (hist.iloc[-1] / hist.iloc[-2]) ** h


def _tendance(hist: pd.DataFrame, h: int, log: bool) -> pd.Series:
    fen = hist.iloc[-FENETRE_TENDANCE:]
    x = fen.index.to_numpy(dtype=float).reshape(-1, 1)
    cible = np.array([[fen.index[-1] + h]], dtype=float)
    out = {}
    for dep in fen.columns:
        y = np.log(fen[dep].to_numpy()) if log else fen[dep].to_numpy()
        pred = LinearRegression().fit(x, y).predict(cible)[0]
        out[dep] = float(np.exp(pred)) if log else max(float(pred), 0.0)
    return pd.Series(out)


def m_tendance_lineaire(hist, h):
    """Régression linéaire sur les 5 dernières années (hausse constante en véhicules)."""
    return _tendance(hist, h, log=False)


def m_tendance_exponentielle(hist, h):
    """Régression linéaire du logarithme (hausse constante en %)."""
    return _tendance(hist, h, log=True)


def m_foret_aleatoire(hist: pd.DataFrame, h: int) -> pd.Series:
    """Random Forest entraîné sur tous les départements : prédit la croissance cumulée sur h ans
    à partir des deux dernières croissances et du niveau (log)."""
    lv = np.log(hist)
    g = lv.diff()
    X, y = [], []
    annees = list(hist.index)
    for i in range(2, len(annees) - h):
        for dep in hist.columns:
            X.append([g.iloc[i][dep], g.iloc[i - 1][dep], lv.iloc[i][dep]])
            y.append(lv.iloc[i + h][dep] - lv.iloc[i][dep])
    if len(X) < 8:
        return m_croissance_recente(hist, h)
    rf = RandomForestRegressor(n_estimators=300, min_samples_leaf=2, random_state=42).fit(X, y)
    dernier = [[g.iloc[-1][d], g.iloc[-2][d], lv.iloc[-1][d]] for d in hist.columns]
    return pd.Series(hist.iloc[-1].to_numpy() * np.exp(rf.predict(dernier)), index=hist.columns)


MODELES = {
    "naif": ("Référence naïve (dernière valeur)", m_naif),
    "croissance_recente": ("Référence : dernière croissance prolongée", m_croissance_recente),
    "tendance_lineaire": ("Régression linéaire (5 ans)", m_tendance_lineaire),
    "tendance_exponentielle": ("Régression log-linéaire (5 ans)", m_tendance_exponentielle),
    "foret_aleatoire": ("Random Forest (panel des 8 départements)", m_foret_aleatoire),
}


def backtest(pivot: pd.DataFrame, horizon: int, n_origines: int = 4) -> pd.DataFrame:
    """Origines glissantes : pour T, modèle entraîné sur années <= T, comparé à T + horizon."""
    annees = list(pivot.index)
    origines = [a for a in annees if a + horizon in annees
                and annees.index(a) + 1 >= max(HISTORIQUE_MIN, 3)][-n_origines:]
    lignes = []
    for T in origines:
        hist = pivot.loc[:T]
        observe = pivot.loc[T + horizon]
        for code, (_, fonction) in MODELES.items():
            prevu = fonction(hist, horizon)
            for dep in pivot.columns:
                lignes.append({"modele": code, "origine": T, "annee_cible": T + horizon,
                               "departement": dep, "observe": observe[dep], "prevu": prevu[dep]})
    bt = pd.DataFrame(lignes)
    if not bt.empty:
        bt["erreur"] = bt["prevu"] - bt["observe"]
        bt["erreur_relative"] = bt["observe"] / bt["prevu"] - 1
    return bt


def metriques(bt: pd.DataFrame) -> pd.DataFrame:
    g = bt.groupby("modele")
    res = pd.DataFrame({
        "MAE": g["erreur"].apply(lambda e: e.abs().mean()),
        "RMSE": g["erreur"].apply(lambda e: np.sqrt((e ** 2).mean())),
        "MAPE_pct": g.apply(lambda d: 100 * (d["erreur"].abs() / d["observe"]).mean(), include_groups=False),
        "n_prevision": g.size(),
    })
    res["libelle"] = res.index.map(lambda c: MODELES[c][0])
    return res.sort_values("MAPE_pct")


def estimer(parc_dep_annee: pd.DataFrame, annee_cible: int = 2027) -> dict:
    """Pipeline complet. Retourne {'faisable', 'raison', 'metriques', 'backtest', 'predictions', ...}."""
    pivot = matrice_parc(parc_dep_annee)
    if pivot.empty:
        return {"faisable": False, "raison": "Aucune année complète pour les 8 départements."}
    derniere = int(pivot.index[-1])
    horizon = annee_cible - derniere
    if horizon < 1:
        return {"faisable": False, "raison": f"L'année {annee_cible} est déjà observée."}
    if len(pivot) < HISTORIQUE_MIN + horizon + 1:
        return {"faisable": False, "raison": (
            f"Historique trop court : {len(pivot)} années consécutives ({pivot.index[0]}–{derniere}), "
            f"il en faut au moins {HISTORIQUE_MIN + horizon + 1} pour un backtest à horizon {horizon} an(s).")}
    bt = backtest(pivot, horizon)
    met = metriques(bt)
    choisi = met.index[0]
    erreurs = bt.loc[bt["modele"] == choisi, "erreur_relative"]
    bas, haut = erreurs.quantile(0.10), erreurs.quantile(0.90)
    prev = MODELES[choisi][1](pivot, horizon)
    pred = pd.DataFrame({"departement": pivot.columns, "annee_derniere_obs": derniere,
                         "ve_derniere_obs": pivot.iloc[-1].to_numpy(),
                         "annee_cible": annee_cible, "ve_estime": prev.to_numpy()})
    pred["ve_estime_bas"] = pred["ve_estime"] * (1 + min(bas, 0))
    pred["ve_estime_haut"] = pred["ve_estime"] * (1 + max(haut, 0))
    pred["croissance_estimee_pct"] = 100 * ((pred["ve_estime"] / pred["ve_derniere_obs"]) ** (1 / horizon) - 1)
    # Pour transparence, l'estimation de chaque modèle est aussi conservée.
    tous = pd.DataFrame({c: f(pivot, horizon) for c, (_, f) in MODELES.items()})
    return {"faisable": True, "raison": "", "modele": choisi, "libelle_modele": MODELES[choisi][0],
            "horizon": horizon, "annees": [int(pivot.index[0]), derniere], "metriques": met,
            "backtest": bt, "predictions": pred, "predictions_tous_modeles": tous,
            "intervalle_quantiles": [float(bas), float(haut)]}
