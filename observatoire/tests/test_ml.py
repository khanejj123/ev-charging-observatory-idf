"""Module ML expérimental (src/ml_parc.py) : pas de fuite de données futures, références, faisabilité."""
import numpy as np
import pandas as pd
from django.test import SimpleTestCase

from src import ml_parc as ml
from src.indicateurs import DEPS


def serie(annees, croissance=0.25):
    return pd.DataFrame([{"departement": d, "annee": a,
                          "vehicules_electriques": 1000 * (i + 1) * (1 + croissance) ** (a - annees[0])}
                         for i, d in enumerate(DEPS) for a in annees])


class MLTests(SimpleTestCase):
    def test_croissance_exponentielle_reconnue_et_meilleure_que_le_naif(self):
        res = ml.estimer(serie(range(2014, 2027)), 2027)
        self.assertTrue(res["faisable"])
        self.assertIn(res["modele"], {"tendance_exponentielle", "croissance_recente"})
        met = res["metriques"]
        self.assertLess(met.loc[res["modele"], "MAPE_pct"], met.loc["naif", "MAPE_pct"])
        p = res["predictions"].set_index("departement")
        self.assertAlmostEqual(p.loc["75", "ve_estime"], 1000 * 1.25 ** 13, delta=1)
        self.assertTrue((p["ve_estime_bas"] <= p["ve_estime"]).all() and (p["ve_estime"] <= p["ve_estime_haut"]).all())

    def test_backtest_sans_fuite_de_donnees_futures(self):
        pivot = ml.matrice_parc(serie(range(2014, 2027)))
        vus = []
        original = ml.MODELES["naif"]
        ml.MODELES["naif"] = ("espion", lambda hist, h: vus.append(hist.index.max()) or hist.iloc[-1])
        try:
            bt = ml.backtest(pivot, 1)
        finally:
            ml.MODELES["naif"] = original
        self.assertEqual(sorted(set(vus)), sorted(bt["origine"].unique()))
        self.assertTrue((bt["annee_cible"] == bt["origine"] + 1).all())

    def test_historique_trop_court_pas_de_prediction(self):
        res = ml.estimer(serie([2025, 2026]), 2027)
        self.assertFalse(res["faisable"])
        self.assertIn("trop court", res["raison"])

    def test_horizon_deux_ans_si_derniere_annee_2025(self):
        res = ml.estimer(serie(range(2012, 2026)), 2027)
        self.assertTrue(res["faisable"])
        self.assertEqual(res["horizon"], 2)
